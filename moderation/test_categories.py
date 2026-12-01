from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from game.models import Category, Question, Vote

User = get_user_model()
LIST = reverse("moderation:categories")
ADD = reverse("moderation:category_add")
ADD_QUESTION = reverse("moderation:add")


class CategoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.player = User.objects.create_user("player")
        cls.moderator = User.objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.category = Category.objects.get(slug="food-drink")
        cls.delete = reverse("moderation:category_delete", args=[cls.category.pk])
        cls.edit = reverse("moderation:category_edit", args=[cls.category.pk])

    def setUp(self):
        self.client.force_login(self.moderator)

    def add(self, name="Sports & Games", description="Wins and losses", **options):
        data = {"name": name, "description": description}
        return self.client.post(ADD, data, **options)

    # Who can get in

    def test_only_moderators_get_in(self):
        player = Client()
        player.force_login(self.player)
        for url in (LIST, ADD, self.edit, self.delete):
            for method in ("get", "post"):
                self.assertRedirects(
                    getattr(Client(), method)(url),
                    f"{reverse('accounts:login')}?next={url}",
                    fetch_redirect_response=False,
                )
                self.assertEqual(getattr(player, method)(url).status_code, 403)
        self.assertEqual(Category.objects.count(), 10)

    def test_changes_need_a_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.moderator)
        self.assertEqual(strict.post(self.delete).status_code, 403)
        self.assertEqual(Category.objects.count(), 10)

    def test_deleting_also_needs_permission_to_delete_questions(self):
        user = User.objects.create_user("partial")
        user.user_permissions.add(Permission.objects.get(codename="delete_category"))
        self.client.force_login(user)
        self.assertEqual(self.client.post(self.delete).status_code, 403)

    # Adding

    def test_list_shows_categories_and_totals(self):
        page = self.client.get(LIST)
        self.assertContains(page, "10 categories")
        self.assertContains(page, "20 questions", count=10)

    def test_add(self):
        page = self.add(follow=True)
        self.assertRedirects(page, LIST)
        self.assertContains(page, "Category added.")
        category = Category.objects.get(name="Sports & Games")
        self.assertEqual((category.slug, category.order), ("sports-games", 10))
        self.assertEqual(Category.objects.last(), category)

    def test_question_can_be_added_to_a_new_category_and_played(self):
        self.add()
        category = Category.objects.get(slug="sports-games")
        home = reverse("game:index")
        self.assertNotContains(self.client.get(home), "Sports &amp; Games")
        self.assertContains(self.client.get(LIST), "Not in the game until")
        # The add form starts on the new category.
        page = self.client.get(ADD_QUESTION, {"category": "sports-games"})
        self.assertContains(page, f'<option value="{category.pk}" selected>')
        data = {
            "category": category.pk,
            "option_a": "Win once",
            "option_b": "Nearly win every time",
            "is_active": "on",
            "next": LIST,
        }
        self.assertRedirects(self.client.post(ADD_QUESTION, data), LIST)
        self.assertContains(self.client.get(home), "Sports &amp; Games")
        asked = self.client.get(
            reverse("game:next_question"), {"category": "sports-games"}
        ).json()
        self.assertEqual(asked["option_a"], "Win once")

    def test_invalid_names_are_rejected(self):
        for name in ("", "   ", "FOOD & drink", "x" * 81):
            with self.subTest(name):
                self.assertContains(self.add(name), "errorlist", count=1)
        self.assertEqual(Category.objects.count(), 10)

    def test_slugs_are_always_unique(self):
        for name in ("Food Drink", "Food, Drink", "日本", "中国", "y" * 80):
            self.assertRedirects(self.add(name, description=""), LIST)
        newest = Category.objects.order_by("-order")[:5]
        self.assertEqual(
            {c.slug for c in newest},
            {"food-drink-2", "food-drink-3", "category", "category-2", "y" * 70},
        )

    def test_first_category_in_an_empty_game(self):
        Category.objects.all().delete()
        self.add()
        self.assertEqual(Category.objects.get().order, 0)

    def test_names_are_escaped(self):
        self.add("<b>Bold</b>")
        self.assertNotContains(self.client.get(LIST), "<b>Bold")

    # Editing

    def test_edit(self):
        data = {"name": "Eating & Drinking", "description": "Tasty or terrible"}
        page = self.client.get(self.edit)
        self.assertContains(page, 'value="Food &amp; Drink"')
        page = self.client.post(self.edit, data, follow=True)
        self.assertRedirects(page, LIST)
        self.assertContains(page, "Category updated.")
        old_order = self.category.order
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, "Eating & Drinking")
        self.assertEqual(self.category.description, "Tasty or terrible")
        # Links to it and its place in the list don't change.
        self.assertEqual(self.category.slug, "food-drink")
        self.assertEqual(self.category.order, old_order)
        self.assertEqual(self.category.questions.count(), 20)
        home = self.client.get(reverse("game:index"), {"category": "food-drink"})
        self.assertContains(home, "Eating &amp; Drinking")
        self.assertContains(home, " checked>", count=1)

    def test_edit_can_keep_or_recapitalise_the_name(self):
        for name in ("Food & Drink", "FOOD & DRINK"):
            response = self.client.post(self.edit, {"name": name, "description": ""})
            self.assertRedirects(response, LIST)
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, "FOOD & DRINK")

    def test_edit_rejects_invalid_names(self):
        for name in ("", "money & wealth", "x" * 81):
            with self.subTest(name):
                page = self.client.post(self.edit, {"name": name, "description": ""})
                self.assertContains(page, "errorlist", count=1)
        self.category.refresh_from_db()
        self.assertEqual(self.category.name, "Food & Drink")

    def test_edit_cannot_change_the_slug_or_order(self):
        data = {"name": "New", "description": "", "slug": "hacked", "order": 99}
        self.client.post(self.edit, data)
        self.category.refresh_from_db()
        self.assertEqual(self.category.slug, "food-drink")
        self.assertNotEqual(self.category.order, 99)

    def test_editing_a_deleted_category_is_not_found(self):
        self.category.delete()
        self.assertEqual(self.client.get(self.edit).status_code, 404)

    def test_editing_keeps_the_old_name_in_players_history(self):
        question = self.category.questions.first()
        self.client.post(reverse("game:vote", args=[question.pk]), {"choice": "a"})
        self.client.post(self.edit, {"name": "Eating", "description": ""})
        session = self.moderator.play_sessions.get()
        page = self.client.get(reverse("history:detail", args=[session.pk]))
        self.assertContains(page, "Food &amp; Drink")

    # Deleting

    def test_delete_asks_first(self):
        question = self.category.questions.first()
        Vote.objects.create(question=question, user=self.player, choice="a")
        page = self.client.get(self.delete)
        self.assertContains(page, "Its 20 questions and 1 vote will be deleted too.")
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())
        page = self.client.post(self.delete, follow=True)
        self.assertContains(page, "Category deleted.")
        self.assertEqual(Category.objects.count(), 9)
        self.assertEqual(Question.objects.count(), 180)
        self.assertEqual(Vote.objects.count(), 0)
        self.assertEqual(self.client.post(self.delete).status_code, 404)
        home = self.client.get(reverse("game:index"))
        self.assertNotContains(home, "Food &amp; Drink")

    def test_empty_category_can_be_deleted(self):
        self.add()
        category = Category.objects.get(slug="sports-games")
        url = reverse("moderation:category_delete", args=[category.pk])
        self.assertContains(self.client.get(url), "It has no questions.")
        self.client.post(url)
        self.assertFalse(Category.objects.filter(pk=category.pk).exists())
        self.assertEqual(Question.objects.count(), 200)

    def test_moved_questions_survive_the_delete(self):
        question = self.category.questions.first()
        question.category = Category.objects.get(slug="kids-family")
        question.save()
        self.client.post(self.delete)
        self.assertTrue(Question.objects.filter(pk=question.pk).exists())

    def test_deleting_keeps_players_history(self):
        question = self.category.questions.first()
        self.client.post(reverse("game:vote", args=[question.pk]), {"choice": "a"})
        self.client.post(self.delete)
        session = self.moderator.play_sessions.get()
        page = self.client.get(reverse("history:detail", args=[session.pk]))
        self.assertContains(page, "Food &amp; Drink")
        self.assertContains(page, "No longer in the game")

    def test_game_survives_having_no_categories(self):
        Category.objects.all().delete()
        self.assertEqual(self.client.get(reverse("game:index")).status_code, 200)
        response = self.client.get(reverse("game:next_question"))
        self.assertEqual(response.status_code, 404)
        self.assertContains(self.client.get(LIST), "There are no categories")
