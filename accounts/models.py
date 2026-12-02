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


# Guests' choice is kept in their browser session instead.
SESSION_KEY = "alert_seconds"


def alert_seconds(request):
    """How long the player's alerts stay on screen, or 0 until they're closed."""
    if request.user.is_authenticated:
        preferences = Preferences.objects.filter(user=request.user).first()
        if preferences:
            return preferences.alert_seconds
    return request.session.get(SESSION_KEY, DEFAULT_ALERT_SECONDS)


def keep_guest_choice(sender, request, user, **kwargs):
    """A choice made as a guest becomes the account's, unless it has one."""
    seconds = request.session.get(SESSION_KEY) if request else None
    if seconds is not None:
        Preferences.objects.get_or_create(user=user, defaults={"alert_seconds": seconds})
