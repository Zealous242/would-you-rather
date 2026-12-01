from django.db.models import Count, F, IntegerField, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce, Lower

from game.models import Category, Vote

NAME = Lower("name")

# The order on the menu: the value in the address, its label, and the fields.
# Every choice ends with the name or id, so the order is always the same.
SORTS = {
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

STATUSES = {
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
    if params.get("status") in STATUSES:
        categories = categories.filter(STATUSES[params["status"]][1])
    sort = params.get("sort")
    return categories.order_by(*SORTS.get(sort, SORTS[DEFAULT_SORT])[1])
