from datetime import timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from game.models import Question, Vote

from .models import Answer, PlaySession

User = get_user_model()
PASSWORD = "correct-horse-battery"
HOME = reverse("game:index")
NEW = reverse("history:new")
RESET = reverse("history:reset")
ASK = reverse("game:next_question")


class SessionControlTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.user = User.objects.create_user("sam", password=PASSWORD)
        cls.questions = list(Question.objects.order_by("pk")[:4])

    def cast(self, number, choice="a", client=None, minutes=0):
        later = timezone.now() + timedelta(minutes=minutes)
        with mock.patch("history.record.timezone.now", return_value=later):
            return (client or self.client).post(
                reverse("game:vote", args=[self.questions[number].pk]),
                {"choice": choice},
            ).json()

    def log_in(self, client=None):
        (client or self.client).post(
            reverse("accounts:login"), {"username": "sam", "password": PASSWORD}
        )

    def sizes(self):
        return [s.answers.count() for s in PlaySession.objects.order_by("pk")]

    def choice(self, number):
        vote = Vote.objects.filter(question=self.questions[number]).first()
        return vote and vote.choice

    # The count on the game page

    def test_session_count(self):
        self.assertContains(self.client.get(HOME), '<strong id="session-count">0<')
        self.assertEqual(self.cast(0)["session"], 1)
        self.assertEqual(self.cast(0, "b")["session"], 1)
        self.assertEqual(self.cast(1)["session"], 2)
        self.assertContains(self.client.get(HOME), '<strong id="session-count">2<')

    def test_session_count_restarts_but_total_does_not(self):
        self.cast(0)
        self.client.post(NEW)
        data = self.cast(1)
        self.assertEqual((data["session"], data["answered"]), (1, 2))

    # Starting a new session

    def test_new_session_keeps_the_last_one(self):
        self.cast(0)
        self.cast(1)
        page = self.client.post(NEW, follow=True)
        self.assertRedirects(page, HOME)
        self.assertContains(page, "New session started.")
        self.cast(2)
        self.assertEqual(self.sizes(), [2, 1])
        self.assertEqual(Vote.objects.count(), 3)

    def test_new_session_starts_fresh_questions(self):
        asked = self.client.get(ASK).json()["id"]
        for _ in range(5):
            self.client.get(ASK)
        self.client.post(NEW)
        self.assertNotIn("seen_questions", self.client.session)
        self.assertNotIn("current_question", self.client.session)
        # There's nothing to resume, so this is a newly picked question.
        data = self.client.get(ASK, {"resume": 1}).json()
        self.assertEqual(self.client.session["seen_questions"], [data["id"]])
        self.assertIsNotNone(asked)

    def test_new_session_without_one_is_harmless(self):
        self.assertRedirects(self.client.post(NEW), HOME)
        self.assertEqual(PlaySession.objects.count(), 0)

    def test_accounts_stay_logged_in(self):
        self.log_in()
        self.cast(0)
        self.client.post(NEW)
        self.cast(1)
        self.client.post(RESET)
        self.assertContains(self.client.get(HOME), "Account menu for sam")
        self.assertEqual(PlaySession.objects.get().user, self.user)

    # Resetting

    def test_confirmation_changes_nothing(self):
        self.cast(0)
        self.cast(1)
        page = self.client.get(RESET)
        self.assertContains(page, "Your 2 answers in this session will be removed")
        self.assertEqual(self.sizes(), [2])

    def test_reset_removes_answers_and_votes(self):
        self.cast(0)
        self.cast(1)
        page = self.client.post(RESET, follow=True)
        self.assertRedirects(page, HOME)
        self.assertContains(page, "Session reset.")
        self.assertContains(page, '<strong id="answered">0<')
        self.assertContains(page, '<strong id="session-count">0<')
        self.assertEqual(
            (PlaySession.objects.count(), Answer.objects.count(), Vote.objects.count()),
            (0, 0, 0),
        )
        self.assertNotIn("seen_questions", self.client.session)
        self.assertEqual(self.cast(2)["session"], 1)

    def test_reset_leaves_earlier_sessions_alone(self):
        self.cast(0)
        self.client.post(NEW)
        self.cast(1)
        self.client.post(RESET)
        self.assertEqual(self.sizes(), [1])
        self.assertEqual((self.choice(0), self.choice(1)), ("a", None))

    def test_reset_goes_back_to_an_earlier_answer(self):
        self.cast(0, "a")
        self.client.post(NEW)
        self.cast(0, "b", minutes=1)
        self.cast(1, "b", minutes=2)
        self.client.post(RESET)
        self.assertEqual((self.choice(0), self.choice(1)), ("a", None))

    def test_reset_uses_the_latest_other_answer(self):
        self.cast(0, "a")
        self.client.post(NEW)
        self.cast(0, "b", minutes=1)
        self.client.post(NEW)
        self.cast(0, "a", minutes=2)
        self.client.post(RESET)
        self.assertEqual(self.choice(0), "b")

    def test_reset_leaves_other_players_alone(self):
        other = Client()
        self.cast(0, "a", other)
        self.cast(0, "b")
        self.client.post(RESET)
        self.assertEqual(Vote.objects.get().choice, "a")
        self.assertEqual(self.sizes(), [1])

    def test_reset_leaves_other_devices_alone(self):
        phone = Client()
        self.log_in()
        self.log_in(phone)
        self.cast(0, "a", phone)
        self.cast(1, "a")
        self.client.post(RESET)
        self.assertEqual(self.sizes(), [1])
        self.assertEqual((self.choice(0), self.choice(1)), ("a", None))

    def test_reset_after_logging_in_covers_the_guest_answers(self):
        self.cast(0)
        self.log_in()
        self.cast(1)
        self.client.post(RESET)
        self.assertEqual((Vote.objects.count(), Answer.objects.count()), (0, 0))

    def test_reset_copes_with_a_deleted_question(self):
        self.cast(0)
        self.cast(1)
        self.questions[0].delete()
        self.client.post(RESET)
        self.assertEqual((Vote.objects.count(), Answer.objects.count()), (0, 0))

    def test_nothing_to_reset(self):
        for send in (self.client.get, self.client.post):
            page = send(RESET, follow=True)
            self.assertRedirects(page, HOME)
            self.assertContains(page, "There&#x27;s no session to reset.")

    def test_a_finished_session_cannot_be_reset(self):
        self.cast(0, minutes=-31)
        self.client.post(RESET)
        self.assertEqual(self.sizes(), [1])
        self.assertEqual(self.choice(0), "a")

    # Safety

    def test_changes_need_post_and_a_csrf_token(self):
        self.assertEqual(self.client.get(NEW).status_code, 405)
        strict = Client(enforce_csrf_checks=True)
        for url in (NEW, RESET):
            self.assertEqual(strict.post(url).status_code, 403)

    def test_returns_to_the_chosen_categories_and_stays_on_the_site(self):
        back = "/?category=food-drink"
        self.cast(0)
        self.assertRedirects(self.client.post(NEW, {"next": back}), back)
        self.cast(0)
        self.assertContains(
            self.client.get(RESET, {"next": back}), f'name="next" value="{back}"'
        )
        self.assertRedirects(self.client.post(RESET, {"next": back}), back)
        for url in (NEW, RESET):
            self.cast(0)
            response = self.client.post(url, {"next": "https://evil.example/"})
            self.assertRedirects(response, HOME)

    # The controls

    def test_only_the_current_session_has_controls_in_history(self):
        self.cast(0)
        self.client.post(NEW)
        self.cast(1)
        old, current = PlaySession.objects.order_by("pk")
        for session, count in ((old, 0), (current, 1)):
            page = self.client.get(reverse("history:detail", args=[session.pk]))
            self.assertContains(page, f'action="{NEW}"', count=count)
            self.assertContains(page, f'href="{RESET}?', count=count)

    def test_game_has_controls(self):
        page = self.client.get(HOME)
        self.assertContains(page, f'action="{NEW}"', count=1)
        self.assertContains(page, f'href="{RESET}"', count=1)

    def test_questions_say_whether_they_already_count(self):
        # The page uses this to update the count before the vote is saved.
        asked = self.client.get(ASK).json()
        self.assertFalse(asked["in_session"])
        self.client.post(reverse("game:vote", args=[asked["id"]]), {"choice": "a"})
        self.assertTrue(self.client.get(ASK, {"resume": 1}).json()["in_session"])
        self.client.post(NEW)
        Question.objects.exclude(pk=asked["id"]).update(is_active=False)
        self.assertFalse(self.client.get(ASK).json()["in_session"])

    def test_alerts_can_be_dismissed(self):
        page = self.client.post(NEW, follow=True)
        self.assertContains(page, 'class="notice"', count=1)
        self.assertContains(page, "game/notices.js", count=1)
        # It's only shown once, even if it wasn't dismissed.
        self.assertNotContains(self.client.get(HOME), 'class="notice"')
