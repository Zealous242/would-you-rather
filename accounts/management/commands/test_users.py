import os

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from moderation.roles import GROUP_NAME

MODERATORS = ["testmod1", "testmod2", "testmod3"]
REGULAR_USERS = ["testuser1", "testuser2", "testuser3", "testuser4"]


class Command(BaseCommand):
    help = (
        "Create the test users, all with the password in TEST_USER_PASSWORD. "
        "Running it again resets their password and role. Use --remove to delete "
        "them and their votes."
    )

    def add_arguments(self, parser):
        parser.add_argument("--remove", action="store_true")

    @transaction.atomic
    def handle(self, *args, remove, **options):
        User = get_user_model()
        usernames = MODERATORS + REGULAR_USERS
        if remove:
            users = User.objects.filter(username__in=usernames)
            count = users.count()
            users.delete()
            self.stdout.write(f"Removed {count} test users.")
            return

        password = os.environ.get("TEST_USER_PASSWORD", "")
        if not password:
            raise CommandError("Set TEST_USER_PASSWORD in .env first.")
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError("TEST_USER_PASSWORD: " + " ".join(error.messages))
        group = Group.objects.filter(name=GROUP_NAME).first()
        if group is None:
            raise CommandError("Run `manage.py migrate` first.")

        for username in usernames:
            user, _ = User.objects.get_or_create(username=username)
            user.is_active, user.is_staff, user.is_superuser = True, False, False
            user.set_password(password)
            user.save()
            user.user_permissions.clear()
            user.groups.set([group] if username in MODERATORS else [])
        self.stdout.write(
            f"Ready: {len(MODERATORS)} moderators and "
            f"{len(REGULAR_USERS)} regular users."
        )
