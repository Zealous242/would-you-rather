from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape

from game.bank import CATEGORIES, QUESTIONS, in_category, matching
from game.models import Category, Question, Vote

from .sorting import CATEGORY_SORTS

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
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_changes_need_a_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.moderator)
        self.assertEqual(strict.post(self.delete).status_code, 403)
        self.assertEqual(Category.objects.count(), CATEGORIES)

    def test_deleting_also_needs_permission_to_delete_questions(self):
        user = User.objects.create_user("partial")
        user.user_permissions.add(Permission.objects.get(codename="delete_category"))
        self.client.force_login(user)
        self.assertEqual(self.client.post(self.delete).status_code, 403)

    # Adding

    def test_list_shows_categories_and_totals(self):
        page = self.client.get(LIST)
        self.assertContains(page, f"{CATEGORIES} categories")
        for category in Category.objects.all():
            self.assertContains(page, f"{category.questions.count()} questions")

    def test_add(self):
        page = self.add(follow=True)
        self.assertRedirects(page, LIST)
        self.assertContains(page, "Category added.")
        category = Category.objects.get(name="Sports & Games")
        self.assertEqual((category.slug, category.order), ("sports-games", CATEGORIES))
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
        self.assertEqual(Category.objects.count(), CATEGORIES)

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
        self.assertEqual(self.category.questions.count(), in_category("food-drink"))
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
        total = self.category.questions.count()
        self.assertContains(page, f"Its {total} questions and 1 vote will be deleted too.")
        self.assertTrue(Category.objects.filter(pk=self.category.pk).exists())
        page = self.client.post(self.delete, follow=True)
        self.assertContains(page, "Category deleted.")
        self.assertEqual(Category.objects.count(), CATEGORIES - 1)
        self.assertEqual(Question.objects.count(), QUESTIONS - in_category("food-drink"))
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
        self.assertEqual(Question.objects.count(), QUESTIONS)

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


class CategorySortingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.moderator = User.objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        now = timezone.now()
        # name: (place in the game, days old, shown questions, hidden, votes)
        for name, (order, age, shown, hidden, votes) in {
            "banana": (0, None, 2, 0, 5),
            "Apple": (1, None, 0, 3, 0),
            "cherry": (2, 1, 5, 1, 1),
            "Date": (3, 4, 0, 0, 0),
        }.items():
            category = Category.objects.create(
                name=name, slug=name.lower(), order=order, description=f"About {name}"
            )
            Category.objects.filter(pk=category.pk).update(
                created_at=now - timedelta(days=age) if age else None
            )
            questions = [
                Question.objects.create(
                    category=category, option_a=f"a{i}", option_b="b", is_active=i < shown
                )
                for i in range(shown + hidden)
            ]
            for i in range(votes):
                Vote.objects.create(
                    question=questions[i % len(questions)],
                    session_key=f"guest{i}",
                    choice="a",
                )

    def setUp(self):
        self.client.force_login(self.moderator)

    def names(self, **params):
        page = self.client.get(LIST, params)
        return [c.name for c in page.context["categories"]]

    def test_every_sort(self):
        expected = {
            "game": ["banana", "Apple", "cherry", "Date"],
            "name": ["Apple", "banana", "cherry", "Date"],
            "-name": ["Date", "cherry", "banana", "Apple"],
            "-created": ["cherry", "Date", "Apple", "banana"],
            "created": ["banana", "Apple", "Date", "cherry"],
            "-questions": ["cherry", "Apple", "banana", "Date"],
            "questions": ["Date", "banana", "Apple", "cherry"],
            "-hidden": ["Apple", "cherry", "banana", "Date"],
            "-votes": ["banana", "cherry", "Apple", "Date"],
            "votes": ["Apple", "Date", "cherry", "banana"],
        }
        self.assertEqual(set(expected), set(CATEGORY_SORTS))
        for sort, names in expected.items():
            with self.subTest(sort):
                self.assertEqual(self.names(sort=sort), names)

    def test_default_and_unknown_sorts_use_game_order(self):
        for params in ({}, {"sort": "nonsense"}, {"sort": ""}):
            self.assertEqual(self.names(**params), ["banana", "Apple", "cherry", "Date"])

    def test_status_filters(self):
        self.assertEqual(self.names(status="shown"), ["banana", "cherry"])
        self.assertEqual(self.names(status="empty"), ["Apple", "Date"])
        self.assertEqual(self.names(status="hidden"), ["Apple", "cherry"])
        self.assertEqual(len(self.names(status="nonsense")), 4)

    def test_search_covers_names_and_descriptions(self):
        self.assertEqual(self.names(q="APPLE"), ["Apple"])
        self.assertEqual(self.names(q="about c"), ["cherry"])
        self.assertContains(
            self.client.get(LIST, {"q": "zzz"}), "No categories match"
        )

    def test_search_filter_and_sort_combine(self):
        self.assertEqual(
            self.names(q="about", status="hidden", sort="-name"), ["cherry", "Apple"]
        )

    def test_totals_are_not_multiplied_by_each_other(self):
        page = self.client.get(LIST)
        cherry = page.context["categories"].get(name="cherry")
        self.assertEqual(
            (cherry.question_count, cherry.shown_count, cherry.hidden_count),
            (6, 5, 1),
        )
        self.assertEqual(cherry.vote_count, 1)

    def test_page_keeps_the_choices(self):
        page = self.client.get(LIST, {"sort": "-votes", "status": "shown", "q": "an"})
        self.assertContains(page, '<option value="-votes" selected>')
        self.assertContains(page, '<option value="shown" selected>')
        self.assertContains(page, 'name="q" value="an"')
        self.assertContains(page, "Clear sorting and filters")
        self.assertNotContains(self.client.get(LIST), "Clear sorting and filters")

    def test_date_is_recorded_for_new_categories(self):
        self.client.post(ADD, {"name": "Elderberry", "description": ""})
        category = Category.objects.get(name="Elderberry")
        self.assertLess(timezone.now() - category.created_at, timedelta(minutes=1))
        self.assertEqual(self.names(sort="-created")[0], "Elderberry")
        # Only the three with a known date show one.
        self.assertContains(self.client.get(LIST), "Added <time", count=3)

    def test_editing_keeps_the_date(self):
        category = Category.objects.get(name="cherry")
        url = reverse("moderation:category_edit", args=[category.pk])
        self.client.post(url, {"name": "Cherry pie", "description": ""})
        created_at = category.created_at
        category.refresh_from_db()
        self.assertEqual(category.created_at, created_at)


class CategoryPageTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.player = User.objects.create_user("player")
        cls.moderator = User.objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.category = Category.objects.get(slug="food-drink")
        cls.url = reverse("moderation:category", args=[cls.category.pk])
        cls.question = cls.category.questions.order_by("pk").first()

    def setUp(self):
        self.client.force_login(self.moderator)

    def data(self, **changes):
        return {
            "category": self.category.pk,
            "option_a": "Eat soup in summer",
            "option_b": "Eat ice cream in winter",
            "is_active": "on",
            "next": self.url,
            **changes,
        }

    def test_only_moderators_get_in(self):
        self.assertRedirects(
            Client().get(self.url),
            f"{reverse('accounts:login')}?next={self.url}",
            fetch_redirect_response=False,
        )
        self.client.force_login(self.player)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_each_category_links_to_its_own_page(self):
        page = self.client.get(LIST)
        for category in Category.objects.all():
            url = reverse("moderation:category", args=[category.pk])
            self.assertContains(page, f'<a href="{url}">', count=1)
            questions = self.client.get(url).context["page_obj"]
            self.assertEqual(len(questions), min(category.questions.count(), 25))
            self.assertEqual({q.category for q in questions}, {category})

    def test_page_is_about_the_category(self):
        page = self.client.get(self.url)
        self.assertContains(page, "<h1>Food &amp; Drink</h1>")
        self.assertContains(page, escape(self.category.description))
        self.assertContains(page, "All categories</a>")
        # There's no category menu to filter by, only the one in the add form.
        self.assertNotContains(page, 'id="filter-category"')
        self.assertNotContains(page, "Category, A to Z")
        self.assertContains(
            page, f'<option value="{self.category.pk}" selected>Food &amp; Drink</option>'
        )

    def test_the_address_cannot_switch_category(self):
        page = self.client.get(self.url, {"category": "kids-family"})
        self.assertEqual({q.category for q in page.context["page_obj"]}, {self.category})

    def test_questions_tab_is_unchanged(self):
        page = self.client.get(reverse("moderation:list"), {"category": "food-drink"})
        self.assertContains(page, "<h1>Moderate questions</h1>")
        self.assertContains(page, 'id="filter-category"')
        self.assertNotContains(page, "All categories</a>")

    def test_add_returns_to_the_page(self):
        page = self.client.post(ADD_QUESTION, self.data(), follow=True)
        self.assertRedirects(page, self.url)
        self.assertContains(page, "Question added.")
        self.assertContains(page, f"{in_category("food-drink") + 1} questions")

    def test_edit_returns_to_the_page(self):
        url = reverse("moderation:edit", args=[self.question.pk])
        self.assertContains(self.client.get(self.url), f'href="{url}?next=')
        page = self.client.post(url, self.data(), follow=True)
        self.assertRedirects(page, self.url)
        self.assertContains(page, "Eat soup in summer")

    def test_delete_returns_to_the_page(self):
        url = reverse("moderation:delete", args=[self.question.pk])
        self.assertContains(self.client.get(self.url), f'href="{url}?next=')
        page = self.client.post(url, {"next": self.url}, follow=True)
        self.assertRedirects(page, self.url)
        self.assertContains(page, f"{in_category("food-drink") - 1} questions")

    def test_moving_a_question_takes_it_off_the_page(self):
        other = Category.objects.get(slug="kids-family")
        url = reverse("moderation:edit", args=[self.question.pk])
        page = self.client.post(url, self.data(category=other.pk), follow=True)
        self.assertContains(page, f"{in_category("food-drink") - 1} questions")
        self.assertEqual(other.questions.count(), in_category("kids-family") + 1)

    def test_search_sort_and_status_work(self):
        Question.objects.filter(pk=self.question.pk).update(is_active=False)

        def found(**params):
            return [q.pk for q in self.client.get(self.url, params).context["page_obj"]]

        self.assertEqual(found(status="hidden"), [self.question.pk])
        self.assertEqual(len(found(q="chocolate")), min(matching("food-drink", "chocolate"), 25))
        def ordered(sort):
            page = self.client.get(self.url, {"sort": sort})
            return [q.pk for q in page.context["paginator"].object_list]

        self.assertEqual(ordered("created"), ordered("-created")[::-1])
        page = self.client.get(self.url, {"sort": "name"})
        self.assertContains(page, f'<a href="{self.url}">Clear sorting and filters')

    def test_empty_category(self):
        category = Category.objects.create(name="New", slug="new")
        url = reverse("moderation:category", args=[category.pk])
        self.assertContains(self.client.get(url), "This category has no questions yet.")
        self.assertContains(
            self.client.get(url, {"q": "cat"}), "No questions match."
        )

    def test_missing_category_is_not_found(self):
        self.category.delete()
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_pages_stay_in_the_category(self):
        for i in range(10):
            Question.objects.create(
                category=self.category, option_a=f"extra {i}", option_b="b"
            )
        total = in_category("food-drink") + 10
        pages = -(-total // 25)
        self.assertContains(self.client.get(self.url), f"<span>of {pages}</span>")
        page = self.client.get(self.url, {"page": pages})
        self.assertEqual(len(page.context["page_obj"]), total - 25 * (pages - 1))
        self.assertEqual({q.category for q in page.context["page_obj"]}, {self.category})
