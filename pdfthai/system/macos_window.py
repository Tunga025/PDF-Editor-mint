"""The parts of the macOS version that need Qt: files sent by Finder and the menus at the top of the screen."""
from PySide6.QtCore import QEvent, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication


class MacApplication(QApplication):
    """macOS hands over double-clicked files as events, sometimes before the window exists."""

    def __init__(self, arguments):
        super().__init__(arguments)
        self._window = None
        self._waiting_file = None

    def event(self, event):
        if event.type() != QEvent.Type.FileOpen or not event.file():
            return super().event(event)
        self._waiting_file = event.file()
        QTimer.singleShot(0, self._open_waiting_file)
        return True

    def connect_window(self, window):
        self._window = window
        self._open_waiting_file()

    def _open_waiting_file(self):
        if not self._window or not self._waiting_file:
            return
        if QApplication.activeModalWidget():
            QTimer.singleShot(500, self._open_waiting_file)  # let the person finish the open question first
            return
        path, self._waiting_file = self._waiting_file, None
        self._window.open(path)


def build_menu_bar(window):
    """A Mac keeps the menus at the top of the screen, whatever the window shows."""
    close = QAction("ปิดหน้าต่าง", window, shortcut="Ctrl+W", triggered=lambda *_: window.close())
    w = window
    menus = {
        "ไฟล์": ([w.a_open, w.a_new], [w.a_save, w.a_save_as], [w.a_print], [w.a_default], [close]),
        "แก้ไข": ([w.a_undo, w.a_redo], [w.a_find, w.a_next, w.a_prev], [w.a_read, w.a_select, w.a_text, w.a_erase]),
        "มุมมอง": ([w.a_in, w.a_out, w.a_fit, w.a_fit_page], [w.a_full]),
        "หน้า": ([w.a_rotate, w.a_blank, w.a_insert, w.a_extract, w.a_drop],),
        "เครื่องมือ": (list(w.tool_actions.values()),),
    }
    for title, groups in menus.items():
        _fill(window.menuBar().addMenu(title), groups)
    for action in window.findChildren(QAction):  # keep Qt from moving items by guessing from their names
        action.setMenuRole(QAction.MenuRole.NoRole)


def _fill(menu, groups):
    for number, actions in enumerate(groups):
        if number:
            menu.addSeparator()
        menu.addActions(actions)
