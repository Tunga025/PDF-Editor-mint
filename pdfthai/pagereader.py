"""Reads the letters in the picture of a page with a second process, so that the window goes on working."""
import json
import sys
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, Signal

from . import letters, readinglanguages

MAIN = Path(__file__).resolve().parent.parent / "main.py"


def _command() -> list[str]:
    """How this program starts itself. Installed, it is one with its Python; elsewhere Python needs the script."""
    by_itself = getattr(sys, "frozen", False) or not Path(sys.executable).stem.lower().startswith("python")
    return [sys.executable] if by_itself else [sys.executable, str(MAIN)]


class PageReader(QObject):
    """Reads one page at a time. What it finds goes to the document line by line."""
    found = Signal(object, int)         # document, page number: more text can be chosen there now
    finished = Signal(object, int, str) # document, page number (-1 when it is gone), what went wrong or nothing

    def __init__(self, parent):
        super().__init__(parent)
        self._process, self._document, self._page = None, None, 0
        self._sheet = self._shades = None
        self._folder = None

    def is_reading(self, document, pno) -> bool:
        return self._process is not None and self._document is document and self._page == document.doc.page_xref(pno)

    def read(self, document, pno, point=(0, 0)):
        """Start with the text nearest to a point of the page."""
        self.stop()
        self._document, self._page = document, document.doc.page_xref(pno)
        self._sheet, self._shades = document.picture_to_read(pno), document.shades(pno)
        self._folder = tempfile.TemporaryDirectory(prefix="PDFEditorMint-", ignore_cleanup_errors=True)
        picture = Path(self._folder.name) / "page"
        picture.write_bytes(self._sheet.as_file())
        files = "|".join(str(readinglanguages.file_of(code)) for code in readinglanguages.chosen())
        near = (str(round(v)) for v in self._sheet.dot_at(point))
        program, *arguments = _command()
        process = self._process = QProcess(self)
        process.readyReadStandardOutput.connect(self._take)
        process.finished.connect(lambda *_: self._end(process))
        process.errorOccurred.connect(lambda error: error == QProcess.ProcessError.FailedToStart and self._end(process))
        process.start(program, [*arguments, letters.FLAG, str(picture), files, *near])

    def stop(self):
        """Give up what is being read, if anything is."""
        process, self._process = self._process, None
        if process:
            process.kill()
            process.waitForFinished(2000)
            process.deleteLater()
            self._folder.cleanup()

    def forget(self, document):
        """A document is closed."""
        if document is self._document:
            self.stop()
            self._document = None

    def _page_number(self) -> int:
        """Where the page is now; it may have been moved or deleted since. -1 when it is gone."""
        doc = self._document.doc
        return next((n for n in range(doc.page_count) if doc.page_xref(n) == self._page), -1)

    def _take(self):
        pno, more = self._page_number(), False
        while self._process and self._process.canReadLine():
            told = bytes(self._process.readLine().data())
            if pno >= 0 and told.startswith(b"{"):
                self._document.add_read(pno, self._sheet.line(json.loads(told)), self._shades)
                more = True
        if more:
            self.found.emit(self._document, pno)

    def _end(self, process):
        if process is not self._process:
            return  # it was stopped
        self._take()
        self._process = None
        fine = process.exitStatus() == QProcess.ExitStatus.NormalExit and process.exitCode() == 0
        words = bytes(process.readAllStandardError().data()).decode("utf-8", "replace").strip()
        trouble = "" if fine else (words.splitlines() or [process.errorString()])[-1]
        process.deleteLater()
        self._folder.cleanup()
        pno = self._page_number()
        if fine and pno >= 0:
            self._document.note_read(pno, self._shades)
        self.finished.emit(self._document, pno, trouble)
