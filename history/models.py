from datetime import timedelta

from django.conf import settings
from django.db import models

# A session ends when the player logs out or stops answering for this long.
SESSION_GAP = timedelta(minutes=30)


class PlaySession(models.Model):
    # Like a vote, this belongs to an account or a guest's session, never both.
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="play_sessions",
        null=True,
        blank=True,
    )
    session_key = models.CharField(max_length=40, blank=True, db_index=True)
    started_at = models.DateTimeField()
    last_answered_at = models.DateTimeField()

    class Meta:
        ordering = ["-started_at", "-pk"]

    def __str__(self):
        return f"Session started {self.started_at:%Y-%m-%d %H:%M}"


class Answer(models.Model):
    """An answer as it was given, even if the question later changes or goes."""

    play_session = models.ForeignKey(
        PlaySession, on_delete=models.CASCADE, related_name="answers"
    )
    question = models.ForeignKey(
        "game.Question", on_delete=models.SET_NULL, null=True, related_name="+"
    )
    category_name = models.CharField(max_length=80)
    option_a = models.CharField(max_length=200)
    option_b = models.CharField(max_length=200)
    choice = models.CharField(max_length=1, choices=[("a", "A"), ("b", "B")])
    answered_at = models.DateTimeField()

    class Meta:
        ordering = ["answered_at", "pk"]
        constraints = [
            # Changing an answer in the same session replaces it.
            models.UniqueConstraint(
                fields=["play_session", "question"], name="one_answer_per_session"
            )
        ]

    def __str__(self):
        return f"{self.option_a} / {self.option_b}: {self.choice}"
