"""What the program remembers between runs: the last folder and the files that were opened."""
import json
import time
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths
from PySide6.QtGui import QColor

from .language import THAI


def last_folder():
    saved = QSettings().value("folder", "")
    if saved and Path(saved).is_dir():
        return saved
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)


def remember_folder(path):
    QSettings().setValue("folder", str(Path(path).parent))


def saved_language():
    return str(QSettings().value("language", THAI))


def remember_language(code):
    QSettings().setValue("language", code)


def saved_text_size(usual) -> str:
    return str(QSettings().value("text size", usual))


def remember_text_size(name):
    QSettings().setValue("text size", name)


def default_font(usual) -> str:
    """The font for new text in documents."""
    return str(QSettings().value("default font", usual))


def remember_default_font(family):
    QSettings().setValue("default font", family)


def saved_highlight(usual) -> QColor:
    color = QColor(str(QSettings().value("highlight", usual)))
    return color if color.isValid() else QColor(usual)


def remember_highlight(color):
    QSettings().setValue("highlight", color.name())


def _paths(key):
    """[[path, number], ...] as it was kept under a key."""
    try:
        return [[str(path), int(number)] for path, number in json.loads(QSettings().value(key, "[]"))]
    except (TypeError, ValueError):
        return []


def _full(path) -> str:
    return str(Path(path).resolve())


def recent_files():
    """[[path, page], ...], the latest first."""
    return _paths("recent")


def remembers_files() -> bool:
    return QSettings().value("remember files", "yes") == "yes"


def choose_to_remember_files(wanted):
    """Whether the files that are opened from now on are listed. Without that, the old list goes too."""
    QSettings().setValue("remember files", "yes" if wanted else "no")
    if not wanted:
        forget_files()


def page_count(path) -> int | None:
    """How many pages a file had when it was last open."""
    return next((number for known, number in _paths("page counts") if known == _full(path)), None)


def remember_page_count(path, number):
    rows = [[_full(path), number]] + [row for row in _paths("page counts") if row[0] != _full(path)]
    QSettings().setValue("page counts", json.dumps(rows[:50]))


def remember_file(path, page):
    if not remembers_files():
        return
    path = _full(path)
    rows = [[path, page]] + [r for r in recent_files() if r[0] != path]
    QSettings().setValue("recent", json.dumps(rows[:50]))
    _note_opening(path)


def forget_file(path):
    QSettings().setValue("recent", json.dumps([row for row in recent_files() if row[0] != _full(path)]))


def forget_files():
    for key in ("recent", "opened", "page counts"):
        QSettings().remove(key)


def _note_opening(path):
    rows = [[path, int(time.time())]] + [row for row in _paths("opened") if row[0] != path]
    QSettings().setValue("opened", json.dumps(rows[:50]))


def when_opened(path) -> int | None:
    """When a recent file was last open, in seconds since 1970. None for files from before version 1.4."""
    return next((moment for known, moment in _paths("opened") if known == _full(path)), None)


def favorite_files() -> list[str]:
    return [path for path, _ in _paths("favorites")]


def is_favorite(path) -> bool:
    return _full(path) in favorite_files()


def set_favorite(path, wanted):
    others = [known for known in favorite_files() if known != _full(path)]
    QSettings().setValue("favorites", json.dumps([[known, 0] for known in ([_full(path)] if wanted else []) + others]))


def reading_languages(usual) -> list[str]:
    """The languages to look for when letters are read from pictures."""
    saved = str(QSettings().value("reading languages", ""))
    return saved.split("+") if saved else list(usual)


def remember_reading_languages(codes):
    QSettings().setValue("reading languages", "+".join(codes))
