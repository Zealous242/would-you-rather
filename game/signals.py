from django.conf import settings
from django.contrib.auth.signals import user_logged_in
from django.db import transaction
from django.dispatch import receiver

from .models import Vote


@receiver(user_logged_in)
def claim_guest_votes(sender, request, user, **kwargs):
    """Move the votes cast as a guest, before logging in, onto the account.

    Logging in changes the session key, so the guest's key is read from the
    cookie. Where the account has already answered a question, its answer stays.
    """
    key = request.COOKIES.get(settings.SESSION_COOKIE_NAME) if request else None
    if not key:
        return
    guest_votes = Vote.objects.filter(user__isnull=True, session_key=key)
    with transaction.atomic():
        guest_votes.filter(question__in=user.votes.values("question")).delete()
        guest_votes.update(user=user, session_key="")
