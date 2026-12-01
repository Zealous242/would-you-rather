from django.db import transaction
from django.utils import timezone

from game.models import Vote
from game.players import CURRENT_KEY, SEEN_KEY, player

from .models import SESSION_GAP, Answer, PlaySession

PLAY_SESSION_KEY = "play_session"


def current_session(request, now=None):
    """The player's session in this browser, if it's still going."""
    return PlaySession.objects.filter(
        pk=request.session.get(PLAY_SESSION_KEY),
        last_answered_at__gt=(now or timezone.now()) - SESSION_GAP,
        **player(request),
    )


def record_answer(request, question, choice):
    """Add an answer to the player's session, starting a new one if needed."""
    now = timezone.now()
    if not current_session(request, now).update(last_answered_at=now):
        session = PlaySession.objects.create(
            started_at=now, last_answered_at=now, **player(request)
        )
        request.session[PLAY_SESSION_KEY] = session.pk
    answer = Answer(
        play_session_id=request.session[PLAY_SESSION_KEY],
        question=question,
        category_name=question.category.name,
        option_a=question.option_a,
        option_b=question.option_b,
        choice=choice,
        answered_at=now,
    )
    Answer.objects.bulk_create(
        [answer],
        update_conflicts=True,
        unique_fields=["play_session", "question"],
        update_fields=["category_name", "option_a", "option_b", "choice", "answered_at"],
    )


def session_count(request):
    """How many questions have been answered in the current session."""
    return Answer.objects.filter(play_session__in=current_session(request)).count()


def in_session(request, question):
    """Whether a question already counts towards the current session."""
    return Answer.objects.filter(
        play_session__in=current_session(request), question=question
    ).exists()


def start_new_session(request):
    """End the current session, which stays in the player's history.

    The next answer starts another, with questions picked afresh.
    """
    for key in (PLAY_SESSION_KEY, SEEN_KEY, CURRENT_KEY):
        request.session.pop(key, None)


@transaction.atomic
def reset_session(request):
    """Take back every answer in the current session, if there is one.

    Votes go back to the player's latest answer in another session, or go
    altogether if there isn't one.
    """
    session = current_session(request).first()
    if session is None:
        return False
    questions = list(
        session.answers.exclude(question=None).values_list("question_id", flat=True)
    )
    owner = {f"play_session__{key}": value for key, value in player(request).items()}
    others = (
        Answer.objects.filter(question__in=questions, **owner)
        .exclude(play_session=session)
        .order_by("answered_at", "pk")
    )
    # Later answers replace earlier ones.
    latest = dict(others.values_list("question_id", "choice"))
    votes = Vote.objects.filter(question__in=questions, **player(request))
    votes.exclude(question__in=latest).delete()
    for choice in Vote.Choice.values:
        ids = [pk for pk, latest_choice in latest.items() if latest_choice == choice]
        votes.filter(question__in=ids).update(choice=choice)
    session.delete()
    start_new_session(request)
    return True
