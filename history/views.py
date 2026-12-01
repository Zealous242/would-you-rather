from django.db.models import Count, DurationField, ExpressionWrapper, F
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
        sorts = [(value, label) for value, (label, _) in SORTS.items()]
        return super().get_context_data(sorts=sorts, **kwargs)


@method_decorator(never_cache, name="dispatch")
class SessionDetail(OwnSessions, DetailView):
    template_name = "history/detail.html"
    context_object_name = "session"
