from django.conf import settings
from django.db import models

DEFAULT_ALERT_SECONDS = 6
DEFAULT_THEME = "system"


class Preferences(models.Model):
    """Settings a player has chosen. Players who haven't chosen have none."""

    class AlertSeconds(models.IntegerChoices):
        SHORT = 3, "3 seconds"
        NORMAL = DEFAULT_ALERT_SECONDS, "6 seconds"
        LONG = 10, "10 seconds"
        LONGER = 20, "20 seconds"
        UNTIL_CLOSED = 0, "Until I close them"

    class Theme(models.TextChoices):
        SYSTEM = DEFAULT_THEME, "Match my device"
        LIGHT = "light", "Light"
        DARK = "dark", "Dark"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="preferences"
    )
    alert_seconds = models.PositiveSmallIntegerField(
        "Keep alerts on screen for",
        choices=AlertSeconds.choices,
        default=DEFAULT_ALERT_SECONDS,
    )
    theme = models.CharField(
        max_length=10, choices=Theme.choices, default=DEFAULT_THEME
    )

    class Meta:
        verbose_name_plural = "preferences"

    def __str__(self):
        return f"Preferences for {self.user}"


# The settings, with their defaults. Guests' choices are kept in their
# browser session, under these same names.
DEFAULTS = {"alert_seconds": DEFAULT_ALERT_SECONDS, "theme": DEFAULT_THEME}


def chosen(request):
    """The player's settings, looked up once per request."""
    if not hasattr(request, "_chosen_settings"):
        choices = {name: request.session.get(name, value) for name, value in DEFAULTS.items()}
        if request.user.is_authenticated:
            saved = Preferences.objects.filter(user=request.user).values(*DEFAULTS).first()
            choices = saved or DEFAULTS.copy()
        request._chosen_settings = choices
    return request._chosen_settings


def alert_seconds(request):
    """How long the player's alerts stay on screen, or 0 until they're closed."""
    return chosen(request)["alert_seconds"]


def keep_guest_choice(sender, request, user, **kwargs):
    """Settings chosen as a guest become the account's, unless it has its own."""
    if not request:
        return
    choices = {name: request.session[name] for name in DEFAULTS if name in request.session}
    if choices:
        Preferences.objects.get_or_create(user=user, defaults=choices)
    request.__dict__.pop("_chosen_settings", None)
