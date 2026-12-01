import os
import tempfile
from pathlib import Path
from unittest import TestCase, mock

from .environment import is_local
from .storage import VersionedStaticFilesStorage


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


class VersionedStaticFilesTests(TestCase):
    def setUp(self):
        self.storage = VersionedStaticFilesStorage(base_url="/static/")

    def test_addresses_have_a_version(self):
        self.assertRegex(
            self.storage.url("game/game.js"), r"^/static/game/game\.js\?v=[0-9a-f]{10}$"
        )

    def test_version_changes_with_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "script.js"
            urls = []
            for number, text in enumerate(("old", "new", "old")):
                file.write_text(text)
                os.utime(file, (number, number))
                with mock.patch("config.storage.finders.find", return_value=str(file)):
                    urls.append(self.storage.url("script.js"))
        self.assertNotEqual(urls[0], urls[1])
        self.assertEqual(urls[0], urls[2])

    def test_missing_files_still_have_an_address(self):
        self.assertEqual(self.storage.url("no/such.js"), "/static/no/such.js")
