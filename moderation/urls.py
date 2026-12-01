from django.urls import path

from . import views

app_name = "moderation"

urlpatterns = [
    path("", views.QuestionList.as_view(), name="list"),
    path("categories/", views.CategoryList.as_view(), name="categories"),
    path("categories/add/", views.CategoryAdd.as_view(), name="category_add"),
    path(
        "categories/delete/",
        views.CategoryDeleteSeveral.as_view(),
        name="category_delete_several",
    ),
    path(
        "categories/<int:pk>/",
        views.CategoryQuestions.as_view(),
        name="category",
    ),
    path(
        "categories/<int:pk>/edit/",
        views.CategoryEdit.as_view(),
        name="category_edit",
    ),
    path(
        "categories/<int:pk>/delete/",
        views.CategoryDelete.as_view(),
        name="category_delete",
    ),
    path("add/", views.QuestionAdd.as_view(), name="add"),
    path("delete/", views.QuestionDeleteSeveral.as_view(), name="delete_several"),
    path("<int:pk>/edit/", views.QuestionEdit.as_view(), name="edit"),
    path("<int:pk>/delete/", views.QuestionDelete.as_view(), name="delete"),
]
