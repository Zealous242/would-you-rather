from itertools import zip_longest

from django.db import transaction

from .forms import QuestionForm

MAX_ROWS = 20


def make_row(index=0, data=None, initial=None):
    """One question's form. Ids are unique, and differ from the edit form's,
    as the list page can hold both at the same time."""
    return QuestionForm(
        data,
        initial=initial,
        auto_id="add_%s" if index == 0 else f"add_{index + 1}_%s",
        use_required_attribute=False,
    )


def blank_rows(category=None):
    return [make_row(initial={"category": category})]


def read_rows(post):
    """What was typed in each row, as a dict of the question's fields."""
    shared = {"category": post.get("category"), "is_active": "is_active" in post}
    pairs = zip_longest(
        post.getlist("option_a"), post.getlist("option_b"), fillvalue=""
    )
    pairs = list(pairs) or [("", "")]
    return [{**shared, "option_a": a, "option_b": b} for a, b in pairs]


def with_another_row(post):
    """The rows as they were, not checked yet, and one more to fill in."""
    values = read_rows(post)
    if len(values) < MAX_ROWS:
        empty = {"option_a": "", "option_b": ""}
        values.append({**values[0], **empty})
    return [make_row(i, initial=row) for i, row in enumerate(values)]


def checked_rows(post):
    """The filled-in rows, and whether every one of them can be added."""
    values = read_rows(post)
    filled = [v for v in values if v["option_a"].strip() or v["option_b"].strip()]
    if len(filled) > MAX_ROWS:
        return [make_row(i, initial=row) for i, row in enumerate(filled)], False
    # With nothing filled in, check one blank row to show what's needed.
    rows = [make_row(i, data=row) for i, row in enumerate(filled or values[:1])]
    valid = all([row.is_valid() for row in rows])

    seen = set()
    for row in rows:
        pair = frozenset(
            row.cleaned_data.get(name, "").casefold()
            for name in ("option_a", "option_b")
        )
        if row.is_valid() and pair in seen:
            row.add_error("option_b", "You've already entered this question above.")
            valid = False
        seen.add(pair)
    return rows, valid


@transaction.atomic
def save_rows(rows):
    for row in rows:
        row.save()
