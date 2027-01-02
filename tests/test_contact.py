"""The contact email in the settings can be copied."""
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QPushButton

from pdfthai import CONTACT_EMAIL
from pdfthai.settingspage import SettingsPage
from test_ui import qt  # noqa: F401 (fixture)


def test_email_is_copied(qt):  # noqa: F811
    page = SettingsPage([], "")
    copy = next(each for each in page.findChildren(QPushButton) if each.text() == "คัดลอกอีเมล")
    copy.click()
    assert QGuiApplication.clipboard().text() == CONTACT_EMAIL
    assert copy.text() == "คัดลอกแล้ว"
