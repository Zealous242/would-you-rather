from django.contrib.auth.models import Group, Permission

GROUP_NAME = "Moderators"
PERMISSIONS = [
    "view_question",
    "add_question",
    "change_question",
    "delete_question",
    "view_category",
    "add_category",
    "change_category",
    "delete_category",
]


def create_moderators_group(sender, using, **kwargs):
    """Make sure the Moderators group exists, each time `migrate` runs.

    Moderators manage questions and categories on the site. They are not staff, so they
    can't open /admin/ or change other people's accounts.
    """
    group, _ = Group.objects.using(using).get_or_create(name=GROUP_NAME)
    group.permissions.add(
        *Permission.objects.using(using).filter(
            content_type__app_label="game", codename__in=PERMISSIONS
        )
    )
