from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.management import CommandError, call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.html import escape

from game.bank import QUESTIONS, in_category, matching
from game.models import Category, Question, Vote

User = get_user_model()
LIST = reverse("moderation:list")
ADD = reverse("moderation:add")


class ModerationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.player = User.objects.create_user("player")
        cls.moderator = User.objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.category = Category.objects.get(slug="food-drink")
        cls.question = cls.category.questions.order_by("pk").first()
        cls.edit = reverse("moderation:edit", args=[cls.question.pk])
        cls.delete = reverse("moderation:delete", args=[cls.question.pk])

    def setUp(self):
        self.client.force_login(self.moderator)

    def data(self, **changes):
        return {
            "category": self.category.pk,
            "option_a": "Eat soup in summer",
            "option_b": "Eat ice cream in winter",
            "is_active": "on",
            **changes,
        }

    # Who can get in

    def test_guests_are_sent_to_log_in(self):
        for url in (LIST, ADD, self.edit, self.delete):
            for response in (Client().get(url), Client().post(url, self.data())):
                self.assertRedirects(
                    response,
                    f"{reverse('accounts:login')}?next={url}",
                    fetch_redirect_response=False,
                )
        self.assertEqual(Question.objects.count(), QUESTIONS)

    def test_registered_players_are_refused(self):
        self.client.force_login(self.player)
        for url in (LIST, ADD, self.edit, self.delete):
            response = self.client.get(url)
            self.assertContains(response, "only for moderators", status_code=403)
            self.assertEqual(self.client.post(url, self.data()).status_code, 403)
        self.assertEqual(Question.objects.count(), QUESTIONS)
        self.question.refresh_from_db()
        self.assertNotEqual(self.question.option_a, "Eat soup in summer")

    def test_only_moderators_see_the_link(self):
        home = reverse("game:index")
        self.assertContains(self.client.get(home), LIST)
        self.client.force_login(self.player)
        self.assertNotContains(self.client.get(home), LIST)
        self.assertNotContains(Client().get(home), LIST)

    def test_new_accounts_are_not_moderators(self):
        client = Client()
        password = "correct-horse-battery"
        client.post(
            reverse("accounts:register"),
            {
                "username": "alex",
                "password1": password,
                "password2": password,
                "groups": Group.objects.get(name="Moderators").pk,
                "is_staff": "on",
            },
        )
        user = User.objects.get(username="alex")
        self.assertFalse(user.groups.exists() or user.is_staff)
        self.assertEqual(client.get(LIST).status_code, 403)

    def test_moderators_cannot_open_admin(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response.url)

    def test_superusers_can_moderate(self):
        self.client.force_login(User.objects.create_superuser("owner"))
        self.assertEqual(self.client.get(LIST).status_code, 200)

    def test_moderators_can_still_play(self):
        asked = self.client.get(reverse("game:next_question")).json()["id"]
        response = self.client.post(
            reverse("game:vote", args=[asked]), {"choice": "a"}
        )
        self.assertEqual(response.json()["answered"], 1)

    def test_command_adds_and_removes_moderators(self):
        call_command("moderator", "mod", "--remove", stdout=StringIO())
        self.assertEqual(self.client.get(LIST).status_code, 403)
        with self.assertRaises(CommandError):
            call_command("moderator", "nobody", stdout=StringIO())

    def test_changes_need_a_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.moderator)
        self.assertEqual(strict.post(self.delete).status_code, 403)
        self.assertEqual(Question.objects.count(), QUESTIONS)

    # What they can do

    def test_add(self):
        response = self.client.post(ADD, self.data(), follow=True)
        self.assertRedirects(response, LIST)
        self.assertContains(response, "Question added.")
        question = Question.objects.get(option_a="Eat soup in summer")
        self.assertEqual(question.category, self.category)
        self.assertTrue(question.is_active)

    def test_edit_keeps_votes(self):
        Vote.objects.create(question=self.question, user=self.player, choice="a")
        response = self.client.post(self.edit, self.data(), follow=True)
        self.assertContains(response, "Question updated.")
        self.question.refresh_from_db()
        self.assertEqual(self.question.option_a, "Eat soup in summer")
        self.assertEqual(self.question.votes.count(), 1)

    def test_hidden_question_leaves_the_game(self):
        data = self.data()
        del data["is_active"]
        self.client.post(self.edit, data)
        self.question.refresh_from_db()
        self.assertFalse(self.question.is_active)
        vote = reverse("game:vote", args=[self.question.pk])
        self.assertEqual(self.client.post(vote, {"choice": "a"}).status_code, 404)

    def test_delete_asks_first(self):
        Vote.objects.create(question=self.question, user=self.player, choice="a")
        page = self.client.get(self.delete)
        self.assertContains(page, "Its 1 vote will be deleted too")
        self.assertTrue(Question.objects.filter(pk=self.question.pk).exists())
        response = self.client.post(self.delete, follow=True)
        self.assertContains(response, "Question deleted.")
        self.assertFalse(Question.objects.filter(pk=self.question.pk).exists())
        self.assertEqual(Vote.objects.count(), 0)
        self.assertEqual(self.client.post(self.delete).status_code, 404)

    def test_invalid_questions_are_rejected(self):
        q = self.question
        for changes in (
            {"option_a": "   "},
            {"category": ""},
            {"option_a": "x" * 201},
            {"option_b": "EAT SOUP IN SUMMER"},
            {"option_a": q.option_a, "option_b": q.option_b},
            {"option_a": q.option_b.upper(), "option_b": q.option_a},
        ):
            with self.subTest(changes):
                response = self.client.post(ADD, self.data(**changes))
                self.assertContains(response, "errorlist", count=1)
        self.assertEqual(Question.objects.count(), QUESTIONS)

    def test_question_can_be_saved_unchanged(self):
        data = self.data(
            option_a=self.question.option_a, option_b=self.question.option_b
        )
        self.assertRedirects(self.client.post(self.edit, data), LIST)

    def test_question_text_is_escaped(self):
        self.client.post(ADD, self.data(option_a="<script>alert(1)</script>"))
        page = self.client.get(LIST, {"q": "script"})
        self.assertNotContains(page, "<script>alert")
        self.assertContains(page, "&lt;script&gt;alert")

    # The list

    def test_list_filters(self):
        def found(**params):
            return self.client.get(LIST, params).context["paginator"].count

        self.assertEqual(found(), QUESTIONS)
        self.assertEqual(found(category="food-drink"), in_category("food-drink"))
        self.assertEqual(found(q="CHOCOLATE", category="food-drink"), matching("food-drink", "chocolate"))
        self.assertEqual(found(q="no such question"), 0)
        Question.objects.filter(pk=self.question.pk).update(is_active=False)
        self.assertEqual(found(status="hidden"), 1)
        self.assertEqual(found(status="shown"), QUESTIONS - 1)

    def test_pages_keep_filters_and_survive_a_missing_page(self):
        page = self.client.get(LIST, {"q": "have", "page": 1})
        self.assertContains(page, "?q=have&amp;page=2")
        page = self.client.get(LIST, {"page": 99})
        self.assertEqual(page.context["page_obj"].number, -(-QUESTIONS // 25))

    def test_rows_have_icons_with_labels(self):
        for url, row in (
            (LIST, f": {self.question}"),
            (reverse("moderation:categories"), f" category: {self.category.name}"),
        ):
            page = self.client.get(url, {"q": self.question.option_a} if url == LIST else {})
            for word in ("Edit", "Delete"):
                label = escape(f"{word}{row}")
                self.assertContains(page, f'aria-label="{label}" title="{word}">', count=1)
                self.assertContains(page, f'<symbol id="icon-{word.lower()}"', count=1)
                self.assertContains(page, f'<use href="#icon-{word.lower()}"/>')

    def test_add_questions_icons(self):
        page = self.client.get(LIST)
        self.assertContains(page, 'aria-label="Add questions" title="Add questions">', count=1)
        page = self.client.get(reverse("moderation:categories"))
        label = escape(f"Add questions to {self.category.name}")
        self.assertContains(page, f'aria-label="{label}" title="Add questions">', count=1)
        self.assertContains(page, '<symbol id="icon-add"', count=1)

    def test_links_to_the_first_and_last_pages(self):
        last = -(-QUESTIONS // 25)
        first_link = '<a href="?sort=name&amp;page=1" aria-label="First page"'
        last_link = f'<a href="?sort=name&amp;page={last}" aria-label="Last page"'
        middle = self.client.get(LIST, {"sort": "name", "page": 3})
        self.assertContains(middle, first_link)
        self.assertContains(middle, last_link)
        # There's nothing to link to from the ends.
        start = self.client.get(LIST, {"sort": "name"})
        self.assertNotContains(start, first_link)
        self.assertContains(start, last_link)
        end = self.client.get(LIST, {"sort": "name", "page": last})
        self.assertContains(end, first_link)
        self.assertNotContains(end, last_link)

    def test_go_to_page_form(self):
        last = -(-QUESTIONS // 25)
        page = self.client.get(LIST, {"q": "have", "page": 2})
        self.assertContains(page, '<input type="hidden" name="q" value="have">', html=True)
        self.assertNotContains(page, 'type="hidden" name="page"')
        self.assertContains(page, 'name="page" min="1"', count=1)
        for typed, shown in (("7", 7), ("9999", last), ("cat", 1), ("", 1)):
            page = self.client.get(LIST, {"page": typed})
            self.assertEqual(page.context["page_obj"].number, shown)
            self.assertContains(page, f'max="{last}" value="{shown}"')

    def test_no_page_links_when_everything_fits(self):
        page = self.client.get(LIST, {"q": "chocolate", "category": "food-drink"})
        self.assertNotContains(page, 'class="pages"')

    def test_returns_to_the_same_place_in_the_list(self):
        back = f"{LIST}?category=food-drink&page=1"
        response = self.client.post(self.edit, self.data(next=back))
        self.assertRedirects(response, back)

    def test_next_cannot_leave_the_site(self):
        evil = "https://evil.example/"
        self.assertNotContains(self.client.get(self.edit, {"next": evil}), evil)
        self.assertRedirects(self.client.post(self.delete, {"next": evil}), LIST)

    # The add modal

    def test_list_has_the_add_form_in_a_modal(self):
        page = self.client.get(LIST, {"category": "food-drink"})
        self.assertContains(page, '<dialog class="dialog" id="add-dialog"')
        self.assertContains(page, "csrfmiddlewaretoken")
        # It starts on the category being viewed, and returns to this list.
        self.assertContains(
            page, f'<option value="{self.category.pk}" selected>Food &amp; Drink</option>'
        )
        self.assertContains(page, 'value="/moderate/?category=food-drink"')

    def test_modal_needs_permission_to_add(self):
        viewer = User.objects.create_user("viewer")
        viewer.user_permissions.add(Permission.objects.get(codename="view_question"))
        self.client.force_login(viewer)
        page = self.client.get(LIST)
        self.assertEqual(page.status_code, 200)
        self.assertNotContains(page, "add-dialog")
        self.assertNotContains(page, 'data-modal="add-dialog"')

    def test_add_page_still_works_without_javascript(self):
        self.assertContains(self.client.get(ADD), "Add questions")

    # The edit and delete modals

    def test_edit_and_delete_links_open_in_the_modal(self):
        page = self.client.get(LIST, {"category": "food-drink"})
        self.assertContains(page, 'id="change-dialog" data-load', count=1)
        # An edit and a delete link for each question on the first page.
        self.assertContains(page, 'data-modal="change-dialog" href=', count=2 * min(in_category("food-drink"), 25))
        self.assertContains(page, f'href="{self.edit}?next=')
        self.assertContains(page, f'href="{self.delete}?next=')

    def test_add_and_edit_fields_have_different_ids(self):
        # Both can be on the list page at once, where ids must be unique.
        for page in (
            self.client.get(LIST),
            self.client.get(ADD),
            self.client.post(ADD, self.data(option_a="")),
        ):
            self.assertContains(page, 'id="add_option_a"')
            self.assertNotContains(page, 'id="id_option_a"')
        self.assertContains(self.client.get(self.edit), 'id="id_option_a"')

    def test_every_question_is_introduced(self):
        prompt = 'class="prompt">Would you rather'
        self.assertContains(self.client.get(LIST), prompt, count=25)
        self.assertContains(self.client.get(self.delete), prompt, count=1)
