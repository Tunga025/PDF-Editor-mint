"""What the program remembers between runs: the last folder and the files that were opened."""
import json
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


def saved_highlight(usual) -> QColor:
    color = QColor(str(QSettings().value("highlight", usual)))
    return color if color.isValid() else QColor(usual)


def remember_highlight(color):
    QSettings().setValue("highlight", color.name())


def recent_files():
    """[[path, page], ...], the latest first."""
    try:
        rows = json.loads(QSettings().value("recent", "[]"))
        return [[str(p), int(n)] for p, n in rows]
    except (TypeError, ValueError):
        return []


def remember_file(path, page):
    path = str(Path(path).resolve())
    rows = [[path, page]] + [r for r in recent_files() if r[0] != path]
    QSettings().setValue("recent", json.dumps(rows[:50]))


def reading_languages(usual) -> list[str]:
    """The languages to look for when letters are read from pictures."""
    saved = str(QSettings().value("reading languages", ""))
    return saved.split("+") if saved else list(usual)


def remember_reading_languages(codes):
    QSettings().setValue("reading languages", "+".join(codes))
