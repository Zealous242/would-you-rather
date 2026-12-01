from django.urls import path

from . import views

app_name = "history"

urlpatterns = [
    path("", views.SessionList.as_view(), name="list"),
    path("new/", views.NewSession.as_view(), name="new"),
    path("reset/", views.ResetSession.as_view(), name="reset"),
    path("<int:pk>/", views.SessionDetail.as_view(), name="detail"),
]
