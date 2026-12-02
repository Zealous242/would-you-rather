from django.apps import AppConfig


class AccountsConfig(AppConfig):
    name = "accounts"

    def ready(self):
        from django.contrib.auth.signals import user_logged_in

        from .models import keep_guest_choice

        user_logged_in.connect(keep_guest_choice)
