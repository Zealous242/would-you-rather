from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Abs, Coalesce, Lower, NullIf

from game.models import Category, Question, Vote

NAME = Lower("name")

# The order on the menu: the value in the address, its label, and the fields.
# Every choice ends with the name or id, so the order is always the same.
CATEGORY_SORTS = {
    "game": ("Game order", ["order", NAME]),
    "name": ("Name, A to Z", [NAME, "pk"]),
    "-name": ("Name, Z to A", [NAME.desc(), "pk"]),
    # Dates are unknown for the oldest categories, but ids go up over time.
    "-created": ("Newest first", [F("created_at").desc(nulls_last=True), "-pk"]),
    "created": ("Oldest first", [F("created_at").asc(nulls_first=True), "pk"]),
    "-questions": ("Most questions", ["-question_count", NAME]),
    "questions": ("Fewest questions", ["question_count", NAME]),
    "-hidden": ("Most hidden questions", ["-hidden_count", NAME]),
    "-votes": ("Most votes", ["-vote_count", NAME]),
    "votes": ("Fewest votes", ["vote_count", NAME]),
}
DEFAULT_SORT = "game"

CATEGORY_STATUSES = {
    "shown": ("In the game", Q(shown_count__gt=0)),
    "empty": ("Not in the game", Q(shown_count=0)),
    "hidden": ("Has hidden questions", Q(hidden_count__gt=0)),
}


def find_categories(params):
    """Categories matching the search and status in `params`, in its order."""
    votes = (
        Vote.objects.filter(question__category=OuterRef("pk"))
        .order_by()
        .values("question__category")
        .annotate(total=Count("pk"))
        .values("total")
    )
    categories = Category.objects.annotate(
        question_count=Count("questions"),
        shown_count=Count("questions", filter=Q(questions__is_active=True)),
        hidden_count=Count("questions", filter=Q(questions__is_active=False)),
        vote_count=Coalesce(Subquery(votes, output_field=IntegerField()), 0),
    )
    if text := params.get("q", "").strip():
        categories = categories.filter(
            Q(name__icontains=text) | Q(description__icontains=text)
        )
    if params.get("status") in CATEGORY_STATUSES:
        categories = categories.filter(CATEGORY_STATUSES[params["status"]][1])
    sort = params.get("sort")
    return categories.order_by(*CATEGORY_SORTS.get(sort, CATEGORY_SORTS[DEFAULT_SORT])[1])


OPTIONS = [Lower("option_a"), Lower("option_b"), "pk"]
GAME_ORDER = ["category__order", "category__name", "pk"]

QUESTION_SORTS = {
    "game": ("Game order", GAME_ORDER),
    "name": ("First option, A to Z", OPTIONS),
    "-name": (
        "First option, Z to A",
        [Lower("option_a").desc(), Lower("option_b").desc(), "pk"],
    ),
    "category": ("Category, A to Z", [Lower("category__name"), "pk"]),
    "-created": ("Newest first", [F("created_at").desc(nulls_last=True), "-pk"]),
    "created": ("Oldest first", [F("created_at").asc(nulls_first=True), "pk"]),
    "-votes": ("Most votes", ["-vote_count", *GAME_ORDER]),
    "votes": ("Fewest votes", ["vote_count", *GAME_ORDER]),
    # Questions nobody has answered have no lead, and come last in both.
    "lead": (
        "Most evenly split",
        [F("lead").asc(nulls_last=True), "-vote_count", *GAME_ORDER],
    ),
    "-lead": (
        "Most one-sided",
        [F("lead").desc(nulls_last=True), "-vote_count", *GAME_ORDER],
    ),
}

QUESTION_STATUSES = {
    "shown": ("Shown only", Q(is_active=True)),
    "hidden": ("Hidden only", Q(is_active=False)),
}


def find_questions(params):
    """Questions matching the search and filters in `params`, in its order."""
    questions = (
        Question.objects.select_related("category")
        .annotate(
            vote_count=Count("votes"),
            votes_a=Count("votes", filter=Q(votes__choice=Vote.Choice.A)),
        )
        .annotate(
            # How far ahead the winning option is, from 0 to 100% of the votes.
            lead=Abs(F("votes_a") * 2 - F("vote_count")) * 100.0
            / NullIf("vote_count", 0)
        )
    )
    if text := params.get("q", "").strip():
        questions = questions.filter(
            Q(option_a__icontains=text) | Q(option_b__icontains=text)
        )
    if slug := params.get("category"):
        questions = questions.filter(category__slug=slug)
    if params.get("status") in QUESTION_STATUSES:
        questions = questions.filter(QUESTION_STATUSES[params["status"]][1])
    sort = params.get("sort")
    return questions.order_by(*QUESTION_SORTS.get(sort, QUESTION_SORTS[DEFAULT_SORT])[1])
