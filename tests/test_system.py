"""The Windows and macOS answers, checked on whatever computer runs the tests."""
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
from PySide6.QtCore import QEvent
from PySide6.QtGui import QFileOpenEvent, QKeySequence

from pdfthai import app as ui
from pdfthai import mainwindow
from pdfthai.fonts import Catalogue
from pdfthai.system.base import System
from pdfthai.system.macos import MacOS
from pdfthai.system.macos_window import MacApplication
from pdfthai.system.windows import Windows
from test_ui import qt  # noqa: F401

DATA = Path(__file__).parent / "data"


@pytest.mark.parametrize("system", [System(), Windows(), MacOS()])
def test_every_system_answers_everything(system):
    assert set(system.shortcuts) == set(System.shortcuts)
    assert len(set(system.shortcuts.values())) == len(system.shortcuts)
    assert not any(QKeySequence(keys).isEmpty() for keys in system.shortcuts.values())
    assert system.font_folders() and system.log_folder().name == "PDFThai"


def test_windows_keeps_its_shortcuts():
    assert Windows.shortcuts["read"] == "F5" and Windows.shortcuts["merge"] == "Ctrl+M"


@pytest.fixture
def mac_window(qt, monkeypatch):  # noqa: F811
    monkeypatch.setattr(mainwindow, "SYSTEM", MacOS())
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    yield window
    window.close()


def test_mac_menus_hold_every_command_once_and_no_shortcut_twice(mac_window):
    menus = [a.menu() for a in mac_window.menuBar().actions()]
    assert [m.title() for m in menus] == ["ไฟล์", "แก้ไข", "มุมมอง", "หน้า", "เครื่องมือ", "ภาษา (Language)"]
    actions = [a for m in menus for a in m.actions() if not a.isSeparator()]
    assert len(actions) == len(set(map(id, actions)))
    assert set(map(id, mac_window.edit_actions)) <= set(map(id, actions))
    keys = [k.toString() for a in actions for k in a.shortcuts()]
    assert len(keys) == len(set(keys))


def test_mac_opens_files_sent_by_finder_before_and_after_the_window(qt, mac_window):  # noqa: F811
    class Receiver:  # there can be only one QApplication, so borrow its methods
        event, connect_window = MacApplication.event, MacApplication.connect_window
        _open_waiting_file = MacApplication._open_waiting_file
        _window = _waiting_file = None

    receiver = Receiver()
    receiver.event(QFileOpenEvent(str(DATA / "chrome.pdf")))
    receiver.connect_window(mac_window)
    assert mac_window.document.path.name == "chrome.pdf"
    event = QFileOpenEvent(str(DATA / "libreoffice.pdf"))
    assert event.type() == QEvent.Type.FileOpen and receiver.event(event)
    qt.processEvents()
    assert mac_window.document.path.name == "libreoffice.pdf"
