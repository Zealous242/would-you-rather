from django.db.models import Case, Count, DurationField, ExpressionWrapper, F, When
from django.db.models.functions import Lower
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import DetailView, ListView

from game.players import player

from .models import PlaySession
from .record import current_session


NEWEST = ["-started_at", "-pk"]
LENGTH = ExpressionWrapper(
    F("last_answered_at") - F("started_at"), output_field=DurationField()
)

# The value in the address, its label on the menu, and the fields.
SORTS = {
    "-date": ("Newest first", NEWEST),
    "date": ("Oldest first", ["started_at", "pk"]),
    "-questions": ("Most questions", ["-answer_count", *NEWEST]),
    "questions": ("Fewest questions", ["answer_count", *NEWEST]),
    "-length": ("Longest first", ["-length", *NEWEST]),
    "length": ("Shortest first", ["length", *NEWEST]),
}


ANSWERED = ["answered_at", "pk"]
PICK = Lower(Case(When(choice="a", then="option_a"), default="option_b"))

ANSWER_SORTS = {
    "date": ("First answered", ANSWERED),
    "-date": ("Last answered", ["-answered_at", "-pk"]),
    "category": ("Category, A to Z", [Lower("category_name"), *ANSWERED]),
    "-category": ("Category, Z to A", [Lower("category_name").desc(), *ANSWERED]),
    "name": ("First option, A to Z", [Lower("option_a"), *ANSWERED]),
    "-name": ("First option, Z to A", [Lower("option_a").desc(), *ANSWERED]),
    "pick": ("Your pick, A to Z", [PICK, *ANSWERED]),
    "-pick": ("Your pick, Z to A", [PICK.desc(), *ANSWERED]),
}


def menu(sorts):
    """The values and labels of some sorting choices."""
    return [(value, label) for value, (label, _) in sorts.items()]


class OwnSessions:
    """Players only ever see their own sessions; others' are not found."""

    def get_queryset(self):
        sessions = PlaySession.objects.filter(**player(self.request))
        return sessions.annotate(answer_count=Count("answers"), length=LENGTH)

    def get_context_data(self, **kwargs):
        current = current_session(self.request).values_list("pk", flat=True).first()
        return super().get_context_data(current_pk=current, **kwargs)


@method_decorator(never_cache, name="dispatch")
class SessionList(OwnSessions, ListView):
    template_name = "history/list.html"
    context_object_name = "sessions"
    paginate_by = 20

    def get_queryset(self):
        _, fields = SORTS.get(self.request.GET.get("sort"), SORTS["-date"])
        return super().get_queryset().order_by(*fields)

    def get_context_data(self, **kwargs):
        return super().get_context_data(sorts=menu(SORTS), **kwargs)


@method_decorator(never_cache, name="dispatch")
class SessionDetail(OwnSessions, DetailView):
    template_name = "history/detail.html"
    context_object_name = "session"

    def get_context_data(self, **kwargs):
        sort = self.request.GET.get("sort")
        _, fields = ANSWER_SORTS.get(sort, ANSWER_SORTS["date"])
        return super().get_context_data(
            answers=self.object.answers.order_by(*fields),
            sorts=menu(ANSWER_SORTS),
            **kwargs,
        )
