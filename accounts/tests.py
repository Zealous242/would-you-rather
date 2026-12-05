import re
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from game.models import Question, Vote

from .models import Preferences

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
            # It's never offered as somewhere to go. (The theme button does
            # keep this page's own address, query and all, to come back to.)
            for attribute in ("href", "action", 'name="next" value'):
                self.assertNotContains(page, f'{attribute}="{evil}')
                self.assertNotContains(page, f'{attribute}="?next={evil}')
            for link in ("login", "register"):
                self.assertNotContains(page, f'href="/accounts/{link}/?next=https')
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
            self.client.get(reverse("game:index")),
            f'<strong id="answered">{questions.count() - 1}</strong>',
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


class NavbarAndSettingsTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sam", password=PASSWORD)
        self.settings_url = reverse("accounts:settings")
        self.password_url = reverse("accounts:password")
        self.home = reverse("game:index")
        self.client.force_login(self.user)

    def change_password(self, **changes):
        data = {
            "old_password": PASSWORD,
            "new_password1": "another-fine-horse",
            "new_password2": "another-fine-horse",
        }
        return self.client.post(self.password_url, {**data, **changes})

    def test_menu_for_registered_users(self):
        page = self.client.get(self.home)
        self.assertContains(page, "Account menu for sam")
        self.assertContains(page, '<span class="avatar" aria-hidden="true">S</span>')
        self.assertContains(page, self.settings_url)
        self.assertContains(page, "Log out")
        self.assertNotContains(page, "Register")
        self.assertNotContains(page, "Moderate")

    def test_menu_for_moderators(self):
        call_command("moderator", "sam", stdout=StringIO())
        self.assertContains(self.client.get(self.home), ">Moderate</a>", count=2)
        self.assertContains(self.client.get(self.settings_url), "You're a moderator.")

    def test_guests_get_links_instead_of_the_menu(self):
        page = Client().get(self.home)
        self.assertNotContains(page, "account-menu")
        self.assertContains(page, "Register")

    def test_username_is_escaped_in_the_menu(self):
        User.objects.filter(pk=self.user.pk).update(username="<b>sam")
        self.assertNotContains(self.client.get(self.home), "<b>sam")

    def test_settings_need_login(self):
        for url in (self.settings_url, self.password_url):
            self.assertRedirects(
                Client().get(url), f"{reverse('accounts:login')}?next={url}"
            )

    def test_change_username(self):
        page = self.client.post(self.settings_url, {"username": "Sam2"}, follow=True)
        self.assertContains(page, "Username changed.")
        self.assertContains(page, "Account menu for Sam2")

    def test_username_case_can_be_changed(self):
        self.client.post(self.settings_url, {"username": "SAM"})
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "SAM")

    def test_taken_or_invalid_username_is_rejected(self):
        User.objects.create_user("alex")
        for username in ("ALEX", "", "not allowed!"):
            with self.subTest(username):
                page = self.client.post(self.settings_url, {"username": username})
                self.assertContains(page, "errorlist")
                # The navbar still shows the real name.
                self.assertContains(page, "Account menu for sam")
        self.user.refresh_from_db()
        self.assertEqual(self.user.username, "sam")

    def test_settings_only_change_the_username(self):
        other = User.objects.create_user("alex")
        self.client.post(
            self.settings_url,
            {"username": "sam3", "is_staff": "on", "is_superuser": "on", "id": other.pk},
        )
        self.user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((self.user.username, other.username), ("sam3", "alex"))
        self.assertFalse(self.user.is_staff or self.user.is_superuser)

    def test_change_password_keeps_this_device_logged_in(self):
        other_device = Client()
        other_device.force_login(self.user)
        self.assertRedirects(self.change_password(), self.settings_url)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("another-fine-horse"))
        self.assertContains(self.client.get(self.home), "Account menu for sam")
        self.assertNotContains(other_device.get(self.home), "Account menu")

    def test_bad_password_changes_are_rejected(self):
        for changes in (
            {"old_password": "wrong"},
            {"new_password2": "different"},
            {"new_password1": "12345", "new_password2": "12345"},
        ):
            with self.subTest(changes):
                self.assertContains(self.change_password(**changes), "errorlist")
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(PASSWORD))

    def test_every_password_field_has_an_eye_button(self):
        guest = Client()
        for client, name, count in (
            (guest, "accounts:login", 1),
            (guest, "accounts:register", 2),
            (self.client, "accounts:password", 3),
            (self.client, "accounts:settings", 0),
        ):
            with self.subTest(name):
                page = client.get(reverse(name))
                self.assertContains(page, 'type="password"', count=count)
                self.assertContains(page, 'class="reveal"', count=count)
                # It can't submit the form, and stays hidden without JavaScript.
                self.assertContains(
                    page, '<button class="reveal" type="button"', count=count
                )
                self.assertContains(page, "accounts/password.js", count=min(count, 1))

    def test_registration_page_keeps_log_in_in_the_navbar(self):
        login = reverse("accounts:login")
        page = Client().get(reverse("accounts:register"))
        navbar = page.content.decode().split("</header>")[0]
        self.assertInHTML(f'<a href="{login}">Log in</a>', navbar)
        self.assertNotIn(">Register</a>", navbar)
        # It keeps the page to return to after logging in.
        page = Client().get(
            reverse("accounts:register"), {"next": "/?category=food-drink"}
        )
        navbar = page.content.decode().split("</header>")[0]
        self.assertIn(f'href="{login}?next=%2F%3Fcategory%3Dfood-drink"', navbar)

    def test_login_page_keeps_register_in_the_navbar(self):
        register = reverse("accounts:register")
        page = Client().get(reverse("accounts:login"))
        navbar = page.content.decode().split("</header>")[0]
        self.assertInHTML(f'<a class="primary" href="{register}">Register</a>', navbar)
        self.assertNotIn(">Log in</a>", navbar)
        # It keeps the page to return to after registering.
        page = Client().get(
            reverse("accounts:login"), {"next": "/?category=food-drink"}
        )
        navbar = page.content.decode().split("</header>")[0]
        self.assertIn(f'href="{register}?next=%2F%3Fcategory%3Dfood-drink"', navbar)


class AlertSettingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("sam", password=PASSWORD)
        self.client.force_login(self.user)
        self.url = reverse("accounts:display")

    def assertChecked(self, page, seconds):
        """The choice for `seconds` is the only one selected."""
        html = page.content.decode()
        self.assertRegex(html, rf'name="alert_seconds" value="{seconds}"[^>]*\schecked')
        self.assertEqual(len(re.findall(r'name="alert_seconds"[^>]*\schecked', html)), 1)

    def alert_page(self, client=None):
        """A page showing an alert, the next one after something is saved."""
        client = client or self.client
        client.post(reverse("history:new"))
        return client.get(reverse("game:index"))

    def test_default_is_six_seconds(self):
        self.assertContains(self.alert_page(), 'data-alert-seconds="6"')
        self.assertContains(self.alert_page(Client()), 'data-alert-seconds="6"')
        self.assertChecked(self.client.get(reverse("accounts:settings")), 6)

    def test_every_choice_can_be_saved(self):
        for seconds in (3, 10, 20, 0, 6):
            with self.subTest(seconds):
                page = self.client.post(self.url, {"alert_seconds": seconds}, follow=True)
                self.assertRedirects(page, reverse("accounts:settings"))
                self.assertContains(page, "Settings saved.")
                self.assertContains(page, f'data-alert-seconds="{seconds}"')
                self.assertChecked(page, seconds)
        self.assertEqual(Preferences.objects.get().alert_seconds, 6)

    def test_other_values_are_rejected(self):
        self.client.post(self.url, {"alert_seconds": 10})
        for value in ("5", "-1", "abc", "99999"):
            with self.subTest(value):
                page = self.client.post(self.url, {"alert_seconds": value})
                self.assertContains(page, "errorlist")
        self.assertEqual(Preferences.objects.get().alert_seconds, 10)

    def test_setting_belongs_to_the_account(self):
        self.client.post(self.url, {"alert_seconds": 20})
        phone = Client()
        phone.force_login(self.user)
        self.assertContains(self.alert_page(phone), 'data-alert-seconds="20"')
        other = Client()
        other.force_login(User.objects.create_user("alex"))
        self.assertContains(self.alert_page(other), 'data-alert-seconds="6"')
        self.assertEqual(Preferences.objects.count(), 1)

    def test_only_pages_with_alerts_look_it_up(self):
        self.client.post(self.url, {"alert_seconds": 20})
        page = self.client.get(reverse("game:index"))
        self.assertContains(page, 'data-alert-seconds="20"')  # the "saved" alert
        page = self.client.get(reverse("game:index"))
        self.assertNotContains(page, "data-alert-seconds")

    def test_changes_need_post_and_a_csrf_token(self):
        strict = Client(enforce_csrf_checks=True)
        strict.force_login(self.user)
        self.assertEqual(strict.post(self.url, {"alert_seconds": 3}).status_code, 403)
        self.assertEqual(Client(enforce_csrf_checks=True).post(self.url).status_code, 403)
        self.assertFalse(Preferences.objects.exists())

    # Guests

    def guest_saves(self, client, seconds, **extra):
        return client.post(self.url, {"alert_seconds": seconds, **extra}, follow=True)

    def test_guests_can_choose_and_it_stays_in_their_session(self):
        guest = Client()
        page = self.guest_saves(guest, 20)
        self.assertRedirects(page, self.url)
        self.assertContains(page, "Settings saved.")
        self.assertContains(page, 'data-alert-seconds="20"')
        self.assertChecked(page, 20)
        self.assertContains(self.alert_page(guest), 'data-alert-seconds="20"')
        self.assertFalse(Preferences.objects.exists())
        # Other guests and players keep the default.
        self.assertContains(self.alert_page(Client()), 'data-alert-seconds="6"')
        self.assertContains(self.alert_page(), 'data-alert-seconds="6"')

    def test_guests_can_choose_to_keep_alerts_until_closed(self):
        guest = Client()
        self.guest_saves(guest, 0)
        self.assertContains(self.alert_page(guest), 'data-alert-seconds="0"')

    def test_guest_values_are_checked_too(self):
        guest = Client()
        page = self.guest_saves(guest, "abc")
        self.assertContains(page, "errorlist")
        self.assertNotIn("alert_seconds", guest.session)
        self.assertNotIn("theme", guest.session)

    def test_guests_return_where_they_came_from(self):
        guest = Client()
        back = "/?category=food-drink"
        self.assertRedirects(self.guest_saves(guest, 3, next=back), back)
        self.assertRedirects(
            self.guest_saves(guest, 3, next="https://evil.example/"), self.url
        )

    def test_a_guest_choice_moves_to_a_new_account(self):
        guest = Client()
        self.guest_saves(guest, 20)
        guest.post(
            reverse("accounts:register"),
            {"username": "alex", "password1": PASSWORD, "password2": PASSWORD},
        )
        self.assertEqual(Preferences.objects.get(user__username="alex").alert_seconds, 20)
        guest.post(reverse("accounts:logout"))
        self.assertContains(self.alert_page(guest), 'data-alert-seconds="6"')

    def test_an_account_keeps_its_own_choice_over_a_guest_one(self):
        self.client.post(self.url, {"alert_seconds": 3})
        guest = Client()
        self.guest_saves(guest, 20)
        guest.post(reverse("accounts:login"), {"username": "sam", "password": PASSWORD})
        self.assertEqual(Preferences.objects.get().alert_seconds, 3)
        self.assertContains(self.alert_page(guest), 'data-alert-seconds="3"')

    def test_guests_have_a_settings_icon(self):
        page = Client().get(reverse("game:index"))
        self.assertContains(page, 'aria-label="Settings"', count=1)
        self.assertContains(page, f'href="{self.url}"')
        self.assertNotContains(self.client.get(reverse("game:index")), 'aria-label="Settings"')
        guest_page = Client().get(self.url)
        self.assertContains(guest_page, "<h1>Settings</h1>")
        self.assertContains(guest_page, "Register</a> to keep them")

    def test_deleting_the_account_deletes_the_setting(self):
        self.client.post(self.url, {"alert_seconds": 3})
        self.user.delete()
        self.assertFalse(Preferences.objects.exists())


class ThemeTests(TestCase):
    URL = reverse("accounts:display")

    def setUp(self):
        self.user = User.objects.create_user("sam", password=PASSWORD)

    def theme(self, client):
        page = client.get(reverse("history:list"))
        return re.search(r'<html lang="en" data-theme="(\w+)">', page.content.decode())[1]

    def test_default_follows_the_device(self):
        self.assertEqual(self.theme(Client()), "system")
        self.client.force_login(self.user)
        self.assertEqual(self.theme(self.client), "system")

    def test_players_can_choose(self):
        self.client.force_login(self.user)
        for theme in ("dark", "light", "system"):
            with self.subTest(theme):
                page = self.client.post(self.URL, {"theme": theme}, follow=True)
                self.assertContains(page, "Settings saved.")
                self.assertContains(page, f'data-theme="{theme}"')
                self.assertEqual(Preferences.objects.get().theme, theme)

    def test_guests_can_choose(self):
        guest = Client()
        guest.post(self.URL, {"theme": "dark"})
        self.assertEqual(self.theme(guest), "dark")
        self.assertEqual(self.theme(Client()), "system")
        self.assertFalse(Preferences.objects.exists())

    def test_each_setting_is_kept_when_the_other_changes(self):
        self.client.force_login(self.user)
        self.client.post(self.URL, {"theme": "dark", "alert_seconds": 20})
        self.client.post(self.URL, {"alert_seconds": 3})
        self.client.post(self.URL, {"theme": "light"})
        self.assertEqual(
            Preferences.objects.values("theme", "alert_seconds").get(),
            {"theme": "light", "alert_seconds": 3},
        )

    def test_other_values_are_rejected(self):
        guest = Client()
        for value in ("blue", "DARK", "<b>"):
            with self.subTest(value):
                page = guest.post(self.URL, {"theme": value})
                self.assertContains(page, "errorlist")
        self.assertEqual(self.theme(guest), "system")

    def test_a_guest_theme_moves_to_a_new_account(self):
        guest = Client()
        guest.post(self.URL, {"theme": "dark"})
        guest.post(
            reverse("accounts:register"),
            {"username": "alex", "password1": PASSWORD, "password2": PASSWORD},
        )
        self.assertEqual(Preferences.objects.get(user__username="alex").theme, "dark")
        self.assertEqual(self.theme(guest), "dark")
        guest.post(reverse("accounts:logout"))
        self.assertEqual(self.theme(guest), "system")

    def test_theme_applies_to_every_kind_of_page(self):
        self.client.force_login(self.user)
        self.client.post(self.URL, {"theme": "dark"})
        call_command("moderator", "sam", stdout=StringIO())
        for name in (
            "game:index",
            "history:list",
            "accounts:settings",
            "accounts:password",
            "moderation:list",
            "moderation:categories",
        ):
            page = self.client.get(reverse(name))
            self.assertContains(page, 'data-theme="dark"', msg_prefix=name)

    def test_settings_are_looked_up_once_a_page(self):
        self.client.force_login(self.user)
        self.client.post(self.URL, {"theme": "dark"})
        self.client.post(reverse("history:new"))  # so the page has an alert too
        with CaptureQueriesContext(connection) as queries:
            page = self.client.get(reverse("history:list"))
        self.assertContains(page, 'data-alert-seconds="6"')
        self.assertContains(page, 'data-theme="dark"')
        lookups = [q for q in queries if "accounts_preferences" in q["sql"]]
        self.assertEqual(len(lookups), 1)


class ThemeButtonTests(TestCase):
    URL = reverse("accounts:display")

    def page(self, client, name="game:index"):
        return client.get(reverse(name)).content.decode()

    def button_value(self, client):
        return re.search(r'name="theme" value="(\w+)"', self.page(client))[1]

    def test_every_page_has_the_button(self):
        user = User.objects.create_user("sam")
        call_command("moderator", "sam", stdout=StringIO())
        self.client.force_login(user)
        for name in ("game:index", "history:list", "accounts:settings", "moderation:list"):
            self.assertEqual(self.page(self.client, name).count('class="theme-toggle"'), 1)
        self.assertIn('class="theme-toggle"', self.page(Client(), "accounts:login"))

    def test_it_offers_the_other_theme(self):
        guest = Client()
        self.assertEqual(self.button_value(guest), "dark")  # matching the device
        guest.post(self.URL, {"theme": "dark"})
        self.assertEqual(self.button_value(guest), "light")
        guest.post(self.URL, {"theme": "light"})
        self.assertEqual(self.button_value(guest), "dark")

    def test_saving_from_the_button_is_quiet(self):
        guest = Client()
        response = guest.post(
            self.URL, {"theme": "dark"}, headers={"X-Requested-With": "fetch"}
        )
        self.assertEqual(response.status_code, 204)
        self.assertEqual(guest.session["theme"], "dark")
        self.assertNotIn("Settings saved.", self.page(guest))

    def test_without_javascript_it_returns_to_the_page(self):
        guest = Client()
        back = "/history/?sort=date"
        response = guest.post(self.URL, {"theme": "dark", "next": back})
        self.assertRedirects(response, back)
        self.assertIn(f'name="next" value="{back}"', self.page(guest, "history:list").replace(
            'value="/history/"', f'value="{back}"'
        ))

    def test_the_button_leaves_the_alert_setting_alone(self):
        guest = Client()
        guest.post(self.URL, {"alert_seconds": 20})
        guest.post(self.URL, {"theme": "dark"}, headers={"X-Requested-With": "fetch"})
        self.assertEqual((guest.session["theme"], guest.session["alert_seconds"]), ("dark", 20))

    def test_every_page_shows_the_shortcut(self):
        for name in ("game:index", "history:list", "accounts:login", "accounts:register"):
            page = self.page(Client(), name)
            self.assertIn('<kbd class="shortcut" aria-hidden="true">T</kbd>', page)
            self.assertIn('aria-keyshortcuts="T"', page)
