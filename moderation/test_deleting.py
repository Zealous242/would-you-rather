from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from game.bank import CATEGORIES, QUESTIONS, in_category
from game.models import Category, Question, Vote
from history.models import Answer

User = get_user_model()
LIST = reverse("moderation:list")
DELETE = reverse("moderation:delete_several")


class DeletingSeveralTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.player = User.objects.create_user("player")
        cls.moderator = User.objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.category = Category.objects.get(slug="food-drink")
        cls.questions = list(Question.objects.order_by("pk")[:3])
        cls.ids = [q.pk for q in cls.questions]

    def setUp(self):
        self.client.force_login(self.moderator)

    def remaining(self):
        return Question.objects.filter(pk__in=self.ids).count()

    # Who can do it

    def test_guests_and_players_cannot(self):
        data = {"ids": self.ids}
        self.assertIn("/accounts/login/", Client().post(DELETE, data).url)
        self.client.force_login(self.player)
        for response in (self.client.get(DELETE, data), self.client.post(DELETE, data)):
            self.assertEqual(response.status_code, 403)
        self.assertEqual(self.remaining(), 3)

    def test_needs_a_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.moderator)
        self.assertEqual(strict.post(DELETE, {"ids": self.ids}).status_code, 403)
        self.assertEqual(self.remaining(), 3)

    def test_boxes_need_permission_to_delete(self):
        self.assertContains(self.client.get(LIST), 'class="pick"', count=25)
        viewer = User.objects.create_user("viewer")
        viewer.user_permissions.add(Permission.objects.get(codename="view_question"))
        self.client.force_login(viewer)
        page = self.client.get(LIST)
        self.assertNotContains(page, 'class="pick"')
        self.assertNotContains(page, "delete-selected")

    # Confirming

    def test_confirmation_lists_everything_and_deletes_nothing(self):
        for question in self.questions[:2]:
            Vote.objects.create(question=question, user=self.player, choice="a")
        page = self.client.get(DELETE, {"ids": self.ids})
        self.assertContains(page, "Delete these 3 questions?")
        self.assertContains(page, "2 votes will be deleted too.")
        self.assertEqual(list(page.context["questions"]), self.questions)
        for pk in self.ids:
            self.assertContains(
                page, f'<input type="hidden" name="ids" value="{pk}">', count=1
            )
        self.assertEqual(self.remaining(), 3)

    def test_confirmation_for_one(self):
        page = self.client.get(DELETE, {"ids": self.ids[:1]})
        self.assertContains(page, "Delete this question?")
        self.assertContains(page, "Delete 1 question</button>")

    def test_text_is_escaped(self):
        Question.objects.filter(pk=self.ids[0]).update(option_a="<b>bold</b>")
        page = self.client.get(DELETE, {"ids": self.ids})
        self.assertNotContains(page, "<b>bold")

    # Deleting

    def test_only_the_selected_questions_are_deleted(self):
        Vote.objects.create(question=self.questions[0], user=self.player, choice="a")
        kept = Question.objects.exclude(pk__in=self.ids).first()
        Vote.objects.create(question=kept, user=self.player, choice="a")
        page = self.client.post(DELETE, {"ids": self.ids}, follow=True)
        self.assertRedirects(page, LIST)
        self.assertContains(page, "3 questions deleted.")
        self.assertEqual(self.remaining(), 0)
        self.assertEqual(Question.objects.count(), QUESTIONS - 3)
        self.assertEqual(Vote.objects.get().question, kept)

    def test_one(self):
        page = self.client.post(DELETE, {"ids": self.ids[:1]}, follow=True)
        self.assertContains(page, "Question deleted.")

    def test_returns_to_where_it_started(self):
        url = reverse("moderation:category", args=[self.category.pk])
        ids = list(self.category.questions.values_list("pk", flat=True)[:5])
        page = self.client.get(DELETE, {"ids": ids, "next": url})
        self.assertContains(page, f'name="next" value="{url}"')
        page = self.client.post(DELETE, {"ids": ids, "next": url}, follow=True)
        self.assertRedirects(page, url)
        self.assertContains(page, f"{in_category("food-drink") - 5} questions")

    def test_next_cannot_leave_the_site(self):
        evil = "https://evil.example/"
        page = self.client.get(DELETE, {"ids": self.ids, "next": evil})
        self.assertNotContains(page, evil)
        response = self.client.post(DELETE, {"ids": self.ids, "next": evil})
        self.assertRedirects(response, LIST)

    def test_already_deleted_questions_are_skipped(self):
        self.questions[0].delete()
        page = self.client.get(DELETE, {"ids": self.ids})
        self.assertContains(page, "Delete these 2 questions?")
        page = self.client.post(DELETE, {"ids": self.ids}, follow=True)
        self.assertContains(page, "2 questions deleted.")
        for response in (
            self.client.get(DELETE, {"ids": self.ids}),
            self.client.post(DELETE, {"ids": self.ids}),
        ):
            self.assertEqual(response.status_code, 404)

    def test_nothing_selected(self):
        for send in (self.client.get, self.client.post):
            page = send(DELETE, follow=True)
            self.assertRedirects(page, LIST)
            self.assertContains(page, "Select at least one question first.")
        self.assertEqual(Question.objects.count(), QUESTIONS)

    def test_nonsense_ids_are_ignored(self):
        bad = ["x", "", "-1", "1.5", "²", "9" * 40, "1 OR 1=1"]
        for send in (self.client.get, self.client.post):
            self.assertIn(send(DELETE, {"ids": bad}).status_code, (302, 404))
        page = self.client.post(DELETE, {"ids": [*bad, *self.ids]}, follow=True)
        self.assertContains(page, "3 questions deleted.")
        self.assertEqual(Question.objects.count(), QUESTIONS - 3)

    def test_repeated_ids_count_once(self):
        page = self.client.post(DELETE, {"ids": self.ids * 2}, follow=True)
        self.assertContains(page, "3 questions deleted.")

    def test_players_history_is_kept(self):
        self.client.post(
            reverse("game:vote", args=[self.ids[0]]), {"choice": "a"}
        )
        self.client.post(DELETE, {"ids": self.ids})
        answer = Answer.objects.get()
        self.assertIsNone(answer.question)
        self.assertEqual(answer.option_a, self.questions[0].option_a)

    # The lists

    def test_both_lists_have_boxes(self):
        category = reverse("moderation:category", args=[self.category.pk])
        for url, count in ((LIST, 25), (category, min(in_category("food-drink"), 25))):
            page = self.client.get(url)
            self.assertContains(page, 'class="pick"', count=count)
            self.assertContains(page, "moderation/select.js")
            self.assertContains(page, 'id="delete-selected"', count=1)

    def test_lists_update_as_you_search(self):
        category = reverse("moderation:category", args=[self.category.pk])
        for url in (LIST, category, reverse("moderation:categories")):
            page = self.client.get(url, {"q": "x"})
            self.assertContains(page, "moderation/live.js")
            self.assertContains(page, "data-live-search")
            self.assertContains(page, '<div id="results" data-live>', count=1)
        # The add form's way back to the list is kept up to date too.
        page = self.client.get(LIST, {"q": "x"})
        self.assertContains(page, 'id="add-link" data-live')
        self.assertContains(page, 'id="add-next" name="next" value="/moderate/?q=x" data-live')

    def test_no_boxes_when_nothing_is_listed(self):
        page = self.client.get(LIST, {"q": "no such question"})
        self.assertNotContains(page, "delete-selected")


class DeletingSeveralCategoriesTests(TestCase):
    LIST = reverse("moderation:categories")
    DELETE = reverse("moderation:category_delete_several")

    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.player = User.objects.create_user("player")
        cls.moderator = User.objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.categories = list(Category.objects.order_by("order")[:3])
        cls.ids = [c.pk for c in cls.categories]

    def setUp(self):
        self.client.force_login(self.moderator)

    def test_guests_and_players_cannot(self):
        data = {"ids": self.ids}
        self.assertIn("/accounts/login/", Client().post(self.DELETE, data).url)
        self.client.force_login(self.player)
        for send in (self.client.get, self.client.post):
            self.assertEqual(send(self.DELETE, data).status_code, 403)
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_needs_a_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.moderator)
        response = strict.post(self.DELETE, {"ids": self.ids})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_needs_permission_to_delete_questions_too(self):
        partial = User.objects.create_user("partial")
        for name in ("view_category", "delete_category"):
            partial.user_permissions.add(Permission.objects.get(codename=name))
        self.client.force_login(partial)
        self.assertNotContains(self.client.get(self.LIST), 'class="pick"')
        response = self.client.post(self.DELETE, {"ids": self.ids})
        self.assertEqual(response.status_code, 403)

    def test_confirmation_lists_everything_and_deletes_nothing(self):
        for category in self.categories[:2]:
            Vote.objects.create(
                question=category.questions.first(), user=self.player, choice="a"
            )
        page = self.client.get(self.DELETE, {"ids": self.ids})
        self.assertContains(page, "Delete these 3 categories?")
        total = Question.objects.filter(category__in=self.categories).count()
        self.assertContains(page, f"{total} questions and 2 votes will be deleted too.")
        self.assertContains(page, f"Delete 3 categories and {total} questions</button>")
        self.assertNotContains(page, "nothing left to play")
        self.assertEqual(list(page.context["categories"]), self.categories)
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_confirmation_for_one_empty_category(self):
        category = Category.objects.create(name="<b>New</b>", slug="new")
        page = self.client.get(self.DELETE, {"ids": [category.pk]})
        self.assertContains(page, "Delete this category?")
        self.assertContains(page, "Delete 1 category</button>")
        self.assertNotContains(page, "will be deleted too")
        self.assertNotContains(page, "<b>New")

    def test_warns_when_it_is_every_category(self):
        ids = list(Category.objects.values_list("pk", flat=True))
        page = self.client.get(self.DELETE, {"ids": ids})
        self.assertContains(page, "nothing left to play")

    def test_only_the_selected_categories_are_deleted(self):
        kept = Category.objects.exclude(pk__in=self.ids).first()
        for category in (self.categories[0], kept):
            Vote.objects.create(
                question=category.questions.first(), user=self.player, choice="a"
            )
        removed = Question.objects.filter(category__in=self.categories).count()
        page = self.client.post(self.DELETE, {"ids": self.ids}, follow=True)
        self.assertRedirects(page, self.LIST)
        self.assertContains(page, "3 categories deleted.")
        self.assertFalse(Category.objects.filter(pk__in=self.ids).exists())
        self.assertEqual(Category.objects.count(), CATEGORIES - 3)
        self.assertEqual(Question.objects.count(), QUESTIONS - removed)
        self.assertEqual(Vote.objects.get().question.category, kept)

    def test_one(self):
        page = self.client.post(self.DELETE, {"ids": self.ids[:1]}, follow=True)
        self.assertContains(page, "Category deleted.")

    def test_returns_with_sorting_and_stays_on_the_site(self):
        back = f"{self.LIST}?sort=-name"
        response = self.client.post(self.DELETE, {"ids": self.ids[:1], "next": back})
        self.assertRedirects(response, back)
        response = self.client.post(
            self.DELETE, {"ids": self.ids[1:2], "next": "https://evil.example/"}
        )
        self.assertRedirects(response, self.LIST)

    def test_already_deleted_categories_are_skipped(self):
        self.categories[0].delete()
        page = self.client.post(self.DELETE, {"ids": self.ids}, follow=True)
        self.assertContains(page, "2 categories deleted.")
        for send in (self.client.get, self.client.post):
            self.assertEqual(send(self.DELETE, {"ids": self.ids}).status_code, 404)

    def test_nothing_selected(self):
        for send in (self.client.get, self.client.post):
            page = send(self.DELETE, follow=True)
            self.assertRedirects(page, self.LIST)
            self.assertContains(page, "Select at least one category first.")
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_question_ids_do_not_delete_categories(self):
        ids = list(Question.objects.order_by("-pk").values_list("pk", flat=True)[:5])
        response = self.client.post(self.DELETE, {"ids": ids})
        self.assertEqual(response.status_code, 404)
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_players_history_is_kept(self):
        question = self.categories[0].questions.first()
        self.client.post(reverse("game:vote", args=[question.pk]), {"choice": "a"})
        self.client.post(self.DELETE, {"ids": self.ids})
        answer = Answer.objects.get()
        self.assertIsNone(answer.question)
        self.assertEqual(answer.category_name, self.categories[0].name)

    def test_list_has_boxes(self):
        page = self.client.get(self.LIST)
        self.assertContains(page, 'class="pick"', count=CATEGORIES)
        self.assertContains(page, 'id="delete-selected"', count=1)
        self.assertContains(page, "moderation/select.js")
        page = self.client.get(self.LIST, {"q": "no such category"})
        self.assertNotContains(page, "delete-selected")
