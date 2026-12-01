from django.utils import timezone

from game.players import player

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
