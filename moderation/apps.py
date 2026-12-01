from django.apps import AppConfig, apps
from django.db.models.signals import post_migrate


class ModerationConfig(AppConfig):
    name = "moderation"

    def ready(self):
        from .roles import create_moderators_group

        # Runs once the game's permissions exist. Django only sends this signal
        # for apps that have models, so it can't be tied to this one.
        post_migrate.connect(
            create_moderators_group, sender=apps.get_app_config("game")
        )
