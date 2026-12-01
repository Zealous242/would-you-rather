from unittest import TestCase

from .environment import is_local


class EnvironmentTests(TestCase):
    def test_development_commands_are_local(self):
        self.assertTrue(is_local(["manage.py", "runserver"]))
        self.assertTrue(is_local(["./manage.py", "runserver", "8000"]))
        self.assertTrue(is_local(["manage.py", "test"]))

    def test_everything_else_counts_as_deployed(self):
        for argv in (
            [],
            [""],
            ["manage.py"],
            ["manage.py", "migrate"],
            ["manage.py", "collectstatic"],
            ["/usr/bin/gunicorn", "config.wsgi"],
            ["/usr/bin/gunicorn", "runserver"],
            ["uvicorn", "config.asgi:application"],
            ["mod_wsgi"],
        ):
            with self.subTest(argv):
                self.assertFalse(is_local(argv))
