from django.urls import path

from . import views

app_name = "moderation"

urlpatterns = [
    path("", views.QuestionList.as_view(), name="list"),
    path("add/", views.QuestionAdd.as_view(), name="add"),
    path("<int:pk>/edit/", views.QuestionEdit.as_view(), name="edit"),
    path("<int:pk>/delete/", views.QuestionDelete.as_view(), name="delete"),
]
