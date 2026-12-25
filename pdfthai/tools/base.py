"""What every tool has in common."""
from abc import ABC, abstractmethod
from pathlib import Path

from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox

from ..language import tr
from ..messages import NAME, PDF_FILTER, show_error
from ..settings import last_folder, remember_folder

WORDS, PAGES, FILES = "แก้ไขเอกสาร", "จัดการหน้า", "จัดการไฟล์"  # the kinds of work


class Tool(ABC):
    """One thing the program can do with a PDF.

    The first screen, the menus and the window know only this class: they show
    title, description and icon, and call start(). Each tool says in run()
    what happens then. To add a tool, write a subclass and list it in TOOLS.
    """

    title: str
    description: str  # what it does for the person, in two short lines
    icon: str
    kind: str         # the group it is shown in
    needs_document = True
    on_tool_bar = False  # True where the bar over the page has a button for it

    def start(self, window):
        """Run the tool safely: whatever goes wrong is told, and the program goes on."""
        if self.needs_document and not self._ready(window):
            return
        try:
            self.run(window)
        except Exception as error:
            show_error(window, tr("{} ไม่สำเร็จ เอกสารที่เปิดอยู่ไม่เปลี่ยน", tr(self.title)), error)

    def _ready(self, window) -> bool:
        """See to it that a document is open and may be changed."""
        if not window.document:
            window.open()
        if not window.document:
            return False
        window.view.commit()
        if not window.document.can_edit:
            QMessageBox.information(window, NAME, tr("เจ้าของไฟล์นี้ไม่อนุญาตให้แก้ไข จึงใช้เครื่องมือนี้ไม่ได้"))
            return False
        return True

    @abstractmethod
    def run(self, window):
        """Do the work. An exception raised here is shown to the person."""


def confirmed(dialog) -> bool:
    return dialog.exec() == QDialog.DialogCode.Accepted


def ask_new_file(window, title, ending) -> str | None:
    """Ask where to save a copy. The opened file itself is refused, because the copy differs from it."""
    opened = window.document.path
    stem = opened.stem if opened else tr("เอกสารใหม่")
    suggestion = str(Path(last_folder()) / f"{stem} {ending}.pdf")
    path, _ = QFileDialog.getSaveFileName(window, title, suggestion, tr(PDF_FILTER))
    if not path:
        return None
    if opened and Path(path).resolve() == opened.resolve():
        QMessageBox.warning(window, NAME, tr("ไฟล์นี้เปิดอยู่ ตั้งชื่อใหม่เพื่อเก็บไฟล์เดิมไว้"))
        return None
    remember_folder(path)
    return path
