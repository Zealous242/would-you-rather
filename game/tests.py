from io import StringIO

from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils.html import escape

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

    def test_bank_has_ten_categories_and_reload_adds_nothing(self):
        self.assertEqual(Category.objects.count(), 10)
        self.assertEqual(Question.objects.count(), 200)
        call_command("load_questions", stdout=StringIO())
        self.assertEqual(Question.objects.count(), 200)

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
        data = [self.ask().json() for _ in range(200)]
        self.assertEqual(len({d["id"] for d in data}), 200)
        self.assertEqual(len({d["category"]["slug"] for d in data}), 10)
        self.assertFalse(any(d["restarted"] for d in data))

    def test_exhausted_pool_restarts_without_immediate_repeat(self):
        ids = [self.ask("food-drink").json()["id"] for _ in range(20)]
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
                "answered": None,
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
