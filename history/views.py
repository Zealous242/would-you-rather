from django.db.models import Count
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import DetailView, ListView

from game.players import player

from .models import PlaySession
from .record import current_session


class OwnSessions:
    """Players only ever see their own sessions; others' are not found."""

    def get_queryset(self):
        sessions = PlaySession.objects.filter(**player(self.request))
        return sessions.annotate(answer_count=Count("answers")).order_by(
            "-started_at", "-pk"
        )

    def get_context_data(self, **kwargs):
        current = current_session(self.request).values_list("pk", flat=True).first()
        return super().get_context_data(current_pk=current, **kwargs)


@method_decorator(never_cache, name="dispatch")
class SessionList(OwnSessions, ListView):
    template_name = "history/list.html"
    context_object_name = "sessions"
    paginate_by = 20


@method_decorator(never_cache, name="dispatch")
class SessionDetail(OwnSessions, DetailView):
    template_name = "history/detail.html"
    context_object_name = "session"
