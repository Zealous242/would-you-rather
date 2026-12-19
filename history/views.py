from django.contrib import messages
from django.contrib.auth.views import RedirectURLMixin
from django.db.models import Case, Count, DurationField, ExpressionWrapper, F, When
from django.db.models.functions import Lower
from django.http import HttpResponseRedirect
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import DetailView, ListView, TemplateView, View

from game.players import player

from .models import PlaySession
from .record import current_session, reset_session, session_count, start_new_session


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

    def paginate_queryset(self, queryset, page_size):
        # Show the nearest page if the one asked for doesn't exist.
        paginator = self.get_paginator(queryset, page_size)
        page = paginator.get_page(self.request.GET.get("page"))
        return paginator, page, page.object_list, page.has_other_pages()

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


class NewSession(RedirectURLMixin, View):
    next_page = "game:index"

    def post(self, request):
        start_new_session(request)
        messages.success(request, "New session started.")
        return HttpResponseRedirect(self.get_success_url())


@method_decorator(never_cache, name="dispatch")
class ResetSession(RedirectURLMixin, TemplateView):
    """Reset the current session, after confirming."""

    template_name = "history/reset.html"
    next_page = "game:index"

    def nothing_to_reset(self):
        messages.error(self.request, "There's no session to reset.")
        return HttpResponseRedirect(self.get_success_url())

    def get(self, request, *args, **kwargs):
        if not current_session(request).exists():
            return self.nothing_to_reset()
        return super().get(request, *args, **kwargs)

    def post(self, request):
        if not reset_session(request):
            return self.nothing_to_reset()
        messages.success(request, "Session reset.")
        return HttpResponseRedirect(self.get_success_url())

    def get_context_data(self, **kwargs):
        return super().get_context_data(
            count=session_count(self.request), next=self.get_redirect_url(), **kwargs
        )
