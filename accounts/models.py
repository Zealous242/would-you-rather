from django.conf import settings
from django.db import models

DEFAULT_ALERT_SECONDS = 6


class Preferences(models.Model):
    """Settings a player has chosen. Players who haven't chosen have none."""

    class AlertSeconds(models.IntegerChoices):
        SHORT = 3, "3 seconds"
        NORMAL = DEFAULT_ALERT_SECONDS, "6 seconds"
        LONG = 10, "10 seconds"
        LONGER = 20, "20 seconds"
        UNTIL_CLOSED = 0, "Until I close them"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences"
    )
    alert_seconds = models.PositiveSmallIntegerField(
        "Keep alerts on screen for",
        choices=AlertSeconds.choices,
        default=DEFAULT_ALERT_SECONDS,
    )

    class Meta:
        verbose_name_plural = "preferences"

    def __str__(self):
        return f"Preferences for {self.user}"


def alert_seconds(user):
    """How long the user's alerts stay on screen, or 0 until they're closed."""
    if not user.is_authenticated:
        return DEFAULT_ALERT_SECONDS
    preferences = Preferences.objects.filter(user=user).first()
    return preferences.alert_seconds if preferences else DEFAULT_ALERT_SECONDS
