from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from game.models import Category, Question, Vote

from .sorting import QUESTION_SORTS

LIST = reverse("moderation:list")
ADD = reverse("moderation:add")


class QuestionSortingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.moderator = get_user_model().objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.zoo = Category.objects.create(name="zoo", slug="zoo", order=0)
        cls.art = Category.objects.create(name="Art", slug="art", order=1)
        now = timezone.now()
        # first option: (category, days old, shown, votes for a, votes for b)
        for name, (category, age, shown, a, b) in {
            "banana": (cls.zoo, None, True, 2, 2),
            "Apple": (cls.art, None, False, 5, 0),
            "cherry": (cls.zoo, 1, True, 2, 1),
            "Date": (cls.art, 4, True, 0, 0),
        }.items():
            question = Question.objects.create(
                category=category, option_a=name, option_b="other", is_active=shown
            )
            Question.objects.filter(pk=question.pk).update(
                created_at=now - timedelta(days=age) if age else None
            )
            for i, choice in enumerate("a" * a + "b" * b):
                Vote.objects.create(
                    question=question, session_key=f"guest{i}", choice=choice
                )

    def setUp(self):
        self.client.force_login(self.moderator)

    def names(self, **params):
        page = self.client.get(LIST, params)
        return [q.option_a for q in page.context["page_obj"]]

    def test_every_sort(self):
        expected = {
            "game": ["banana", "cherry", "Apple", "Date"],
            "name": ["Apple", "banana", "cherry", "Date"],
            "-name": ["Date", "cherry", "banana", "Apple"],
            "category": ["Apple", "Date", "banana", "cherry"],
            "-created": ["cherry", "Date", "Apple", "banana"],
            "created": ["banana", "Apple", "Date", "cherry"],
            "-votes": ["Apple", "banana", "cherry", "Date"],
            "votes": ["Date", "cherry", "banana", "Apple"],
            "lead": ["banana", "cherry", "Apple", "Date"],
            "-lead": ["Apple", "cherry", "banana", "Date"],
        }
        self.assertEqual(set(expected), set(QUESTION_SORTS))
        for sort, names in expected.items():
            with self.subTest(sort):
                self.assertEqual(self.names(sort=sort), names)

    def test_default_and_unknown_sorts_use_game_order(self):
        for params in ({}, {"sort": "nonsense"}, {"sort": ""}):
            self.assertEqual(
                self.names(**params), ["banana", "cherry", "Apple", "Date"]
            )

    def test_sort_combines_with_filters(self):
        self.assertEqual(
            self.names(category="zoo", sort="-name"), ["cherry", "banana"]
        )
        self.assertEqual(self.names(status="hidden", sort="votes"), ["Apple"])
        self.assertEqual(self.names(q="a", status="shown", sort="name"), ["banana", "Date"])

    def test_lead_uses_the_share_of_votes(self):
        # Ahead by 10 of 100 votes is closer than ahead by 1 of 3.
        question = Question.objects.create(
            category=self.zoo, option_a="Elderberry", option_b="other"
        )
        for i in range(100):
            Vote.objects.create(
                question=question, session_key=f"g{i}", choice="a" if i < 45 else "b"
            )
        self.assertEqual(
            self.names(sort="lead"),
            ["banana", "Elderberry", "cherry", "Apple", "Date"],
        )

    def test_each_question_shows_its_split(self):
        page = self.client.get(LIST)
        self.assertContains(page, "4 votes (50% to 50%)")
        self.assertContains(page, "3 votes (67% to 33%)")
        self.assertContains(page, "0 votes")

    def test_page_keeps_the_choices(self):
        page = self.client.get(LIST, {"sort": "-votes", "status": "shown"})
        self.assertContains(page, '<option value="-votes" selected>')
        self.assertContains(page, '<option value="shown" selected>')
        self.assertContains(page, "Clear sorting and filters")
        self.assertNotContains(self.client.get(LIST), "Clear sorting and filters")

    def test_sort_carries_over_to_other_pages(self):
        for i in range(30):
            Question.objects.create(
                category=self.zoo, option_a=f"extra {i:02}", option_b="other"
            )
        page = self.client.get(LIST, {"sort": "-name"})
        self.assertContains(page, "?sort=-name&amp;page=2")
        both = self.names(sort="-name") + self.names(sort="-name", page=2)
        self.assertEqual(len(set(both)), 34)
        self.assertEqual(both, sorted(both, key=str.lower, reverse=True))

    def test_date_is_recorded_for_new_questions(self):
        data = {
            "category": self.zoo.pk,
            "option_a": "Fig",
            "option_b": "other",
            "is_active": "on",
        }
        self.client.post(ADD, data)
        question = Question.objects.get(option_a="Fig")
        self.assertLess(timezone.now() - question.created_at, timedelta(minutes=1))
        self.assertEqual(self.names(sort="-created")[0], "Fig")
        # Only the three with a known date show one.
        self.assertContains(self.client.get(LIST), "Added <time", count=3)

    def test_editing_keeps_the_date(self):
        question = Question.objects.get(option_a="cherry")
        url = reverse("moderation:edit", args=[question.pk])
        data = {"category": self.zoo.pk, "option_a": "Cherry pie", "option_b": "x"}
        self.client.post(url, data)
        created_at = question.created_at
        question.refresh_from_db()
        self.assertEqual(question.option_a, "Cherry pie")
        self.assertEqual(question.created_at, created_at)
