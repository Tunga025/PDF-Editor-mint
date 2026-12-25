"""The last safety net: an error that nothing else caught is written down and told, and the program goes on."""
import faulthandler
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QStandardPaths, Signal

from . import LABEL
from .messages import show_error

LARGEST_LOG = 1_000_000  # bytes


class CrashGuard(QObject):
    _failed = Signal(str)  # carries errors of other threads over to the window's thread

    def __init__(self, window):
        super().__init__(window)
        self._window, self._telling = window, False
        self._log = self._open_log()
        self._failed.connect(self._tell)

    @staticmethod
    def _open_log():
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        path = folder / "error.log"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if path.exists() and path.stat().st_size > LARGEST_LOG:
                path.replace(folder / "error-old.log")
            return open(path, "a", encoding="utf-8")
        except OSError:
            return None  # going on without a log is better than not starting

    def install(self):
        sys.excepthook = self.handle
        threading.excepthook = lambda failure: self.handle(failure.exc_type, failure.exc_value, failure.exc_traceback)
        if self._log:
            faulthandler.enable(self._log)  # notes where even a hard crash happened

    def handle(self, kind, error, trace):
        self._write("".join(traceback.format_exception(kind, error, trace)))
        self._failed.emit(str(error) or kind.__name__)

    def _write(self, text):
        if not self._log:
            return
        try:
            self._log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {LABEL}\n{text}\n")
            self._log.flush()
        except OSError:
            pass

    def _tell(self, reason):
        """One window at a time: an error while drawing would otherwise open them without end."""
        if self._telling:
            return
        self._telling = True
        try:
            show_error(self._window, "เกิดข้อผิดพลาดที่ไม่คาดคิด งานที่เปิดอยู่ยังอยู่ ลองบันทึกเป็นไฟล์ใหม่ไว้ก่อน", reason)
        finally:
            self._telling = False
