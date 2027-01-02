"""The ways to support the maker: hidden until they are ready, and then used as a person uses them."""
import pytest
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QFileDialog, QPushButton

from pdfthai import support
from pdfthai.settingspage import SettingsPage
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


def settings_buttons():
    return [each.text() for each in SettingsPage([], "").findChildren(QPushButton)]


def test_the_program_has_the_code():
    assert support.is_ready() and not QImage(str(support.QR_PICTURE)).isNull()


def test_nothing_is_shown_without_the_code(qt, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(support, "QR_PICTURE", tmp_path / "missing.png")
    assert "ดูวิธีสนับสนุน" not in settings_buttons()


def test_settings_offer_it_when_ready(qt, ready):  # noqa: F811
    assert "ดูวิธีสนับสนุน" in settings_buttons()


def test_code_is_saved(win, ready, tmp_path, monkeypatch):  # noqa: F811
    target = tmp_path / "saved.png"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), ""))
    button(SupportWindow(win), "บันทึกรูป QR").click()
    assert target.read_bytes() == ready.read_bytes()


def test_saving_can_be_given_up(win, ready, monkeypatch):  # noqa: F811
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: ("", ""))
    button(SupportWindow(win), "บันทึกรูป QR").click()
