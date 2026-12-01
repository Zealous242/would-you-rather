import random

from django.db.models import Count, Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from .models import Category, Question, Vote

SEEN_KEY = "seen_questions"


def answered_count(user):
    """How many questions an account has answered, or None for guests."""
    return user.votes.count() if user.is_authenticated else None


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
            "answered": answered_count(request.user) or 0,
        },
    )


@never_cache
@require_GET
def next_question(request):
    """Return a random question, optionally limited to ?category=<slug> values.

    With no category given, the question comes from the whole question bank.
    A player sees every matching question once before any repeats.
    """
    questions = Question.objects.filter(is_active=True)
    slugs = request.GET.getlist("category")
    if slugs:
        questions = questions.filter(category__slug__in=slugs)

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

    question = Question.objects.select_related("category").get(pk=pk)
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
        }
    )


@require_POST
def vote(request, pk):
    choice = request.POST.get("choice")
    if choice not in Vote.Choice.values:
        return JsonResponse({"error": "Choice must be 'a' or 'b'."}, status=400)

    question = get_object_or_404(Question, pk=pk, is_active=True)
    if request.user.is_authenticated:
        voter = {"user": request.user}
    else:
        if not request.session.session_key:
            # Store something so the session, and its one vote, persists.
            request.session.setdefault(SEEN_KEY, [])
            request.session.save()
        voter = {"user": None, "session_key": request.session.session_key}

    Vote.objects.update_or_create(
        question=question, **voter, defaults={"choice": choice}
    )
    return JsonResponse(
        {
            "choice": choice,
            "answered": answered_count(request.user),
            **question.results(),
        }
    )
