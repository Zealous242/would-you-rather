from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError

from moderation.roles import GROUP_NAME


class Command(BaseCommand):
    help = "Make a registered user a moderator, or use --remove to undo it."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--remove", action="store_true")

    def handle(self, *args, username, remove, **options):
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"There is no account called '{username}'.")
        group = Group.objects.filter(name=GROUP_NAME).first()
        if group is None:
            raise CommandError("Run `manage.py migrate` first.")
        if remove:
            user.groups.remove(group)
            self.stdout.write(f"{username} is no longer a moderator.")
        else:
            user.groups.add(group)
            self.stdout.write(f"{username} is now a moderator.")
