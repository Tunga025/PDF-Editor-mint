"""Finds letters in pictures where the person clicks, or on a scanned page that comes into view for editing."""
from PySide6.QtCore import QObject, QTimer

from .language import tr
from .pagereader import PageReader
from .view import SELECT

SETTLED = 400   # milliseconds that a page stays in view before it is read without a click


class TextFinder(QObject):
    def __init__(self, view, say, show_state):
        """say(words) tells the person something; show_state() is called whenever reading starts or ends."""
        super().__init__(view)
        self._view, self._say, self._show_state = view, say, show_state
        self._wanted = None     # (page number, x, y) of a click that waits for the letters there
        self._reader = PageReader(self)
        self._reader.found.connect(self._found)
        self._reader.finished.connect(self._finished)
        self._settled = QTimer(self, singleShot=True, interval=SETTLED)
        self._settled.timeout.connect(self._read_scan)
        view.unknownClicked.connect(self._look_at)

    def page_shown(self):
        """The person has come to a page, or has started to edit."""
        self._settled.start()

    def is_reading(self) -> bool:
        """Whether the page in view is being read."""
        view = self._view
        return bool(view.document and view.pages) and self._reader.is_reading(view.document, view.current())

    def forget(self, document):
        """A document is closed, or has to be read in other languages."""
        self._wanted = None
        self._reader.forget(document)

    def stop(self):
        self._settled.stop()
        self._wanted = None
        self._reader.stop()

    def _read_scan(self):
        view = self._view
        if view.mode != SELECT or not view.document or not view.document.can_edit or view.editor or self.is_reading():
            return
        number = view.current()
        if not view.document.has_text(number) and not view.document.is_read(number) and not view.document.is_blank(number):
            self._read(number)

    def _look_at(self, number, x, y):
        """A click on something that the file doesn't call text."""
        document = self._view.document
        if self._reader.is_reading(document, number):
            self._wanted = number, x, y
        elif not document.is_read(number):
            self._wanted = number, x, y
            self._read(number, (x, y))
        else:
            self._give_up()

    def _read(self, number, point=(0, 0)):
        try:
            self._reader.read(self._view.document, number, point)
        except OSError as error:  # no room for the picture
            self._wanted = None
            self._say(tr("อ่านตัวอักษรจากภาพไม่สำเร็จ: {}", error))
        self._show_state()

    def _give_up(self):
        self._wanted = None
        self._say(tr("อ่านตัวอักษรตรงนี้ไม่ออก เพิ่มข้อความ ได้ หรือเลือกภาษาอื่นที่เมนู ภาษา"))

    def _found(self, document, number):
        view = self._view
        if document is not view.document or number >= len(view.pages):
            return
        page = view.pages[number]
        page.items = None
        if self._wanted and self._wanted[0] == number and not view.editor and view.mode == SELECT:
            self._choose(page)

    def _choose(self, page):
        _, x, y = self._wanted
        item = page.text_near(x, y)
        if item and (item.places or not item.is_unreadable):
            self._wanted = None
            self._view.select((page.number, item))

    def _finished(self, document, number, trouble):
        if document is self._view.document:
            if trouble:
                self._wanted = None
                self._say(tr("อ่านตัวอักษรจากภาพไม่สำเร็จ: {}", trouble))
            elif self._wanted and self._wanted[0] == number:
                self._give_up()
        self._show_state()
