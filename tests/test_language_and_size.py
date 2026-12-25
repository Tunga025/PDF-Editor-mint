"""The interface in Thai and in English, and in windows of every size."""
import ast
import os
import re
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPointF, QSize, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QAbstractScrollArea, QCheckBox, QDialog, QLabel, QPushButton, QRadioButton, QToolButton,
                               QWidget)

from pdfthai import app as ui
from pdfthai import language
from pdfthai.document import Document
from pdfthai.english import ENGLISH
from pdfthai.fitting import FRAME, FittingArea, ShortenedLabel
from pdfthai.fonts import Catalogue
from pdfthai.printing import PrintDialog
from pdfthai.settings import saved_language
from pdfthai.signature import SignatureDialog
from pdfthai.stampdialog import StampDialog
from pdfthai.system import SYSTEM
from pdfthai.tools import files, pages
from pdfthai.watermark import NOTE, Mark
from pdfthai.watermarkdialog import WatermarkDialog
from pdfthai.writer import Run
from test_ui import qt  # noqa: F401

SOURCE = Path(ui.__file__).parent
THAI = re.compile("[\u0e01-\u0e5b]")
# Thai that is content or spelling, not wording of the interface.
NOT_WORDING = {"thai.py", "writer.py", "reader.py", "thaiqt.py", "english.py", "fonts.py"}
CONTENT = {"ก", "๛", "ำ", "ลายน้ำ", "สวัสดี กขค 123", "ไทย", "สำเนา", "ร่าง", "ลับ", "ห้ามเผยแพร่"}
SIZES = ((680, 440), (800, 560), (910, 512), (1024, 640), (1240, 820), (1900, 1000))


@pytest.fixture(autouse=True)
def thai_again():
    yield
    language.use_language(language.THAI)


def wording():
    for path in SOURCE.rglob("*.py"):
        if path.name in NOT_WORDING:
            continue
        tree = ast.parse(path.read_text("utf-8"))
        comments = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in comments:
                if THAI.search(node.value) and node.value not in CONTENT:
                    yield path.name, node.value


def test_all_wording_has_english():
    missing = {(name, words) for name, words in wording() if words not in ENGLISH}
    assert not missing
    unused = set(ENGLISH) - {words for _, words in wording()}
    assert not unused


@pytest.mark.parametrize("thai", [t for t in ENGLISH if "{" in t])
def test_values_are_kept_in_english(thai):
    language.use_language("en")
    values = [f"value{n}" for n in range(thai.count("{}"))]
    if re.search(r"\{\d:", ENGLISH[thai]):
        numbered = {int(n) for n in re.findall(r"\{(\d):", ENGLISH[thai])}
        values = [n + 3 if n in numbered else v for n, v in enumerate(values)]
    assert all(str(v) in language.tr(thai, *values) for v in values)


def test_english_counts():
    language.use_language("en")
    assert language.tr("เอกสารนี้มี {} หน้า", 1).endswith("1 page")
    assert language.tr("เอกสารนี้มี {} หน้า", 5).endswith("5 pages")


@pytest.fixture
def window(qt):  # noqa: F811
    win = ui.MainWindow(Catalogue(), load_fonts=False)
    win.show()
    yield win
    win.document = None
    win.close()


def settle():
    QTest.qWait(30)


def paper(count=3):
    document = Document(Catalogue())
    for n in range(1, count):
        document.insert_blank(n)
    document.set_text(0, None, [[Run("ข้อความ text", "Sarabun", 16)]], (72, 100))
    return document


def shown_words(root):
    kinds = (QLabel, QPushButton, QToolButton, QRadioButton, QCheckBox)
    return [w for w in root.findChildren(QWidget) if isinstance(w, kinds) and w.isVisible() and w.text()]


def test_language_changes_at_once_and_the_work_stays(window):
    window._use(paper())
    window.a_select.trigger()
    window.view.go_to(2)
    window.view.set_zoom(0.9)
    document, page = window.document, window.view.current()
    assert document.dirty
    window.change_language("en")
    settle()
    assert window.document is document and document.can_undo
    assert (window.view.current(), window.view.zoom, window.view.mode) == (page, 0.9, "select")
    assert window.a_select.isChecked() and window.a_open.text() == "Open" and window.a_undo.isEnabled()
    assert not [w.text() for w in shown_words(window) if THAI.search(w.text()) and w.text() != "ไทย"]
    assert saved_language() == "en"
    window.undo()
    assert "ข้อความ" not in document.doc[0].get_text()
    window.change_language("th")
    settle()
    assert window.a_open.text() == "เปิด" and window.document is document
    assert saved_language() == "th"


def test_language_is_changed_from_the_first_screen(window):
    button = next(b for b in window.findChildren(QPushButton) if b.text() == "English")
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    settle()
    first = window.stack.widget(0)
    assert not [w.text() for w in shown_words(first) if THAI.search(w.text()) and w.text() != "ไทย"]
    assert len([b for b in window.findChildren(QToolButton) if b.defaultAction() is window.a_read]) == 1


def test_shortcuts_work_after_changing_language(window):
    window._use(paper())
    window.change_language("en")
    settle()
    window.activateWindow()
    QTest.keySequence(window, QKeySequence(SYSTEM.shortcuts["select"]))
    assert window.view.mode == "select"


def test_unsaved_typing_is_kept_when_the_language_changes(window):
    window._use(paper())
    window.a_text.trigger()
    window.view.start_new(window.view.pages[0], QPointF(200, 300))
    window.view.editor.insert_plain("พิมพ์ค้าง")
    window.change_language("en")
    settle()
    assert "พิมพ์ค้าง" in [i.text for i in window.document.text_items(0)]


def assert_all_shown(root, *about):
    """Give a slow computer time to lay everything out."""
    deadline = time.monotonic() + 5
    while cut_off(root) and time.monotonic() < deadline:
        settle()
    assert not cut_off(root), about


def cut_off(root):
    """The words that are not shown whole, or that lie outside of what holds them."""
    bad = []
    for widget in shown_words(root):
        if isinstance(widget, ShortenedLabel):
            continue
        holder = widget.parentWidget()
        if isinstance(widget, QLabel) and widget.wordWrap():
            fits = widget.height() >= widget.heightForWidth(widget.width())
        elif isinstance(widget, QLabel):
            fits = widget.width() >= widget.sizeHint().width() - 1 and widget.height() >= widget.minimumSizeHint().height() - 1
        elif widget.objectName() == "row" or isinstance(widget, QToolButton) and widget.text().startswith("qt_"):
            fits = True
        else:
            fits = widget.width() >= min(widget.sizeHint().width(), widget.minimumSizeHint().width())
        inside = isinstance(holder, QAbstractScrollArea) or holder.rect().adjusted(-1, -1, 1, 1).contains(widget.geometry())
        if not fits or not inside:
            bad.append((widget.text(), widget.geometry().getRect(), widget.sizeHint().toTuple()))
    return bad


@pytest.mark.parametrize("code", language.LANGUAGES)
@pytest.mark.parametrize("size", SIZES)
def test_the_window_shows_everything_whole(window, code, size):
    window.change_language(code)
    settle()
    window.resize(*size)
    settle()
    assert window.size() == QSize(*size)
    assert_all_shown(window)
    area = window.stack.widget(0)._area
    assert area.horizontalScrollBar().maximum() == 0
    window._use(paper())
    window.a_select.trigger()
    settle()
    assert window.size() == QSize(*size)
    assert_all_shown(window)
    assert all(b.isVisibleTo(window) for b in window.tool_panel.buttons) and window.page_label.isVisible()
    right = window.page_label.mapTo(window, window.page_label.rect().topRight()).x()
    assert right <= window.width() - 6


@pytest.mark.parametrize("code", language.LANGUAGES)
def test_every_tool_is_in_sight_on_a_small_laptop(window, code):
    """1366x768, less the bar of Windows and the title of the window."""
    window.change_language(code)
    settle()
    window.resize(1366, 690)
    window._use(paper())
    window.a_select.trigger()
    settle()
    assert window.tool_panel.verticalScrollBar().maximum() == 0
    assert all(b.toolButtonStyle() == Qt.ToolButtonStyle.ToolButtonTextBesideIcon for b in window.tool_panel.buttons)


def test_the_tool_panel_starts_tools_and_leaves_a_full_screen(window, monkeypatch):
    started = []
    monkeypatch.setattr(files.Split, "run", lambda tool, win: started.append(tool.title))
    window._use(paper())
    settle()
    button = next(b for b in window.tool_panel.buttons if b.defaultAction() is window.tool_actions[files.Split])
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert started == [files.Split.title]
    window.full_screen()
    settle()
    assert not window.tool_panel.isVisible()
    window.full_screen()
    settle()
    assert window.tool_panel.isVisible()


def test_the_save_button_only_saves(window):
    menu = window.tool_bar.widgetForAction(window.a_save).menu()
    assert menu.actions() == [window.a_save, window.a_save_as]


@pytest.mark.parametrize("size", SIZES)
def test_done_and_cancel_stay_in_reach_while_typing(window, size):
    window.resize(*size)
    window._use(paper())
    window.a_select.trigger()
    settle()
    window.format_bar.show_state(Run("", "Sarabun", 16), True, False)
    settle()
    assert window.format_bar.done.isVisible() and window.format_bar.drop.isVisible()


def test_pages_stay_fitted_to_the_window(window):
    window.resize(1240, 820)
    window._use(paper())
    window.view.fit_width()
    window.view.go_to(1)
    settle()
    wide, page = window.view.zoom, window.view.current()
    window.resize(800, 700)
    settle()
    assert window.view.zoom < wide and window.view.current() == page
    assert window.view.horizontalScrollBar().maximum() <= 1
    window.view.set_zoom(2.0)
    window.resize(1240, 820)
    settle()
    assert window.view.zoom == 2.0


def dialogs(window, document):
    mark = Mark(NOTE, "x", {0: [(10, 10, 50, 50)]})
    return {
        "split": lambda: files.SplitDialog(window, 12),
        "extract": lambda: files.ExtractDialog(window, 12, 2, [1, 2, 5]),
        "compress": lambda: files.CompressDialog(window, 3_400_000),
        "password": lambda: files.PasswordDialog(window),
        "rotate": lambda: pages.RotateDialog(window, 12, 2, [1, 2, 5]),
        "delete": lambda: pages.DeleteDialog(window, 12, 2, [1, 2, 5]),
        "watermark": lambda: StampDialog(window, document, 0, []),
        "signature": lambda: SignatureDialog(window),
        "print": lambda: PrintDialog(window, 12, 2, [1, 2, 5]),
        "merge": lambda: ui.MergeDialog(window),
        "remove watermark": lambda: WatermarkDialog(window, document, [mark], 0),
    }


@pytest.mark.parametrize("code", language.LANGUAGES)
@pytest.mark.parametrize("name", dialogs(None, None))
def test_tool_windows_show_everything_whole_and_fit_small_screens(window, monkeypatch, code, name):
    language.use_language(code)
    dialog: QDialog = dialogs(window, paper())[name]()
    dialog.show()
    settle()
    assert_all_shown(dialog)
    assert dialog.width() <= 800 and dialog.height() <= 740
    whole = dialog.sizeHint().height() + FRAME.height() <= dialog.screen().availableGeometry().height()
    for area in dialog.findChildren(FittingArea):
        assert area.verticalScrollBar().maximum() == 0 or not whole
    if code == "en":
        assert not [w.text() for w in shown_words(dialog) if THAI.search(w.text())]
    dialog.resize(560, 420)
    settle()
    assert dialog.width() <= 640 and dialog.height() <= 460
    go = next(b for b in dialog.findChildren(QPushButton) if b.isDefault() or b.objectName() == "main")
    assert dialog.rect().contains(go.geometry())
    for area in dialog.findChildren(FittingArea):
        assert area.horizontalScrollBar().maximum() == 0
    dialog.close()


@pytest.mark.parametrize("code", ("th", "en"))
def test_every_button_fits_in_the_smallest_window(window, code):
    window.change_language(code)
    window._use(paper())
    window.resize(680, 440)
    settle()
    for mode in window.mode_actions.values():
        mode.trigger()
        settle()
        bars = [bar for bar in (window.tool_bar, window.highlight_bar) if bar.isVisible()]
        assert all(bar.sizeHint().width() <= bar.width() for bar in bars), [bar.sizeHint().width() for bar in bars]
