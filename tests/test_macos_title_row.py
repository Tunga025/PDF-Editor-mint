"""The first row of the window in the place of the title bar on a Mac. How it looks is checked on a real one."""
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QPushButton, QVBoxLayout, QWidget

from pdfthai.system.macos import MacOS
from pdfthai.system.macos_window import TitleRow
from test_ui import qt  # noqa: F401


@pytest.fixture
def row(qt):  # noqa: F811
    window, page, row = QMainWindow(), QWidget(), QWidget()
    line = QHBoxLayout(row)
    line.setContentsMargins(0, 0, 0, 0)
    row.setContentsMargins(8, 4, 8, 4)
    line.addWidget(QPushButton("Undo"))
    line.addStretch()
    QVBoxLayout(page).addWidget(row)
    window.setCentralWidget(page)
    MacOS().join_title_row(window, row)
    window.resize(600, 300)
    window.show()
    yield row
    window.close()


def test_row_leaves_room_for_the_round_buttons_except_in_full_screen(qt, row):  # noqa: F811
    assert row.contentsMargins().left() == 88
    row.window().showFullScreen()
    qt.processEvents()
    assert row.contentsMargins().left() == 8
    row.window().showNormal()
    qt.processEvents()
    assert row.contentsMargins().left() == 88


def test_double_click_on_the_row_changes_the_size_but_on_a_button_does_not(qt, row):  # noqa: F811
    QTest.mouseDClick(row.findChild(QPushButton), Qt.MouseButton.LeftButton)
    assert not row.window().isMaximized()
    QTest.mouseDClick(row, Qt.MouseButton.LeftButton)
    assert row.window().isMaximized()
    QTest.mouseDClick(row, Qt.MouseButton.LeftButton)
    assert not row.window().isMaximized()


def test_events_during_the_end_of_the_window_do_no_harm(row):
    title_row = row.findChild(TitleRow)
    vars(title_row).clear()  # what Python's clean-up does to it
    assert title_row.eventFilter(row, QEvent(QEvent.Type.MouseButtonDblClick)) is False


def test_every_widget_up_to_the_window_may_reach_under_the_title_bar(row):
    safe = Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea
    assert not any(widget.testAttribute(safe) for widget in (row, row.parentWidget(), row.window()))


def test_row_joined_before_it_is_in_the_window_reaches_the_top_too(qt):  # noqa: F811
    window, page, row = QMainWindow(), QWidget(), QWidget()
    QVBoxLayout(page).addWidget(row)
    MacOS().join_title_row(window, row)
    window.setCentralWidget(page)
    window.show()
    safe = Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea
    assert not any(widget.testAttribute(safe) for widget in (row, page, window))
    window.close()
