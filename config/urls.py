from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("moderate/", include("moderation.urls")),
    path("accounts/", include("accounts.urls")),
    path("", include("game.urls")),
]
