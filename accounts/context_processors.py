from django.utils.functional import SimpleLazyObject

from .models import chosen


def preferences(request):
    # Looked up at most once a page, and only if the page uses it.
    return {
        "alert_seconds": SimpleLazyObject(lambda: chosen(request)["alert_seconds"]),
        "theme": SimpleLazyObject(lambda: chosen(request)["theme"]),
    }
