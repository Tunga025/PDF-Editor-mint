"""Shared tools for the 100-case acceptance suite. Each test carries @case(number, group, title, expected)."""
import json
import os
import sys
from pathlib import Path

import pymupdf
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication, QInputDialog, QMessageBox

from pdfthai.textitem import Unit
from pdfthai import app as ui
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run

RESULTS = os.environ.get("SDET_RESULTS")
_rows = {}


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    report = (yield).get_result()
    info = getattr(item.function, "case", None)
    if info and (report.when == "call" or report.failed):
        text = ""
        if report.failed:
            text = str(call.excinfo.value).split("\nassert ")[0].strip() or repr(call.excinfo.value)
        _rows[info["id"]] = {**info, "result": "FAIL" if report.failed else "PASS",
                             "seconds": round(report.duration, 2), "detail": text[:600]}


def pytest_sessionfinish(session):
    if RESULTS and _rows:
        with open(f"{RESULTS}.{os.getpid()}.json", "w", encoding="utf-8") as f:
            json.dump(list(_rows.values()), f, ensure_ascii=False, indent=1)


@pytest.fixture(scope="session")
def qt(tmp_path_factory):
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("s")))
    QApplication.setOrganizationName(f"PDFThaiSdet{os.getpid()}")  # macOS keeps one file for all
    a = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QFontDatabase
    from pdfthai import theme
    a.setStyle("Fusion")
    for f in ui.BUNDLED.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    theme.apply(a)
    return a


@pytest.fixture(scope="session")
def cat():
    c = Catalogue()
    c.load_system()
    return c


class Dialogs(list):
    """Messages the program showed; `answer` is the button pressed in questions."""
    answer = None

    def __call__(self, box):
        self.append(box.text() + "\n" + box.informativeText())
        for b in box.buttons():
            if self.answer and b.text() == self.answer:
                b.click()
        return 0


@pytest.fixture
def said(monkeypatch):
    log = Dialogs()
    monkeypatch.setattr(QMessageBox, "exec", lambda box: log(box))
    for kind in ("warning", "information", "critical", "question"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, *a: log.append(text))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: ("", False))
    return log


@pytest.fixture
def win(qt, cat, said, monkeypatch):
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda k, e, t: errors.append(repr(e)))
    w = ui.MainWindow(cat, load_fonts=False)
    w.resize(1240, 820)
    w.format_bar.show_unit(Unit.LINE)
    w.show()
    qt.processEvents()
    yield w
    w.view.cancel()
    for file in w.files:
        file.document._saved = file.document._stamp
    w.close()
    assert not errors, f"โปรแกรมเกิดข้อผิดพลาดภายใน: {errors}"


@pytest.fixture
def make(cat, tmp_path):
    """make('a.pdf', ['line', ...], ['page 2 line'], ...) writes a file with the program itself."""
    def build(name, *pages, step=40, size=16):
        d = Document(cat)
        for n, lines in enumerate(pages):
            if n:
                d.insert_blank(n)
            for i, t in enumerate(lines):
                d.set_text(n, None, [[Run(t, size=size)]], (60, 100 + i * step))
        d.save(tmp_path / name)
        return str(tmp_path / name)
    return build


@pytest.fixture
def raw(tmp_path):
    """raw('a.pdf', draw) writes a file with PyMuPDF, as a foreign program would."""
    def build(name, *draws, **save):
        doc = pymupdf.open()
        for draw in draws:
            draw(doc.new_page(width=595, height=842))
        doc.save(tmp_path / name, **save)
        doc.close()
        return str(tmp_path / name)
    return build
