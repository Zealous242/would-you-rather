from functools import lru_cache
from hashlib import md5
from pathlib import Path

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage


@lru_cache(maxsize=256)
def version(path, modified):
    """A short fingerprint of a file. `modified` makes a changed file count anew."""
    return md5(Path(path).read_bytes(), usedforsecurity=False).hexdigest()[:10]


class VersionedStaticFilesStorage(StaticFilesStorage):
    """Adds a version to each file's address, such as game.js?v=1a2b3c4d5e.

    Browsers keep their copy of a file for as long as its address is the same,
    so without this they can go on running an old script after an update.
    """

    def url(self, name):
        url = super().url(name)
        path = finders.find(name) if name else None
        if not path or not Path(path).is_file():
            return url
        return f"{url}?v={version(path, Path(path).stat().st_mtime_ns)}"
