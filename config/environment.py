from pathlib import Path

LOCAL_COMMANDS = {"runserver", "test"}


def is_local(argv):
    """True only for `manage.py runserver` and `manage.py test`.

    A deployed site is started by a web server such as Gunicorn, so anything
    not recognised here counts as deployed. That way debug can't be left on.
    """
    return (
        len(argv) > 1
        and Path(argv[0]).name == "manage.py"
        and argv[1] in LOCAL_COMMANDS
    )
