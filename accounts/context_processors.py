from django.utils.functional import SimpleLazyObject

from .models import alert_seconds


def preferences(request):
    # Only looked up on pages that use it.
    return {"alert_seconds": SimpleLazyObject(lambda: alert_seconds(request.user))}
