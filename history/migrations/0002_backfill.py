from datetime import timedelta

from django.conf import settings
from django.db import migrations

GAP = timedelta(minutes=30)


def sessions_from_votes(apps, schema_editor):
    """Rebuild past sessions from the votes cast before sessions were recorded.

    Only the time of each player's first vote on a question is known.
    """
    Vote = apps.get_model("game", "Vote")
    PlaySession = apps.get_model("history", "PlaySession")
    Answer = apps.get_model("history", "Answer")
    db = schema_editor.connection.alias
    votes = Vote.objects.using(db).select_related("question__category")
    previous, session = None, None
    for vote in votes.order_by("user_id", "session_key", "created_at", "pk"):
        player = (vote.user_id, vote.session_key)
        if (
            session is None
            or player != previous
            or vote.created_at - session.last_answered_at >= GAP
        ):
            session = PlaySession.objects.using(db).create(
                user_id=vote.user_id,
                session_key=vote.session_key,
                started_at=vote.created_at,
                last_answered_at=vote.created_at,
            )
        session.last_answered_at = vote.created_at
        session.save(using=db)
        Answer.objects.using(db).create(
            play_session=session,
            question=vote.question,
            category_name=vote.question.category.name,
            option_a=vote.question.option_a,
            option_b=vote.question.option_b,
            choice=vote.choice,
            answered_at=vote.created_at,
        )
        previous = player


class Migration(migrations.Migration):
    dependencies = [
        ("history", "0001_initial"),
        ("game", "0002_vote_user"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(sessions_from_votes, migrations.RunPython.noop),
    ]
