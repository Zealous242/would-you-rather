from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.test import Client, TestCase
from django.urls import reverse

from game.models import Question, Vote

User = get_user_model()
PASSWORD = "correct-horse-battery"


class AccountTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("load_questions", stdout=StringIO())
        cls.user = User.objects.create_user("sam", password=PASSWORD)
        cls.first, cls.second = Question.objects.order_by("pk")[:2]

    def log_in(self, client=None, **extra):
        return (client or self.client).post(
            reverse("accounts:login"),
            {"username": "sam", "password": PASSWORD, **extra},
        )

    def register(self, **extra):
        data = {"username": "alex", "password1": PASSWORD, "password2": PASSWORD}
        return self.client.post(reverse("accounts:register"), {**data, **extra})

    def cast(self, question, choice, client=None):
        return (client or self.client).post(
            reverse("game:vote", args=[question.pk]), {"choice": choice}
        )

    def test_guest_sees_login_and_register_and_can_play(self):
        page = self.client.get(reverse("game:index"))
        self.assertContains(page, "Log in")
        self.assertContains(page, "Register")
        self.assertNotContains(page, "Log out")
        self.assertEqual(
            self.client.get(reverse("game:next_question")).status_code, 200
        )
        self.assertEqual(self.cast(self.first, "a").status_code, 200)
        self.assertIsNone(Vote.objects.get().user)

    def test_register_logs_in_and_hashes_password(self):
        self.assertRedirects(self.register(), reverse("game:index"))
        user = User.objects.get(username="alex")
        self.assertTrue(user.check_password(PASSWORD))
        self.assertNotIn(PASSWORD, user.password)
        self.assertFalse(user.is_staff or user.is_superuser)
        page = self.client.get(reverse("game:index"))
        self.assertContains(page, "alex")
        self.assertContains(page, "Log out")

    def test_register_rejects_bad_details(self):
        for details in (
            {"username": "SAM"},
            {"password2": "different-horse"},
            {"password1": "12345", "password2": "12345"},
        ):
            with self.subTest(details):
                response = self.register(**details)
                self.assertContains(response, "errorlist")
        self.assertEqual(User.objects.count(), 1)

    def test_login_and_logout(self):
        self.assertRedirects(self.log_in(), reverse("game:index"))
        self.assertContains(self.client.get(reverse("game:index")), "Log out")
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        response = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(response, reverse("game:index"))
        self.assertNotContains(self.client.get(reverse("game:index")), "Log out")

    def test_wrong_password_is_rejected(self):
        response = self.log_in(password="wrong")
        self.assertContains(response, "errorlist nonfield")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_logged_in_users_skip_the_forms(self):
        self.log_in()
        for name in ("accounts:login", "accounts:register"):
            self.assertRedirects(self.client.get(reverse(name)), reverse("game:index"))

    def test_chosen_categories_survive_login_and_register(self):
        target = "/?category=food-drink&category=kids-family"
        self.assertRedirects(self.log_in(next=target), target)
        self.client.logout()
        page = self.client.get(reverse("accounts:register"), {"next": target})
        self.assertContains(
            page, "?next=%2F%3Fcategory%3Dfood-drink%26category%3Dkids-family"
        )
        self.assertRedirects(self.register(next=target), target)

    def test_next_cannot_leave_the_site(self):
        evil = "https://evil.example/"
        self.assertRedirects(self.log_in(next=evil), reverse("game:index"))
        self.client.logout()
        for name in ("accounts:login", "accounts:register"):
            page = self.client.get(reverse(name), {"next": evil})
            self.assertNotContains(page, "evil.example")
        self.assertRedirects(self.register(next=evil), reverse("game:index"))

    def test_guest_votes_move_to_the_account_on_login(self):
        self.cast(self.first, "a")
        self.log_in()
        vote = Vote.objects.get()
        self.assertEqual((vote.user, vote.session_key), (self.user, ""))
        # Answering again changes that vote instead of adding a second one.
        data = self.cast(self.first, "b").json()
        self.assertEqual((data["total"], data["percent_b"]), (1, 100))

    def test_guest_votes_move_to_a_new_account(self):
        self.cast(self.first, "a")
        self.register()
        self.assertEqual(Vote.objects.get().user.username, "alex")

    def test_account_answer_wins_over_guest_answer(self):
        Vote.objects.create(question=self.first, user=self.user, choice="a")
        self.cast(self.first, "b")
        self.cast(self.second, "b")
        self.log_in()
        self.assertCountEqual(
            Vote.objects.values_list("question_id", "choice", "user_id"),
            [
                (self.first.pk, "a", self.user.pk),
                (self.second.pk, "b", self.user.pk),
            ],
        )

    def test_other_guests_votes_are_left_alone(self):
        self.cast(self.first, "b", Client())
        self.cast(self.first, "a")
        self.log_in()
        self.assertEqual(Vote.objects.filter(user=None).count(), 1)
        self.assertEqual(Vote.objects.filter(user=self.user).count(), 1)

    def test_one_vote_per_account_across_devices(self):
        phone = Client()
        self.log_in()
        self.log_in(phone)
        self.cast(self.first, "a")
        data = self.cast(self.first, "b", phone).json()
        self.assertEqual((data["total"], data["answered"]), (1, 1))

    def test_account_continues_past_answered_questions_on_new_device(self):
        questions = Question.objects.filter(category__slug="food-drink").order_by("pk")
        for question in questions[1:]:
            Vote.objects.create(question=question, user=self.user, choice="a")
        self.log_in()
        self.assertContains(
            self.client.get(reverse("game:index")), '<strong id="answered">19</strong>'
        )
        url, ask = reverse("game:next_question"), {"category": "food-drink"}
        self.assertEqual(self.client.get(url, ask).json()["id"], questions[0].pk)
        # Nothing new left, so answered questions come round again.
        self.assertNotEqual(self.client.get(url, ask).json()["id"], questions[0].pk)

    def test_voting_after_logout_is_a_guest_vote(self):
        self.log_in()
        self.cast(self.first, "a")
        self.client.post(reverse("accounts:logout"))
        self.cast(self.first, "b")
        self.assertEqual(Vote.objects.filter(user=None).count(), 1)
        self.assertEqual(Vote.objects.get(user=self.user).choice, "a")

    def test_logging_in_keeps_the_question_on_screen(self):
        url = reverse("game:next_question")
        asked = self.client.get(url).json()["id"]
        self.cast(Question.objects.get(pk=asked), "a")
        self.log_in()
        data = self.client.get(url, {"resume": 1}).json()
        self.assertEqual((data["id"], data["result"]["choice"]), (asked, "a"))


@mock.patch.dict("os.environ", {"TEST_USER_PASSWORD": PASSWORD})
class TestUsersCommandTests(TestCase):
    def run_command(self, *args):
        call_command("test_users", *args, stdout=StringIO())

    def test_creates_three_moderators_and_four_regular_users(self):
        for _ in range(2):  # running it again changes nothing
            self.run_command()
            users = User.objects.all()
            self.assertEqual(len(users), 7)
            moderators = [u for u in users if u.has_perm("game.delete_question")]
            self.assertEqual(
                sorted(u.username for u in moderators),
                ["testmod1", "testmod2", "testmod3"],
            )
            for user in users:
                self.assertTrue(user.check_password(PASSWORD))
                self.assertFalse(user.is_staff or user.is_superuser)

    def test_resets_a_changed_role(self):
        self.run_command()
        call_command("moderator", "testuser1", stdout=StringIO())
        self.run_command()
        user = User.objects.get(username="testuser1")
        self.assertFalse(user.has_perm("game.change_question"))

    def test_remove_leaves_other_users_alone(self):
        User.objects.create_user("sam")
        self.run_command()
        self.run_command("--remove")
        self.assertEqual(User.objects.get().username, "sam")

    def test_needs_a_strong_password(self):
        for password in ("", "password"):
            with mock.patch.dict("os.environ", {"TEST_USER_PASSWORD": password}):
                with self.assertRaises(CommandError):
                    self.run_command()
        self.assertEqual(User.objects.count(), 0)
