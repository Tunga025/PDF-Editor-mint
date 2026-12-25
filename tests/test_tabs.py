"""Several files at once: a tab for each, with its own changes, page and size, and files that come from the desktop."""
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData, QPointF, QTimer, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QTabBar

from pdfthai.textitem import Unit
from pdfthai import app as ui
from pdfthai import onewindow, tools
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.settings import recent_files
from pdfthai.writer import Run
from test_ui import close_unasked, qt, texts  # noqa: F401

NAMES = ("สัญญาเช่า.pdf", "ใบเสนอราคาเครื่องเขียนสำนักงาน ประจำไตรมาสที่ 1 ฉบับแก้ไข.pdf", "งบ & แผน.pdf")


def write(path, words, pages=4):
    document = Document(Catalogue())
    for n in range(1, pages):
        document.insert_blank(n)
    document.set_text(0, None, [[Run(words)]], (60, 100))
    document.save(path)
    return str(path)


@pytest.fixture
def paths(qt, tmp_path):  # noqa: F811
    return [write(tmp_path / name, f"ไฟล์ {n}", 3 + n) for n, name in enumerate(NAMES, 1)]


@pytest.fixture
def win(qt):  # noqa: F811
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    window.show()
    window.format_bar.show_unit(Unit.LINE)
    yield window
    window.view.cancel()
    close_unasked(window)


@pytest.fixture
def three(win, paths):
    win.open_files(paths)
    return win


@pytest.fixture
def asked(monkeypatch):
    """Answers the question about unsaved work with the button named in .answer, and keeps what was asked."""
    class Asked(list):
        answer = "ยกเลิก"
    log = Asked()

    def press(box):
        log.append(box.text())
        next(b for b in box.buttons() if b.text() == log.answer).click()
    monkeypatch.setattr(QMessageBox, "exec", press)
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text, *_: log.append(text))
    return log


def change(window, words="แก้แล้ว"):
    window.document.set_text(0, None, [[Run(words)]], (60, 200))
    window._sync()


def names(window):
    return [file.name for file in window.files]


def cross(window, place):
    return window.tabs.tabButton(place, QTabBar.ButtonPosition.RightSide)


def test_every_file_has_a_tab(three):
    tabs = three.tabs
    assert names(three) == list(NAMES) and tabs.count() == 3 and tabs.currentIndex() == 2 and tabs.isVisible()
    assert three.document.page_count == 6 and three.windowTitle().startswith(NAMES[2])
    assert tabs.tabToolTip(1).startswith(NAMES[1]) and tabs.tabText(2) == "งบ && แผน.pdf"
    assert tabs.tabRect(1).width() < 240   # a long name is shortened
    QTest.mouseClick(tabs, Qt.MouseButton.LeftButton, pos=tabs.tabRect(0).center())
    assert three.document.page_count == 4 and texts(three) == ["ไฟล์ 1"] and three.pages.count() == 4


def test_a_file_opens_only_once(three, paths):
    three.load(paths[0])
    assert len(three.files) == 3 and three.files.front is three.files[0]
    assert recent_files()[0][0] == str(Path(paths[0]).resolve())


def test_a_file_that_changed_outside_is_read_again(three, paths):
    write(paths[0], "ฉบับใหม่กว่า", 2)
    three.load(paths[0])
    assert len(three.files) == 3 and texts(three) == ["ฉบับใหม่กว่า"]
    change(three)
    write(paths[0], "อีกฉบับ", 1)
    three.show_file(three.files[0])
    three.load(paths[0])
    assert "แก้แล้ว" in texts(three)   # unsaved work is never thrown away


def test_changes_and_undo_belong_to_their_file(three):
    first, _, third = three.files
    change(three)
    assert three.tabs.tabText(2).startswith("* ")
    three.show_file(first)
    assert not three.a_undo.isEnabled() and not first.document.dirty
    three.undo()
    three.show_file(third)
    assert "แก้แล้ว" in texts(three)
    three.undo()
    assert texts(three) == ["ไฟล์ 3"] and not three.tabs.tabText(2).startswith("*")


def test_every_file_keeps_its_look(three):
    first, _, third = three.files
    three.a_select.trigger()
    three.view.set_zoom(0.7)
    three.view.go_to(4)
    three.show_file(first)
    assert three.view.mode == "read" and three.view.current() == 0
    three.a_fit_page.trigger()
    three.show_file(third)
    assert (three.view.mode, three.view.zoom, three.view.current()) == ("select", 0.7, 4) and three.a_select.isChecked()
    three.show_file(first)
    assert three.view.fit == "fit_page"


def test_a_fitted_file_fits_a_window_that_changed_meanwhile(three):
    first, _, third = three.files
    three.resize(1300, 800)
    three.a_fit.trigger()
    before = three.view.zoom
    three.show_file(first)
    three.resize(800, 600)
    QTest.qWait(20)
    three.show_file(third)
    assert three.view.zoom < before and three.view.fit == "fit_width"


def test_typing_is_kept_when_another_tab_is_chosen(three):
    first, _, third = three.files
    three.a_text.trigger()
    three.view.start_new(three.view.pages[0], QPointF(60, 300))
    three.view.editor.insert_plain("พิมพ์ค้างไว้")
    three.show_file(first)
    assert not three.view.editor and third.document.dirty
    assert "พิมพ์ค้างไว้" in [item.text for item in third.document.text_items(0)] and texts(three) == ["ไฟล์ 1"]


def test_closing_goes_to_the_neighbour_and_then_the_first_screen(three, asked):
    QTest.mouseClick(cross(three, 2), Qt.MouseButton.LeftButton)
    assert names(three) == list(NAMES[:2]) and three.files.front.name == NAMES[1]
    QTest.mouseClick(cross(three, 0), Qt.MouseButton.LeftButton)       # one that is not in front
    assert names(three) == [NAMES[1]] and three.document.page_count == 5
    QTest.mouseClick(three.tabs, Qt.MouseButton.MiddleButton, pos=three.tabs.tabRect(0).center())
    assert three.document is None and three.stack.currentIndex() == 0 and not three.tool_bar.isVisible()
    assert not asked and not three.view.pages and not three.a_close.isEnabled()
    three.view.repaint()
    three.load(recent_files()[0][0])
    assert three.document.page_count == 5 and three.stack.currentIndex() == 1


@pytest.mark.parametrize("answer, open_after, saved", [("ยกเลิก", 3, False), ("ไม่บันทึก", 2, False), ("บันทึก", 2, True)])
def test_closing_a_changed_file_asks(three, paths, asked, answer, open_after, saved):
    change(three)
    three.show_file(three.files[0])
    asked.answer = answer
    three.close_file(three.files[2])
    assert len(asked) == 1 and NAMES[2] in asked[0] and len(three.files) == open_after
    now = Document(Catalogue(), paths[2])
    assert ("แก้แล้ว" in [item.text for item in now.text_items(0)]) is saved


def test_leaving_asks_about_every_changed_file(three, asked):
    change(three)
    three.show_file(three.files[0])
    change(three)
    three.close()
    assert len(asked) == 1 and NAMES[0] in asked[0] and three.isVisible()     # cancelled at the first one
    asked.answer = "ไม่บันทึก"
    three.close()
    assert len(asked) == 3 and NAMES[2] in asked[2] and not three.isVisible()


def test_a_new_file_never_replaces_an_open_one(three, paths, asked, monkeypatch, tmp_path):
    before = Path(paths[0]).read_bytes()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (paths[0], ""))
    assert not three.save_as()
    three.extract()
    three.tool_actions[tools.ExtractPages]
    assert tools.base.ask_new_file(three, "", "") is None
    dialog = ui.MergeDialog(three, paths[1:], three.would_replace_open)
    dialog._merge()
    assert len(asked) == 4 and all("เปิดอยู่" in words for words in asked) and Path(paths[0]).read_bytes() == before
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (paths[2], ""))
    assert three.save_as()    # the file in front may of course be saved as itself


def test_merging_opens_the_result_beside_the_others(three, monkeypatch, tmp_path):
    target = write(tmp_path / "รวม.pdf", "รวม")
    change(three)

    def accept(dialog):
        dialog.target = target
        return QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui.MergeDialog, "exec", accept)
    three.merge()
    assert names(three)[-1] == "รวม.pdf" and len(three.files) == 4 and three.files[2].document.dirty


def test_tabs_can_be_dragged_into_another_order(three):
    three.tabs.moveTab(2, 0)
    assert names(three) == [NAMES[2], NAMES[0], NAMES[1]] and three.files.front.name == NAMES[2]
    three.a_next_file.trigger()
    assert three.files.front.name == NAMES[0] and three.tabs.currentIndex() == 1
    three.a_previous_file.trigger()
    three.a_previous_file.trigger()
    assert three.files.front.name == NAMES[1]


def test_several_files_are_chosen_or_dropped_at_once(win, paths, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_: (paths[:2], ""))
    win.a_open.trigger()
    assert names(win) == list(NAMES[:2])
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(path) for path in paths[1:]])
    win.dropEvent(QDropEvent(QPointF(9, 9), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton,
                             Qt.KeyboardModifier.NoModifier))
    assert names(win) == list(NAMES)


def test_language_and_full_screen_with_several_files(three):
    change(three)
    three.change_language("en")
    QTest.qWait(30)
    try:
        assert three.tabs.count() == 3 and three.tabs.currentIndex() == 2 and cross(three, 0).toolTip() == "Close this file"
        three.full_screen()
        assert not three.tabs.isVisible()
        three.a_next_file.trigger()
        assert not three.isFullScreen() and three.files.front is three.files[0] and three.tabs.isVisible()
        three.show_file(three.files[2])
        assert three.document.can_undo
    finally:
        three.change_language("th")
        QTest.qWait(30)


@pytest.mark.parametrize("width", (680, 1000, 1400))
def test_many_tabs_fit_every_window(win, tmp_path, width):
    win.resize(width, 600)
    win.open_files([write(tmp_path / f"เอกสารฉบับยาวมากหมายเลข {n}.pdf", "ก", 1) for n in range(14)])
    QTest.qWait(20)
    assert win.width() == width and win.tabs.width() == width
    assert win.tabs.rect().contains(win.tabs.tabRect(13).center())   # the one in front is in sight


# -- files from the desktop ---------------------------------------------------------

def test_files_wait_for_an_open_question(three, tmp_path):
    path = write(tmp_path / "ทีหลัง.pdf", "ทีหลัง")
    question = QDialog(three)
    question.setModal(True)
    question.show()
    three.receive([path])
    QTest.qWait(50)
    assert len(three.files) == 3
    question.close()
    QTest.qWait(600)
    assert names(three)[-1] == "ทีหลัง.pdf"


def ring(name, paths):
    """A second start of the program, in its own process."""
    code = textwrap.dedent(f"""
        from PySide6.QtCore import QCoreApplication
        from pdfthai.onewindow import hand_over
        app = QCoreApplication([])
        print(hand_over({paths!r}, {name!r}))""")
    return subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True, cwd=Path(ui.__file__).parent.parent)


def answer_of(process):
    for _ in range(300):
        if process.poll() is not None:
            break
        QTest.qWait(20)
    return process.stdout.read().strip()


def test_a_second_start_hands_its_files_over(three, tmp_path):
    name = f"mint-test-{os.getpid()}"
    path = write(tmp_path / "จากเดสก์ท็อป.pdf", "ใหม่")
    assert answer_of(ring(name, [path])) == "False"     # no window yet
    reception = onewindow.Reception(three, name)
    reception.arrived.connect(three.receive)
    assert answer_of(ring(name, [path])) == "True"
    QTest.qWait(50)
    assert names(three)[-1] == "จากเดสก์ท็อป.pdf"
    later = onewindow.Reception(three, name)             # a second window leaves the files to the first
    assert not later._server.isListening()
    reception._server.close()


def test_a_window_that_is_stuck_does_not_open_the_file_as_well(three, monkeypatch, qt):  # noqa: F811
    name = f"mint-stuck-{os.getpid()}"
    reception = onewindow.Reception(three, name)
    got = []
    reception.arrived.connect(got.append)
    process = ring(name, ["a.pdf"])
    process.wait(20)                                     # nothing answers meanwhile
    assert process.stdout.read().strip() == "False"
    QTimer.singleShot(0, lambda: None)
    QTest.qWait(100)
    assert not got
    reception._server.close()
