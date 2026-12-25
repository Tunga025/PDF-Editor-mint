"""Offers a new version in the window and puts it in place when the person agrees."""
from PySide6.QtCore import QEventLoop, QObject, QTimer, QUrl, Qt, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QHBoxLayout, QLabel, QMessageBox, QPushButton, QWidget

from . import updates
from .language import tr
from .messages import NAME, ProgressWindow, show_error
from .system import SYSTEM

MEGABYTE = 1_000_000


class UpdateBar(QWidget):
    """Tells that there is a new version, without getting in the way."""
    updateWanted, laterWanted = Signal(), Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("findbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._words = QLabel()
        self._words.setWordWrap(True)
        self.update_button, self.later = QPushButton(tr("อัปเดต")), QPushButton(tr("ไว้ทีหลัง"))
        self.update_button.setObjectName("main")
        self.update_button.clicked.connect(self.updateWanted)
        self.later.clicked.connect(self.laterWanted)
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 6, 10, 6)
        row.addWidget(self._words, 1)
        row.addWidget(self.later)
        row.addWidget(self.update_button)
        self.hide()

    def offer(self, release):
        self.setVisible(release is not None)
        if release:
            self._words.setText(tr("มีเวอร์ชันใหม่ {} กดอัปเดตได้เลย ไม่ต้องดาวน์โหลดเอง", release.version))


class Updater(QObject):
    """Lives as long as the window; the bar is made anew when the language changes."""

    def __init__(self, window):
        super().__init__(window)
        self._window, self._bar = window, None
        self._offered = None
        self._busy = False

    def make_bar(self) -> UpdateBar:
        self._bar = UpdateBar()
        self._bar.updateWanted.connect(self.update)
        self._bar.laterWanted.connect(lambda: self._offer(None))
        self._bar.offer(self._offered)
        return self._bar

    def _offer(self, release):
        self._offered = release
        self._bar.offer(release)

    # -- looking for a new version -------------------------------------------

    def look(self):
        """At the start of the program. Without a network nothing is said."""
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
        outcome = self._send(lambda: SYSTEM.install_update(path))
        with ProgressWindow(self._window, tr("กำลังเตรียมติดตั้ง…"), 0, 0) as progress:
            while not outcome:
                progress(0)
                self._rest()
        started, error = outcome[0]
        if error or not started:
            raise error or updates.UpdateError(tr("เริ่มติดตั้งไม่ได้"))
        self._window.close_for_update()

    def _fetch(self, release):
        """Download in a second thread, so that the window answers even when the network does not."""
        state = {"done": 0, "go on": True}

        def note(done, _total):
            state["done"] = done
            return state["go on"]
        outcome = self._send(lambda: updates.fetch(release, note))
        words = tr("กำลังดาวน์โหลดเวอร์ชัน {} ขนาด {} MB\n"
                   "เสร็จแล้วโปรแกรมจะปิด ติดตั้ง แล้วเปิดขึ้นมาใหม่เอง", release.version, round(release.size / MEGABYTE))
        with ProgressWindow(self._window, words, release.size, 0) as progress:
            while not outcome and state["go on"]:
                state["go on"] = progress(min(state["done"], release.size - 1))
                self._rest()
        if not outcome:
            return None  # stopped by the person; the thread notices it by itself
        path, error = outcome[0]
        if error:
            raise error
        return path

    def _send(self, work):
        """Do work in a second thread. Its (result, error) will appear in the list."""
        outcome = []
        errand = updates.Errand(self, work)
        errand.done.connect(lambda *result: outcome.append(result))
        errand.start()
        return outcome

    @staticmethod
    def _rest():
        loop = QEventLoop()
        QTimer.singleShot(40, loop.quit)
        loop.exec()
