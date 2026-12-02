from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.LoginView.as_view(), name="login"),
    path("register/", views.RegisterView.as_view(), name="register"),
    path("settings/", views.SettingsView.as_view(), name="settings"),
    path("settings/display/", views.DisplayView.as_view(), name="display"),
    path("settings/password/", views.ChangePasswordView.as_view(), name="password"),
    path("logout/", LogoutView.as_view(), name="logout"),
]
