import random

from django.db import transaction
from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from history.record import in_session, record_answer, session_count

from .models import Category, Question, Vote
from .players import CURRENT_KEY, SEEN_KEY, player


def answered_count(request):
    """How many questions this player has answered."""
    return Vote.objects.filter(**player(request)).count()


def vote_result(request, question, choice):
    return {
        "choice": choice,
        "answered": answered_count(request),
        "session": session_count(request),
        **question.results(),
    }


@never_cache
@require_GET
def index(request):
    categories = Category.objects.annotate(
        question_count=Count("questions", filter=Q(questions__is_active=True))
    ).filter(question_count__gt=0).order_by("order", "name")
    return render(
        request,
        "game/index.html",
        {
            "categories": categories,
            "selected": set(request.GET.getlist("category")),
            "answered": answered_count(request),
            "session_count": session_count(request),
        },
    )


def question_response(request, question, restarted=False, result=None):
    return JsonResponse(
        {
            "id": question.pk,
            "category": {
                "name": question.category.name,
                "slug": question.category.slug,
            },
            "option_a": question.option_a,
            "option_b": question.option_b,
            "restarted": restarted,
            "in_session": in_session(request, question),
            "result": result,
        }
    )


@never_cache
@require_GET
def next_question(request):
    """Return a random question, optionally limited to ?category=<slug> values.

    With no category given, the question comes from the whole question bank.
    A player sees every matching question once before any repeats.

    With ?resume=1, used when the page loads, return the question the player
    was already on, and its result if they had answered it.
    """
    questions = Question.objects.filter(is_active=True).select_related("category")
    slugs = request.GET.getlist("category")
    if slugs:
        questions = questions.filter(category__slug__in=slugs)

    if request.GET.get("resume"):
        current = request.session.get(CURRENT_KEY, {})
        question = questions.filter(pk=current.get("id")).first()
        if question:
            result = None
            if current["answered"]:
                vote = question.votes.filter(**player(request)).first()
                result = vote and vote_result(request, question, vote.choice)
            return question_response(request, question, result=result)

    pool = set(questions.values_list("pk", flat=True))
    if not pool:
        return JsonResponse(
            {"error": "No questions found for those categories."}, status=404
        )

    seen = request.session.get(SEEN_KEY, [])
    unseen = pool - set(seen)
    restarted = not unseen
    if restarted:
        # Start this pool over, without repeating the question just shown.
        unseen = (pool - {seen[-1]}) or pool
        seen = [pk for pk in seen if pk not in pool]

    if request.user.is_authenticated:
        # Accounts carry on where they left off, even in a new session.
        answered = request.user.votes.values_list("question_id", flat=True)
        unseen = unseen.difference(answered) or unseen

    pk = random.choice(list(unseen))
    request.session[SEEN_KEY] = seen + [pk]
    request.session[CURRENT_KEY] = {"id": pk, "answered": False}

    return question_response(request, questions.get(pk=pk), restarted=restarted)


@require_POST
def vote(request, pk):
    choice = request.POST.get("choice")
    if choice not in Vote.Choice.values:
        return JsonResponse({"error": "Choice must be 'a' or 'b'."}, status=400)

    question = get_object_or_404(
        Question.objects.select_related("category"), pk=pk, is_active=True
    )
    # Reading the session first discards an expired session's key, so the check
    # below gives that player a new session instead of a blank key.
    request.session.setdefault(SEEN_KEY, [])
    if not request.session.session_key:
        request.session.save()
    with transaction.atomic():
        Vote.objects.update_or_create(
            question=question, **player(request), defaults={"choice": choice}
        )
        record_answer(request, question, choice)
    if request.session.get(CURRENT_KEY, {}).get("id") == question.pk:
        request.session[CURRENT_KEY] = {"id": question.pk, "answered": True}
    return JsonResponse(vote_result(request, question, choice))
