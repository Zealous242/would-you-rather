from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .models import PlaySession


@receiver(user_logged_in)
def claim_guest_sessions(sender, request, user, **kwargs):
    """Move sessions played as a guest in this browser onto the account."""
    key = request.COOKIES.get(settings.SESSION_COOKIE_NAME) if request else None
    if key:
        PlaySession.objects.filter(user__isnull=True, session_key=key).update(
            user=user, session_key=""
        )
