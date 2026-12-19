from io import StringIO

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.html import escape

from .bank import CATEGORIES, QUESTIONS, in_category
from .models import Category, Question, Vote


class GameTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())

    def ask(self, *slugs):
        return self.client.get(reverse("game:next_question"), {"category": slugs})

    def cast(self, question, choice, client=None):
        return (client or self.client).post(
            reverse("game:vote", args=[question.pk]), {"choice": choice}
        )

    def test_bank_loads_everything_and_reload_adds_nothing(self):
        self.assertEqual(Category.objects.count(), CATEGORIES)
        self.assertEqual(Question.objects.count(), QUESTIONS)
        call_command("load_questions", "--add-missing", stdout=StringIO())
        self.assertEqual(Question.objects.count(), QUESTIONS)

    def test_reload_only_restores_deleted_questions_when_asked(self):
        Question.objects.first().delete()
        call_command("load_questions", stdout=StringIO())
        self.assertEqual(Question.objects.count(), QUESTIONS - 1)
        call_command("load_questions", "--add-missing", stdout=StringIO())
        self.assertEqual(Question.objects.count(), QUESTIONS)

    def test_gaming_categories_have_all_their_questions(self):
        for name in (
            "Gaming Superpowers",
            "Funny Gaming Scenarios",
            "Competitive Gaming",
            "Video Game Worlds",
            "Brutal Gaming Dilemmas",
            "Gaming Setups",
        ):
            category = Category.objects.get(name=name)
            self.assertEqual(category.questions.count(), in_category(category.slug))
        brutal = Category.objects.get(slug="brutal-gaming-dilemmas")
        # Split at the first "or", as the option itself has one in it.
        self.assertTrue(
            brutal.questions.filter(
                option_a="Know every secret and ending before playing",
                option_b="Never be able to look up a guide, walkthrough or tutorial again",
            ).exists()
        )

    def test_category_option_loads_only_those_categories(self):
        deleted = Question.objects.filter(category__slug="food-drink").first()
        deleted.delete()
        gaming = Category.objects.filter(slug__in=["gaming-superpowers", "video-game-worlds"])
        Question.objects.filter(category__in=gaming).delete()
        gaming.delete()
        call_command(
            "load_questions",
            "--category", "gaming-superpowers",
            "--category", "video-game-worlds",
            stdout=StringIO(),
        )
        # The two categories are back, after every other one...
        self.assertEqual(Question.objects.count(), QUESTIONS - 1)
        highest = Category.objects.exclude(slug__in=["gaming-superpowers", "video-game-worlds"])
        highest = max(c.order for c in highest)
        self.assertEqual(
            sorted(Category.objects.filter(slug__in=["gaming-superpowers", "video-game-worlds"])
                   .values_list("order", flat=True)),
            [highest + 1, highest + 2],
        )
        # ...but the deleted question from another category isn't.
        self.assertFalse(Question.objects.filter(pk=deleted.pk).exists())

    def test_category_option_refuses_unknown_slugs(self):
        from django.core.management.base import CommandError

        with self.assertRaisesMessage(CommandError, "nope"):
            call_command("load_questions", "--category", "nope", stdout=StringIO())

    def test_index_lists_every_category(self):
        response = self.client.get(reverse("game:index"))
        for category in Category.objects.all():
            self.assertContains(response, escape(category.name))

    def test_index_restores_selection_from_url(self):
        response = self.client.get(reverse("game:index"), {"category": "food-drink"})
        self.assertContains(response, " checked>", count=1)

    def test_single_category_only_returns_that_category(self):
        for _ in range(45):
            data = self.ask("food-drink").json()
            self.assertEqual(data["category"]["slug"], "food-drink")

    def test_multiple_categories_stay_within_selection(self):
        wanted = {"food-drink", "kids-family"}
        got = {self.ask(*wanted).json()["category"]["slug"] for _ in range(40)}
        self.assertEqual(got, wanted)

    def test_no_category_draws_on_every_category_without_repeats(self):
        data = [self.ask().json() for _ in range(QUESTIONS)]
        self.assertEqual(len({d["id"] for d in data}), QUESTIONS)
        self.assertEqual(len({d["category"]["slug"] for d in data}), CATEGORIES)
        self.assertFalse(any(d["restarted"] for d in data))

    def test_exhausted_pool_restarts_without_immediate_repeat(self):
        total = Question.objects.filter(category__slug="food-drink").count()
        ids = [self.ask("food-drink").json()["id"] for _ in range(total)]
        data = self.ask("food-drink").json()
        self.assertTrue(data["restarted"])
        self.assertNotEqual(data["id"], ids[-1])
        self.assertFalse(self.ask("food-drink").json()["restarted"])

    def test_unknown_category_is_404(self):
        self.assertEqual(self.ask("nope").status_code, 404)

    def test_inactive_questions_are_never_served(self):
        Question.objects.filter(category__slug="food-drink").update(is_active=False)
        self.assertEqual(self.ask("food-drink").status_code, 404)

    def test_results_combine_players(self):
        question = Question.objects.first()
        self.cast(question, "a", Client())
        self.cast(question, "a", Client())
        data = self.cast(question, "b", Client()).json()
        self.assertEqual(
            data,
            {
                "choice": "b",
                "answered": 1,
                "session": 1,
                "total": 3,
                "percent_a": 67,
                "percent_b": 33,
            },
        )

    def test_voting_again_moves_the_vote(self):
        question = Question.objects.first()
        self.cast(question, "a")
        data = self.cast(question, "b").json()
        self.assertEqual((data["total"], data["percent_b"]), (1, 100))

    def test_invalid_votes_are_rejected(self):
        question = Question.objects.first()
        url = reverse("game:vote", args=[question.pk])
        self.assertEqual(self.cast(question, "c").status_code, 400)
        self.assertEqual(self.client.get(url).status_code, 405)
        missing = self.client.post(reverse("game:vote", args=[99999]), {"choice": "a"})
        self.assertEqual(missing.status_code, 404)
        strict = Client(enforce_csrf_checks=True)
        self.assertEqual(self.cast(question, "a", strict).status_code, 403)
        self.assertEqual(Vote.objects.count(), 0)

    def test_categories_keep_their_set_order(self):
        categories = self.client.get(reverse("game:index")).context["categories"]
        self.assertEqual(
            [c.order for c in categories], list(range(Category.objects.count()))
        )

    def resume(self, *slugs):
        return self.client.get(
            reverse("game:next_question"), {"resume": 1, "category": slugs}
        ).json()

    def test_refresh_keeps_the_unanswered_question(self):
        asked = self.ask().json()
        for _ in range(3):
            data = self.resume()
            self.assertEqual(data["id"], asked["id"])
            self.assertIsNone(data["result"])

    def test_refresh_keeps_the_answer_and_total(self):
        asked = Question.objects.get(pk=self.ask().json()["id"])
        self.cast(asked, "b")
        data = self.resume()
        self.assertEqual(data["id"], asked.pk)
        self.assertEqual(
            data["result"],
            {
                "choice": "b",
                "answered": 1,
                "session": 1,
                "total": 1,
                "percent_a": 0,
                "percent_b": 100,
            },
        )
        self.assertContains(
            self.client.get(reverse("game:index")), '<strong id="answered">1</strong>'
        )

    def test_first_visit_has_nothing_to_resume(self):
        self.assertIsNone(self.resume()["result"])
        self.assertContains(
            Client().get(reverse("game:index")), '<strong id="answered">0</strong>'
        )

    def test_next_question_moves_on_from_the_saved_one(self):
        first = self.ask().json()["id"]
        second = self.ask().json()["id"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.resume()["id"], second)

    def test_resume_respects_the_chosen_categories(self):
        asked = self.ask("food-drink").json()["id"]
        self.assertEqual(self.resume("food-drink", "kids-family")["id"], asked)
        self.assertEqual(
            self.resume("kids-family")["category"]["slug"], "kids-family"
        )

    def test_resume_skips_a_hidden_question(self):
        asked = self.ask().json()["id"]
        Question.objects.filter(pk=asked).update(is_active=False)
        self.assertNotEqual(self.resume()["id"], asked)

    def test_repeated_question_is_not_shown_as_already_answered(self):
        Question.objects.exclude(category__slug="food-drink").delete()
        for _ in range(Question.objects.count()):
            self.cast(Question.objects.get(pk=self.ask().json()["id"]), "a")
        repeat = self.ask().json()
        self.assertTrue(repeat["restarted"])
        self.assertIsNone(self.resume()["result"])

    def test_vote_after_session_expires_gets_a_new_session(self):
        first, second = Question.objects.order_by("pk")[:2]
        for client in (self.client, Client()):
            client.get(reverse("game:next_question"))
            client.session.delete()
            self.cast(first, "a", client)
            self.assertEqual(self.cast(second, "a", client).json()["answered"], 2)
        keys = set(Vote.objects.values_list("session_key", flat=True))
        self.assertEqual(len(keys), 2)
        self.assertNotIn("", keys)

    def test_page_has_a_reset_button_for_categories(self):
        page = self.client.get(reverse("game:index"), {"category": "food-drink"})
        self.assertContains(page, 'id="reset" aria-label="Reset categories"', count=1)

    def test_page_has_an_apply_button_beside_reset(self):
        page = self.client.get(reverse("game:index"))
        self.assertContains(page, 'id="apply">Apply Filters</button>', count=1)

    def test_question_is_introduced(self):
        page = self.client.get(reverse("game:index"))
        self.assertContains(
            page,
            '<h1 class="prompt">Would you rather<span>&hellip;</span></h1>',
            html=True,
        )
        self.assertContains(page, "<h1", count=1)
