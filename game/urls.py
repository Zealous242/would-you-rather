from django.urls import path

from . import views

app_name = "game"

urlpatterns = [
    path("", views.index, name="index"),
    path("api/question/", views.next_question, name="next_question"),
    path("api/question/<int:pk>/vote/", views.vote, name="vote"),
]
