from datetime import timedelta
from importlib import import_module
from io import StringIO
from types import SimpleNamespace
from unittest import mock

from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from game.models import Question, Vote

from .models import Answer, PlaySession
from .views import ANSWER_SORTS, SORTS

User = get_user_model()
PASSWORD = "correct-horse-battery"
LIST = reverse("history:list")


class HistoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.user = User.objects.create_user("sam", password=PASSWORD)
        cls.questions = list(Question.objects.order_by("pk")[:4])

    def cast(self, number, choice="a", client=None, minutes=0):
        """Answer a question, as if this many minutes from now."""
        later = timezone.now() + timedelta(minutes=minutes)
        with mock.patch("history.record.timezone.now", return_value=later):
            response = (client or self.client).post(
                reverse("game:vote", args=[self.questions[number].pk]),
                {"choice": choice},
            )
        self.assertEqual(response.status_code, 200)

    def log_in(self, client=None):
        (client or self.client).post(
            reverse("accounts:login"), {"username": "sam", "password": PASSWORD}
        )

    def sizes(self):
        """How many answers each session has, oldest first."""
        return [s.answers.count() for s in PlaySession.objects.order_by("pk")]

    # Recording

    def test_answers_close_together_share_a_session(self):
        self.cast(0)
        self.cast(1, "b", minutes=20)
        self.cast(2, minutes=45)
        self.assertEqual(self.sizes(), [3])
        session = PlaySession.objects.get()
        length = session.last_answered_at - session.started_at
        self.assertEqual(round(length.total_seconds() / 60), 45)

    def test_a_long_gap_starts_a_new_session(self):
        self.cast(0)
        self.cast(1, minutes=31)
        self.assertEqual(self.sizes(), [1, 1])

    def test_logging_out_ends_the_session(self):
        self.log_in()
        self.cast(0)
        self.client.post(reverse("accounts:logout"))
        self.log_in()
        self.cast(1)
        self.assertEqual(self.sizes(), [1, 1])
        self.assertEqual(PlaySession.objects.filter(user=self.user).count(), 2)

    def test_each_browser_has_its_own_session(self):
        phone = Client()
        self.log_in()
        self.log_in(phone)
        self.cast(0)
        self.cast(1, client=phone)
        self.cast(2)
        self.assertEqual(self.sizes(), [2, 1])

    def test_changing_an_answer_replaces_it_within_a_session(self):
        self.cast(0, "a")
        self.cast(0, "b")
        self.assertEqual(Answer.objects.get().choice, "b")

    def test_answering_again_later_is_recorded_in_both_sessions(self):
        self.cast(0, "a")
        self.cast(0, "b", minutes=60)
        answers = Answer.objects.order_by("pk").values_list("choice", flat=True)
        self.assertEqual(list(answers), ["a", "b"])
        self.assertEqual(Vote.objects.count(), 1)

    def test_skipped_questions_are_not_recorded(self):
        self.client.get(reverse("game:next_question"))
        self.assertEqual(PlaySession.objects.count(), 0)

    def test_guest_session_moves_to_the_account_and_continues(self):
        self.cast(0)
        self.log_in()
        self.cast(1)
        session = PlaySession.objects.get()
        self.assertEqual((session.user, session.session_key), (self.user, ""))
        self.assertEqual(session.answers.count(), 2)

    def test_deleting_an_account_deletes_its_history(self):
        self.log_in()
        self.cast(0)
        self.user.delete()
        self.assertEqual(Answer.objects.count(), 0)

    # Pages

    def test_list_shows_sessions_newest_first_with_totals(self):
        self.log_in()
        self.cast(0)
        self.cast(1)
        self.cast(2, minutes=90)
        sessions = self.client.get(LIST).context["sessions"]
        self.assertEqual([s.answer_count for s in sessions], [1, 2])
        self.assertContains(
            self.client.get(LIST), "<strong>2</strong> questions", html=False
        )

    def test_list_shows_date_and_time(self):
        self.cast(0)
        session = PlaySession.objects.get()
        page = self.client.get(LIST)
        self.assertContains(page, session.started_at.strftime("%H:%M UTC"))
        self.assertContains(page, f'datetime="{session.started_at.isoformat()[:19]}')
        self.assertContains(page, '<span class="badge">Current</span>')

    def test_detail_shows_what_was_answered(self):
        self.cast(0, "b")
        self.cast(1, "a")
        page = self.client.get(
            reverse("history:detail", args=[PlaySession.objects.get().pk])
        )
        self.assertContains(page, "2 questions")
        self.assertContains(
            page,
            f'<div class="choice picked"><span>Your pick</span>'
            f"{self.questions[0].option_b}</div>",
            html=True,
        )
        self.assertContains(page, "<span>Your pick</span>", count=2)

    def test_history_keeps_what_was_answered_after_changes(self):
        self.cast(0)
        self.cast(1)
        before = self.questions[0].option_a
        Question.objects.filter(pk=self.questions[0].pk).update(option_a="Reworded")
        self.questions[1].delete()
        page = self.client.get(
            reverse("history:detail", args=[PlaySession.objects.get().pk])
        )
        self.assertContains(page, before)
        self.assertNotContains(page, "Reworded")
        self.assertContains(page, "No longer in the game", count=1)
        self.assertContains(page, "2 questions")

    def test_players_cannot_see_each_others_sessions(self):
        self.log_in()
        self.cast(0)
        url = reverse("history:detail", args=[PlaySession.objects.get().pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        other = Client()
        other.force_login(User.objects.create_superuser("owner"))
        playing_guest = Client()
        self.cast(1, client=playing_guest)
        for client in (other, playing_guest, Client()):
            self.assertEqual(client.get(url).status_code, 404)
            self.assertNotIn(url, client.get(LIST).content.decode())

    def test_logging_out_hides_the_history(self):
        self.log_in()
        self.cast(0)
        self.client.post(reverse("accounts:logout"))
        self.assertEqual(len(self.client.get(LIST).context["sessions"]), 0)

    def test_empty_history_and_guest_note(self):
        page = self.client.get(LIST)
        self.assertContains(page, "You haven't answered any questions yet")
        self.assertContains(page, "playing as a guest")
        self.log_in()
        self.assertNotContains(self.client.get(LIST), "playing as a guest")

    def test_links_to_history(self):
        home = reverse("game:index")
        self.assertContains(self.client.get(home), f'href="{LIST}"', count=2)
        self.log_in()
        self.assertContains(self.client.get(home), "Your history")

    # Votes from before sessions were recorded

    def test_past_votes_become_sessions(self):
        start = timezone.now() - timedelta(days=1)
        for player, number, minutes in (
            ({"user": self.user}, 0, 0),
            ({"user": self.user}, 1, 10),
            ({"user": self.user}, 2, 100),
            ({"session_key": "guest"}, 0, 12),
        ):
            vote = Vote.objects.create(
                question=self.questions[number], choice="a", **player
            )
            Vote.objects.filter(pk=vote.pk).update(
                created_at=start + timedelta(minutes=minutes)
            )
        migration = import_module("history.migrations.0002_backfill")
        migration.sessions_from_votes(apps, SimpleNamespace(connection=connection))
        self.assertCountEqual(
            [
                (s.user_id, s.session_key, s.answers.count())
                for s in PlaySession.objects.all()
            ],
            [(self.user.pk, "", 2), (self.user.pk, "", 1), (None, "guest", 1)],
        )
        first = PlaySession.objects.filter(user=self.user).order_by("started_at")[0]
        self.assertEqual(first.started_at, start)
        self.assertEqual(first.last_answered_at, start + timedelta(minutes=10))

    def test_every_answer_is_introduced(self):
        for number in range(3):
            self.cast(number)
        page = self.client.get(
            reverse("history:detail", args=[PlaySession.objects.get().pk])
        )
        self.assertContains(page, 'class="prompt">Would you rather', count=3)


class HistorySortingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("sam")
        cls.other = User.objects.create_user("alex")
        now = timezone.now()
        # (days ago, minutes long, questions)
        cls.sessions = {}
        for name, (user, age, length, answers) in {
            "old": (cls.user, 9, 5, 3),
            "middle": (cls.user, 5, 40, 1),
            "new": (cls.user, 1, 20, 2),
            "someone else's": (cls.other, 2, 99, 9),
        }.items():
            start = now - timedelta(days=age)
            session = PlaySession.objects.create(
                user=user,
                started_at=start,
                last_answered_at=start + timedelta(minutes=length),
            )
            cls.sessions[session.pk] = name
            for _ in range(answers):
                Answer.objects.create(
                    play_session=session,
                    category_name="c",
                    option_a="a",
                    option_b="b",
                    choice="a",
                    answered_at=start,
                )

    def setUp(self):
        self.client.force_login(self.user)

    def names(self, **params):
        page = self.client.get(LIST, params)
        return [self.sessions[s.pk] for s in page.context["sessions"]]

    def test_every_sort(self):
        expected = {
            "-date": ["new", "middle", "old"],
            "date": ["old", "middle", "new"],
            "-questions": ["old", "new", "middle"],
            "questions": ["middle", "new", "old"],
            "-length": ["middle", "new", "old"],
            "length": ["old", "new", "middle"],
        }
        self.assertEqual(set(expected), set(SORTS))
        for sort, names in expected.items():
            with self.subTest(sort):
                self.assertEqual(self.names(sort=sort), names)

    def test_default_and_unknown_sorts_are_newest_first(self):
        for params in ({}, {"sort": "nonsense"}, {"sort": ""}):
            self.assertEqual(self.names(**params), ["new", "middle", "old"])

    def test_page_keeps_the_choice(self):
        page = self.client.get(LIST, {"sort": "-length"})
        self.assertContains(page, '<option value="-length" selected>')
        self.assertContains(page, "3 sessions")

    def test_sort_carries_over_to_other_pages(self):
        now = timezone.now()
        for i in range(25):
            PlaySession.objects.create(
                user=self.user, started_at=now, last_answered_at=now
            )
        page = self.client.get(LIST, {"sort": "-questions"})
        self.assertContains(page, "?sort=-questions&amp;page=2")
        self.assertEqual(self.sessions[page.context["sessions"][0].pk], "old")

    def test_page_controls(self):
        self.assertNotContains(self.client.get(LIST), 'class="pages"')
        now = timezone.now()
        PlaySession.objects.bulk_create(
            PlaySession(user=self.user, started_at=now, last_answered_at=now)
            for _ in range(60)
        )
        first = '<a href="?sort=date&amp;page=1" aria-label="First page"'
        last = '<a href="?sort=date&amp;page=4" aria-label="Last page"'
        page = self.client.get(LIST, {"sort": "date", "page": 2})
        self.assertContains(page, first)
        self.assertContains(page, last)
        self.assertContains(
            page, '<input type="hidden" name="sort" value="date">', html=True
        )
        for typed, shown in (("3", 3), ("999", 4), ("cat", 1)):
            page = self.client.get(LIST, {"page": typed})
            self.assertContains(page, f'max="4" value="{shown}"')

    def test_no_sorting_for_a_single_session(self):
        self.client.force_login(self.other)
        page = self.client.get(LIST)
        self.assertNotContains(page, "Sort by")
        self.assertContains(page, "1 session<")


class AnswerSortingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("sam")
        now = timezone.now()
        cls.session = PlaySession.objects.create(
            user=cls.user, started_at=now, last_answered_at=now
        )
        # In the order answered: (category, first option, second option, choice)
        for minute, (category, a, b, choice) in enumerate(
            [
                ("zoo", "cherry", "Yam", "b"),
                ("Art", "Apple", "zebra", "a"),
                ("zoo", "banana", "Mango", "b"),
                ("music", "Date", "x", "a"),
            ]
        ):
            Answer.objects.create(
                play_session=cls.session,
                category_name=category,
                option_a=a,
                option_b=b,
                choice=choice,
                answered_at=now + timedelta(minutes=minute),
            )
        cls.url = reverse("history:detail", args=[cls.session.pk])

    def setUp(self):
        self.client.force_login(self.user)

    def names(self, **params):
        return [a.option_a for a in self.client.get(self.url, params).context["answers"]]

    def test_every_sort(self):
        expected = {
            "date": ["cherry", "Apple", "banana", "Date"],
            "-date": ["Date", "banana", "Apple", "cherry"],
            "category": ["Apple", "Date", "cherry", "banana"],
            "-category": ["cherry", "banana", "Date", "Apple"],
            "name": ["Apple", "banana", "cherry", "Date"],
            "-name": ["Date", "cherry", "banana", "Apple"],
            # Picks: Yam, Apple, Mango, Date
            "pick": ["Apple", "Date", "banana", "cherry"],
            "-pick": ["cherry", "banana", "Date", "Apple"],
        }
        self.assertEqual(set(expected), set(ANSWER_SORTS))
        for sort, names in expected.items():
            with self.subTest(sort):
                self.assertEqual(self.names(sort=sort), names)

    def test_default_and_unknown_sorts_use_the_order_answered(self):
        for params in ({}, {"sort": "nonsense"}, {"sort": ""}):
            self.assertEqual(
                self.names(**params), ["cherry", "Apple", "banana", "Date"]
            )

    def test_page_keeps_the_choice(self):
        page = self.client.get(self.url, {"sort": "-pick"})
        self.assertContains(page, '<option value="-pick" selected>')
        self.assertContains(page, "4 questions")

    def test_no_sorting_for_a_single_answer(self):
        self.session.answers.exclude(option_a="Date").delete()
        page = self.client.get(self.url)
        self.assertNotContains(page, "Sort by")
        self.assertContains(page, "1 question<")
