"""Names, file filters and the message windows that every part of the program shares."""
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox, QProgressDialog

from . import document as pdf
from .document import PasswordNeeded

NAME = "PDF ไทย"
MAKER = "Nuttachat Kumnerdpetch"
MAC = sys.platform == "darwin"
NATIVE = QKeySequence.SequenceFormat.NativeText if MAC else QKeySequence.SequenceFormat.PortableText
UNDO_HINT = f"กด {QKeySequence('Ctrl+Z').toString(NATIVE)} เพื่อเอาคืน"
OPEN_FILTER = "ไฟล์ PDF และรูปภาพ (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;ไฟล์ PDF (*.pdf)"
PDF_FILTER = "ไฟล์ PDF (*.pdf)"
PICTURE_FILTER = "ไฟล์รูปภาพ (*.png *.jpg *.jpeg *.bmp *.webp)"


def ask_password(parent, path):
    """Open a possibly locked file; returns (ok, password)."""
    password = None
    while True:
        try:
            pdf.open_pdf(path, password).close()
            return True, password
        except PasswordNeeded:
            note = "รหัสผ่านไม่ถูกต้อง ลองอีกครั้ง\n" if password is not None else ""
            password, ok = QInputDialog.getText(parent, "ไฟล์มีรหัสผ่าน", f"{note}ใส่รหัสผ่านของ {Path(path).name}",
                                                QLineEdit.EchoMode.Password)
            if not ok:
                return False, None


def show_error(parent, title, error):
    text = title
    if isinstance(error, PermissionError):
        text += "\nไฟล์อาจเปิดอยู่ในโปรแกรมอื่น หรือไม่มีสิทธิ์เขียนในโฟลเดอร์นี้"
    box = QMessageBox(QMessageBox.Icon.Warning, NAME, text, parent=parent)
    box.setInformativeText(str(error))
    box.exec()


class ProgressWindow:
    """Shows how far a long task is, with a button to stop it.

    Use it in a with statement and call it with the number of steps done;
    it answers False once the person has pressed the button.
    """

    def __init__(self, parent, text, steps, delay=500):
        self.stopped = False
        self._box = box = QProgressDialog(text, "ยกเลิก", 0, steps, parent)
        box.setWindowTitle(NAME)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setMinimumDuration(delay)
        box.setAutoReset(False)
        box.setAutoClose(False)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self._box.close()  # Qt counts this as cancelling, so stopped is noted before

    def __call__(self, done):
        self._box.setValue(done)
        QApplication.processEvents()
        self.stopped = self._box.wasCanceled()
        return not self.stopped
