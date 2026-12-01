from django.urls import path

from . import views

app_name = "history"

urlpatterns = [
    path("", views.SessionList.as_view(), name="list"),
    path("<int:pk>/", views.SessionDetail.as_view(), name="detail"),
]
