"""Offers a new version in the window and puts it in place when the person agrees."""
from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout, QWidget

from . import updates
from .language import current_language, tr
from .messages import NAME, ProgressWindow, show_error
from .system import SYSTEM
from .waiting import rest, send, wait_with_progress

MEGABYTE = 1_000_000


MINUTE = 60_000             # milliseconds
LOOK_AGAIN = 180 * MINUTE   # the program may stay open for days
WAIT_FOR_TYPING = 3000


class UpdateBar(QWidget):
    """A band across the window that tells of a new version. It opens above the work and covers nothing."""
    updateWanted, laterWanted = Signal(), Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("update")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._title, self._news = QLabel(), QLabel()
        self._title.setObjectName("title")
        for words in (self._title, self._news):
            words.setTextFormat(Qt.TextFormat.PlainText)
            words.setWordWrap(True)
        self.update_button, self.later = QPushButton(tr("อัปเดต")), QPushButton(tr("ไว้ทีหลัง"))
        self.update_button.setObjectName("main")
        self.update_button.clicked.connect(self.updateWanted)
        self.later.clicked.connect(self.laterWanted)
        for button in (self.update_button, self.later):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        text = QVBoxLayout()
        text.setSpacing(2)
        text.addWidget(self._title)
        text.addWidget(self._news)
        row = QHBoxLayout(self)
        row.setContentsMargins(18, 12, 14, 12)
        row.setSpacing(10)
        row.addLayout(text, 1)
        row.addWidget(self.later)
        row.addWidget(self.update_button)
        self.hide()

    def offer(self, release):
        self.setVisible(release is not None)
        if release:
            self._title.setText(tr("มีเวอร์ชันใหม่ {} กดอัปเดตได้เลย ไม่ต้องดาวน์โหลดเอง", release.version))
            self._news.setText(release.news_in(current_language()))
            self._news.setVisible(bool(self._news.text()))


class Updater(QObject):
    """Lives as long as the window; the band and the reminder are made anew when the language changes."""

    def __init__(self, window):
        super().__init__(window)
        self._window, self._bar, self._reminder = window, None, None
        self._offered = None
        self._is_put_off = False
        self._busy = False
        self._again = QTimer(self, interval=LOOK_AGAIN)
        self._again.timeout.connect(self._look)

    def make_bar(self) -> UpdateBar:
        self._bar = UpdateBar()
        self._bar.updateWanted.connect(self.update)
        self._bar.laterWanted.connect(self._put_off)
        return self._bar

    def make_reminder(self) -> QPushButton:
        """A small button that stays when the person wants to update later."""
        self._reminder = QPushButton()
        self._reminder.setObjectName("reminder")
        self._reminder.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self._reminder.clicked.connect(self.update)
        self._show()
        return self._reminder

    def _show(self):
        """Bring the band and the reminder in line with what is known."""
        self._bar.offer(None if self._is_put_off else self._offered)
        self._reminder.setVisible(self._is_put_off and self._offered is not None)
        if self._offered:
            self._reminder.setText(tr("อัปเดตเป็น {}", self._offered.version))

    def _put_off(self):
        self._is_put_off = True
        self._show()

    def _offer(self, release):
        """Tell of a version. The band moves the page down, so it waits until nobody is typing on it."""
        if self._window.is_typing():
            QTimer.singleShot(WAIT_FOR_TYPING, self, lambda: self._offer(release))
            return
        self._is_put_off = self._is_put_off and release == self._offered
        self._offered = release
        self._show()
        if not self._is_put_off:
            QApplication.alert(self._window)  # shows in the taskbar when another program is in front

    # -- looking for a new version -------------------------------------------

    def look(self):
        """At the start of the program, and now and then from then on. Without a network nothing is said."""
        self._again.start()
        self._look()

    def _look(self):
        self._ask(lambda release, _: release and release.is_newer and self._offer(release))

    def look_now(self):
        """The person asked, so there is always an answer."""
        self._ask(self._answer)

    def _ask(self, answer):
        if self._busy:
            return
        self._busy = True
        errand = updates.Errand(self, updates.latest_release)

        def finish(release, error):
            self._busy = False
            errand.deleteLater()
            answer(release, error)
        errand.done.connect(finish)
        errand.start()

    def _answer(self, release, error):
        if error:
            show_error(self._window, tr("ตรวจหาเวอร์ชันใหม่ไม่ได้ ตรวจดูว่าต่ออินเทอร์เน็ตอยู่ แล้วลองอีกครั้ง"), error)
        elif release.is_newer:
            self._is_put_off = False
            self._offer(release)
        else:
            QMessageBox.information(self._window, NAME, tr("ใช้เวอร์ชันล่าสุดอยู่แล้ว"))

    # -- putting it in place ---------------------------------------------------

    def update(self):
        release, obstacle = self._offered, SYSTEM.update_obstacle()
        if not release or self._busy:
            return
        if obstacle:
            QMessageBox.information(self._window, NAME, tr("{}\nหน้าดาวน์โหลดจะเปิดขึ้น", obstacle))
            QDesktopServices.openUrl(QUrl(SYSTEM.update_page))
            return
        self._busy = True
        try:
            path = self._fetch(release)
            if path and self._window.leave_for_update():
                self._install(path)
        except Exception as error:
            show_error(self._window, tr("อัปเดตไม่สำเร็จ โปรแกรมที่ใช้อยู่ไม่เปลี่ยน"), error)
        finally:
            self._busy = False

    def _install(self, path):
        """The program closes only when the installer is really waiting for that."""
        outcome = send(self, lambda: SYSTEM.install_update(path))
        with ProgressWindow(self._window, tr("กำลังเตรียมติดตั้ง…"), 0, 0) as progress:
            while not outcome:
                progress(0)
                rest()
        started, error = outcome[0]
        if error or not started:
            raise error or updates.UpdateError(tr("เริ่มติดตั้งไม่ได้"))
        self._window.close_for_update()

    def _fetch(self, release):
        """Download in a second thread, so that the window answers even when the network does not."""
        words = tr("กำลังดาวน์โหลดเวอร์ชัน {} ขนาด {} MB\n"
                   "เสร็จแล้วโปรแกรมจะปิด ติดตั้ง แล้วเปิดขึ้นมาใหม่เอง", release.version, round(release.size / MEGABYTE))
        return wait_with_progress(self._window, words, release.size, lambda note: updates.fetch(release, note))
