"""The parts of the macOS version that need Qt: files sent by Finder and the menus at the top of the screen."""
import ctypes
import ctypes.util

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication

from ..language import tr
from ..theme import px

_TITLE_HIDDEN = 1   # NSWindowTitleHidden


class MacApplication(QApplication):
    """macOS hands over double-clicked files as events, sometimes before the window exists."""

    def __init__(self, arguments):
        super().__init__(arguments)
        self._window = None
        self._early_files = []

    def event(self, event):
        if event.type() != QEvent.Type.FileOpen or not event.file():
            return super().event(event)
        if self._window:
            QTimer.singleShot(0, lambda path=event.file(): self._window.receive([path]))
        else:
            self._early_files.append(event.file())
        return True

    def connect_window(self, window):
        self._window = window
        window.receive(self._early_files)


class TitleRow(QObject):
    """Lets the first row of the window take the place of the title bar, beside the round buttons of macOS.

    The row keeps its own height and widgets. Its empty places move the window, like a title bar does.
    """
    BUTTONS = 80  # what the three round buttons take at the left
    HEIGHT = 36   # macOS puts the round buttons 14 to 16 points below the edge; a low row has its own beside them

    def __init__(self, window, row):
        super().__init__(row)
        self._window, self._row = window, row
        self._margins = row.contentsMargins()
        window.setWindowFlag(Qt.WindowType.ExpandedClientAreaHint)
        window.setWindowFlag(Qt.WindowType.NoTitleBarBackgroundHint)
        row.setFixedHeight(px(self.HEIGHT))
        self._make_room()
        self._answers = {
            QEvent.Type.Show: self._take_the_place,
            QEvent.Type.MouseButtonPress: self._move_window,
            QEvent.Type.MouseButtonDblClick: self._change_size,
            QEvent.Type.WindowStateChange: self._make_room,
        }
        row.installEventFilter(self)
        window.installEventFilter(self)

    def eventFilter(self, watched, event):
        # While a window goes away, Python can empty this object before Qt stops asking it.
        answer = vars(self).get("_answers", {}).get(event.type())
        if answer and watched is (self._window if event.type() == QEvent.Type.WindowStateChange else self._row):
            answer()
        return False

    def _take_the_place(self):
        """Only now is the row inside the window. Qt keeps contents below the title bar unless every widget
        from the row up to the window is told not to."""
        widget = self._row
        while widget:
            widget.setAttribute(Qt.WidgetAttribute.WA_ContentsMarginsRespectsSafeArea, False)
            widget = None if widget is self._window else widget.parentWidget()
        hide_title(self._window)

    def _make_room(self):
        left, top, right, bottom = (getattr(self._margins, side)() for side in ("left", "top", "right", "bottom"))
        buttons = 0 if self._window.isFullScreen() else self.BUTTONS  # a full screen has no round buttons
        self._row.setContentsMargins(left + buttons, top, right, bottom)

    def _move_window(self):
        if handle := self._window.windowHandle():
            handle.startSystemMove()

    def _change_size(self):
        if self._window.isMaximized():
            self._window.showNormal()
        else:
            self._window.showMaximized()


def hide_title(window):
    """The row shows the file's name, so macOS need not write it there too. Dock and Mission Control still know it."""
    if QApplication.platformName() != "cocoa":
        return
    objc = ctypes.CDLL(ctypes.util.find_library("objc"))
    objc.sel_registerName.restype, objc.sel_registerName.argtypes = ctypes.c_void_p, [ctypes.c_char_p]
    address = ctypes.cast(objc.objc_msgSend, ctypes.c_void_p).value
    ask = ctypes.CFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)(address)
    tell = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_long)(address)
    native = ask(int(window.winId()), objc.sel_registerName(b"window"))
    if native:
        tell(native, objc.sel_registerName(b"setTitleVisibility:"), _TITLE_HIDDEN)


def build_menu_bar(window):
    """A Mac keeps the menus at the top of the screen, whatever the window shows."""
    close = QAction(tr("ปิดหน้าต่าง"), window, shortcut="Ctrl+Shift+W", triggered=lambda *_: window.close())
    w = window
    window.menuBar().clear()
    menus = {
        tr("ไฟล์"): ([w.a_open], [w.a_save, w.a_save_as], [w.a_print], [w.a_default], [w.a_close, close]),
        tr("แก้ไข"): ([w.a_undo, w.a_redo], [w.a_find, w.a_next, w.a_prev], [w.a_read, w.a_select, w.a_text, w.a_highlight]),
        tr("มุมมอง"): ([w.a_home, w.a_settings], [w.a_in, w.a_out, w.a_fit, w.a_fit_page], [w.a_next_file, w.a_previous_file], [w.a_full]),
        tr("แทรก"): ([w.a_image, w.a_link, w.a_shape], [w.a_note, w.a_change_note, w.a_remove_note]),
        tr("กรอกและเซ็น"): ([w.a_fill, w.a_type, w.a_check, w.a_cross, w.a_date],
                            [w.a_place, w.a_signature_picture, w.a_draw_signature, w.a_type_signature]),
        tr("หน้า"): ([w.a_arrange, w.a_every_page], [w.a_rotate, w.a_blank, w.a_insert, w.a_extract, w.a_drop]),
        tr("เครื่องมือ"): (list(w.tool_actions.values()),),
    }
    for title, groups in menus.items():
        _fill(window.menuBar().addMenu(title), groups)
    languages = window.menuBar().addMenu(tr("ภาษา (Language)"))
    languages.addActions(w.language_actions)
    languages.addSeparator()
    languages.addAction(w.a_reading)
    for action in window.findChildren(QAction):  # keep Qt from moving items by guessing from their names
        action.setMenuRole(QAction.MenuRole.NoRole)


def _fill(menu, groups):
    for number, actions in enumerate(groups):
        if number:
            menu.addSeparator()
        menu.addActions(actions)
