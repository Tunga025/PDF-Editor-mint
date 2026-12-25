"""Finding, fetching and checking a new version. How it is installed is up to SYSTEM."""
import hashlib
import json
import re
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from . import VERSION
from .system import SYSTEM
from .system.base import UpdateError

LARGEST = 300_000_000   # bytes; no version of the program is near this
LONGEST_NEWS = 200      # letters
FOLDER = "PDFEditorMint-update"


@dataclass(frozen=True)
class Release:
    version: str
    url: str
    sha256: str
    size: int
    news: dict = field(default_factory=dict, compare=False)     # {language: a line or two on what is new}

    def news_in(self, language) -> str:
        return self.news.get(language) or self.news.get("en", "")

    @property
    def is_newer(self):
        return _numbers(self.version) > _numbers(VERSION)


def _numbers(version):
    return tuple(int(part) for part in version.split("."))


def _read_news(told) -> dict:
    """What is new, if the page tells it. It is only shown, so anything odd is left out."""
    texts = told.items() if isinstance(told, dict) else ()
    return {language: " ".join(text.split())[:LONGEST_NEWS] for language, text in texts if isinstance(text, str)}


def read_release(text) -> Release:
    """Read what the download page announces. Only files from our own page are accepted."""
    try:
        told = json.loads(text)
        release = Release(str(told["version"]), str(told["url"]), str(told["sha256"]).lower(), int(told["size"]),
                          _read_news(told.get("news")))
    except (ValueError, KeyError, TypeError) as error:
        raise UpdateError("the announcement cannot be read") from error
    sound = (re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", release.version)
             and re.fullmatch(r"[0-9a-f]{64}", release.sha256)
             and 0 < release.size <= LARGEST
             and release.url.startswith(SYSTEM.update_home + "/") and ".." not in release.url)
    if not sound:
        raise UpdateError("the announcement is not valid")
    return release


def latest_release() -> Release:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "latest.json"
        if not SYSTEM.download(SYSTEM.update_manifest, path, lambda done, _: done < 100_000):
            raise UpdateError("the announcement did not arrive")
        return read_release(path.read_text("utf-8"))


def fetch(release, progress) -> Path | None:
    """Download a release and check it. None when progress(done, total) answered False."""
    folder = Path(tempfile.gettempdir()) / FOLDER
    folder.mkdir(exist_ok=True)
    for old in folder.iterdir():  # what an earlier update left
        old.unlink(missing_ok=True)
    path = folder / release.url.rsplit("/", 1)[-1]
    if not SYSTEM.download(release.url, path, lambda done, _: done <= release.size and progress(done, release.size)):
        path.unlink(missing_ok=True)
        if progress(0, release.size):  # nobody stopped it, so the network did, or there was more than announced
            raise UpdateError("the file did not arrive as announced")
        return None
    _check(path, release)
    return path


def _check(path, release):
    with open(path, "rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if path.stat().st_size == release.size and found == release.sha256:
        return
    path.unlink()
    raise UpdateError("the file is damaged")


class Errand(QObject):
    """Does work in a second thread and tells the window's thread how it went."""
    done = Signal(object, object)   # the result, or None and the error

    def __init__(self, parent, work):
        super().__init__(parent)
        self._work = work

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            result, error = self._work(), None
        except Exception as problem:  # whatever goes wrong in the network, the program goes on
            result, error = None, problem
        try:
            self.done.emit(result, error)
        except RuntimeError:  # the window was closed in the meantime
            pass
