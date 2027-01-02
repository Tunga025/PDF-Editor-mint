"""The ways to support the maker: hidden until they are ready, and then used as a person uses them."""
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog, QPushButton

from pdfthai import support
from pdfthai.home import HomePage, Sidebar
from pdfthai.supportwindow import SupportWindow
from test_ui import qt, win  # noqa: F401 (fixtures)


@pytest.fixture
def ready(tmp_path, monkeypatch):
    code = tmp_path / "promptpay.png"
    picture = QImage(60, 60, QImage.Format.Format_RGB32)
    picture.fill(0)
    picture.save(str(code))
    monkeypatch.setattr(support, "QR_PICTURE", code)
    monkeypatch.setattr(support, "ACCOUNT_NAME", "Sample")
    return code


def button(window, words):
    return next(each for each in window.findChildren(QPushButton) if each.text() == words)


def sidebar_entries():
    return [each.accessibleName() for each in Sidebar().findChildren(QPushButton)]


def test_the_program_has_the_code():
    assert support.is_ready() and not QImage(str(support.QR_PICTURE)).isNull()


def test_nothing_is_shown_without_the_code(qt, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(support, "QR_PICTURE", tmp_path / "missing.png")
    assert "สนับสนุนผู้พัฒนา" not in sidebar_entries()


def test_it_is_right_below_the_favorites(qt, ready):  # noqa: F811
    entries = sidebar_entries()
    assert entries.index("สนับสนุนผู้พัฒนา") == entries.index("ไฟล์โปรด") + 1


def test_opening_it_leaves_the_screen_as_it_is(win, ready, monkeypatch):  # noqa: F811
    opened = []
    monkeypatch.setattr(HomePage, "show_support", lambda self: opened.append(self.place))
    home = HomePage(list, None)
    home.show_place("recent")
    next(each for each in home.sidebar.findChildren(QPushButton) if each.accessibleName() == "สนับสนุนผู้พัฒนา").click()
    assert opened == ["recent"] and home.sidebar.places["recent"].isChecked()


def test_code_is_saved(win, ready, tmp_path, monkeypatch):  # noqa: F811
    target = tmp_path / "saved.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))
    button(SupportWindow(win), "บันทึกรูป QR").click()
    assert target.read_bytes() == ready.read_bytes()


def test_saving_can_be_given_up(win, ready, monkeypatch):  # noqa: F811
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: ("", ""))
    button(SupportWindow(win), "บันทึกรูป QR").click()
