from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse

from game.models import Category, Question

from .adding import MAX_ROWS

ADD = reverse("moderation:add")
LIST = reverse("moderation:list")


class AddingSeveralTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.moderator = get_user_model().objects.create_user("mod")
        call_command("moderator", "mod", stdout=StringIO())
        cls.category = Category.objects.create(name="Zoo", slug="zoo")
        Question.objects.create(
            category=cls.category, option_a="Be a lion", option_b="Be a bear"
        )

    def setUp(self):
        self.client.force_login(self.moderator)

    def add(self, *pairs, follow=False, **changes):
        data = {
            "category": self.category.pk,
            "option_a": [a for a, _ in pairs],
            "option_b": [b for _, b in pairs],
            "is_active": "on",
            **changes,
        }
        data = {key: value for key, value in data.items() if value is not None}
        return self.client.post(ADD, data, follow=follow)

    def added(self):
        """The questions added, besides the one there from the start."""
        return list(
            Question.objects.exclude(option_a="Be a lion")
            .order_by("pk")
            .values_list("option_a", "option_b")
        )

    def test_several_are_added_together(self):
        pairs = [("a1", "b1"), ("a2", "b2"), ("a3", "b3")]
        page = self.add(*pairs, follow=True)
        self.assertRedirects(page, LIST)
        self.assertContains(page, "3 questions added.")
        self.assertEqual(self.added(), pairs)
        self.assertEqual(self.category.questions.filter(is_active=True).count(), 4)

    def test_one_is_still_fine(self):
        self.assertContains(self.add(("a1", "b1"), follow=True), "Question added.")
        self.assertEqual(self.added(), [("a1", "b1")])

    def test_all_can_be_hidden(self):
        self.add(("a1", "b1"), ("a2", "b2"), is_active=None)
        self.assertEqual(Question.objects.filter(is_active=False).count(), 2)

    def test_blank_rows_are_ignored(self):
        self.add(("", ""), ("a1", "b1"), ("  ", ""), ("a2", "b2"), ("", ""))
        self.assertEqual(self.added(), [("a1", "b1"), ("a2", "b2")])

    def test_nothing_is_added_if_any_row_is_wrong(self):
        for bad in (
            ("half a question", ""),
            ("Same", "same"),
            ("x" * 201, "y"),
            ("Be a LION", "be a bear"),  # already in the category
            ("Be a bear", "Be a lion"),  # and the other way round
            ("A1", "b1"),  # already in this list
            ("b1", "a1"),
        ):
            with self.subTest(bad):
                page = self.add(("a1", "b1"), bad, ("a2", "b2"))
                self.assertContains(page, '<ul class="errorlist"', count=1)
                # What was typed is all still there.
                for text in ("a1", "a2"):
                    self.assertContains(page, f'value="{text}"')
                self.assertEqual(self.added(), [])

    def test_errors_are_on_the_right_rows(self):
        page = self.add(("a1", "b1"), ("Same", "same"), ("a2", ""))
        errors = [list(row.errors) for row in page.context["rows"]]
        self.assertEqual(errors, [[], ["option_b"], ["option_b"]])

    def test_nothing_typed_asks_for_both_options(self):
        for pairs in ([], [("", "")], [("", ""), (" ", "")]):
            with self.subTest(pairs):
                page = self.add(*pairs)
                self.assertContains(page, '<ul class="errorlist"', count=2)
                self.assertEqual(len(page.context["rows"]), 1)

    def test_missing_category_is_reported_once(self):
        for category in ("", "999", "nonsense", None):
            with self.subTest(category):
                page = self.add(("a1", "b1"), ("a2", "b2"), category=category)
                self.assertContains(page, '<ul class="errorlist"', count=1)
        self.assertEqual(self.added(), [])

    def test_there_is_a_limit(self):
        pairs = [(f"a{i}", f"b{i}") for i in range(MAX_ROWS + 1)]
        self.assertContains(self.add(*pairs), f"up to {MAX_ROWS} questions at a time")
        self.assertEqual(self.added(), [])
        self.add(*pairs[:MAX_ROWS])
        self.assertEqual(len(self.added()), MAX_ROWS)

    def test_field_ids_are_unique(self):
        page = self.add(("a1", ""), ("a2", ""), ("a3", ""))
        for row in ("add_option_a", "add_2_option_a", "add_3_option_a"):
            self.assertContains(page, f'id="{row}"', count=1)
        self.assertContains(page, 'name="category"', count=1)
        self.assertContains(page, 'name="is_active"', count=1)

    def test_text_is_escaped(self):
        page = self.add(("<b>bold</b>", ""))
        self.assertNotContains(page, "<b>bold")

    def test_returns_to_the_category_page(self):
        url = reverse("moderation:category", args=[self.category.pk])
        page = self.add(("a1", "b1"), ("a2", "b2"), next=url, follow=True)
        self.assertRedirects(page, url)
        self.assertContains(page, "3 questions")
        self.assertRedirects(
            self.add(("a3", "b3"), next="https://evil.example/"), LIST
        )

    def test_form_is_in_the_modal(self):
        page = self.client.get(LIST)
        self.assertContains(page, "Add another question")
        self.assertContains(page, f'data-max-rows="{MAX_ROWS}"')
        self.assertContains(page, "moderation/rows.js")

    # Without JavaScript

    def test_add_another_gives_one_more_row_without_checking(self):
        page = self.add(("a1", ""), more="1", next=LIST, is_active=None)
        self.assertEqual(len(page.context["rows"]), 2)
        self.assertContains(page, 'value="a1"')
        self.assertContains(page, f'<option value="{self.category.pk}" selected>')
        self.assertContains(page, f'name="next" value="{LIST}"')
        self.assertNotContains(page, "errorlist")
        self.assertNotContains(page, " checked")
        self.assertContains(page, "Add 2 questions")
        self.assertEqual(self.added(), [])

    def test_add_another_stops_at_the_limit(self):
        pairs = [(f"a{i}", f"b{i}") for i in range(MAX_ROWS)]
        page = self.add(*pairs, more="1")
        self.assertEqual(len(page.context["rows"]), MAX_ROWS)

    def test_only_moderators_can_add(self):
        self.client = Client()
        self.assertEqual(self.add(("a1", "b1")).status_code, 302)
        self.client.force_login(get_user_model().objects.create_user("player"))
        self.assertEqual(self.add(("a1", "b1"), ("a2", "b2")).status_code, 403)
        self.assertEqual(self.added(), [])
