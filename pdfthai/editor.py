"""The boxes that the person types in, right on the page."""
from dataclasses import replace

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QGuiApplication, QKeySequence, QPainterPath, QPen,
                           QTextBlockFormat, QTextCharFormat, QTextCursor, QTransform)
from PySide6.QtWidgets import QGraphicsTextItem

from .celltext import CENTER, LEADING, RIGHT
from .theme import DEEP
from .writer import Run

WORD_EDGE = 1.5   # the frame around a word being typed, in points; lines have LINE_EDGE
LINE_EDGE = 4
BORDER = 0.4      # points left free inside a cell, so that its border stays in sight
ACCENT = QColor(DEEP)
FINE = 20       # text is laid out this much larger and scaled down, for exact sizes
FAMILY, BOLD, ITALIC, SIZE, UNDERLINE = (QTextCharFormat.Property.UserProperty + i for i in range(1, 6))

_registered = {}


def screen_font(cat, family, bold, italic, size) -> QFont:
    face = cat.face(family, bold, italic)
    if face.path not in _registered:
        fid = QFontDatabase.addApplicationFont(face.path)
        names = QFontDatabase.applicationFontFamilies(fid) if fid >= 0 else []
        _registered[face.path] = names[min(face.index, len(names) - 1)] if names else family
    font = QFont([_registered[face.path], "Sarabun", "Tahoma"])
    font.setPixelSize(max(1, round(size * FINE)))
    font.setBold(bold)
    font.setItalic(italic)
    font.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return font


def font_sample(cat, family) -> tuple[str, QFont]:
    """A few words to show what a font looks like."""
    words = "สวัสดี กขค 123" if cat.face(family).thai else "Abc 123"
    return words, screen_font(cat, family, False, False, 1)


def char_format(cat, run: Run) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setFont(screen_font(cat, run.family, run.bold, run.italic, run.size))
    f.setForeground(QBrush(QColor.fromRgbF(*run.color)))
    f.setProperty(FAMILY, run.family)
    f.setProperty(BOLD, run.bold)
    f.setProperty(ITALIC, run.italic)
    f.setProperty(SIZE, float(run.size))
    f.setProperty(UNDERLINE, run.underline)
    f.setFontUnderline(run.underline)
    return f


def format_run(f: QTextCharFormat, text: str) -> Run:
    c = f.foreground().color()
    return Run(text, f.property(FAMILY) or "Sarabun", float(f.property(SIZE) or 16),
               (c.redF(), c.greenF(), c.blueF()), bool(f.property(BOLD)), bool(f.property(ITALIC)), bool(f.property(UNDERLINE)))


class Editor(QGraphicsTextItem):
    """The box the person types in. It sits on the page exactly over the text."""
    finished = Signal(bool)
    moved = Signal()

    def __init__(self, cat, paragraphs, style, origin, direction, width, leading, indent, background, edge=LINE_EDGE):
        super().__init__()
        self.edge = edge
        self.cat, self.origin, self.direction, self.wrap = cat, origin, direction, width
        self.leading, self.indent, self.background = leading, indent, background
        self._done = False
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextEditorInteraction)
        doc = self.document()
        doc.setDocumentMargin(0)
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        block = QTextBlockFormat()
        if leading:
            block.setLineHeight(leading * FINE, QTextBlockFormat.LineHeightTypes.FixedHeight.value)
        for i, runs in enumerate(paragraphs or [[]]):
            first = QTextBlockFormat(block)
            first.setTextIndent(indent * FINE if i == 0 else 0)
            if i:
                cursor.insertBlock(first)
            else:
                cursor.setBlockFormat(first)
            cursor.setBlockCharFormat(char_format(cat, runs[0] if runs else style))
            for r in runs:
                cursor.insertText(r.text, char_format(cat, r))
        cursor.endEditBlock()
        doc.clearUndoRedoStacks()
        self.setTextWidth(width * FINE if width else -1)
        cursor = QTextCursor(doc)
        if not any(runs for runs in paragraphs or []):
            cursor.setCharFormat(char_format(cat, style))
        cursor.movePosition(QTextCursor.MoveOperation.End)
        self.setTextCursor(cursor)
        self._place()
        doc.contentsChanged.connect(self._place)
        self.initial = self.content()

    def _place(self):
        self._place_first_line()

    def _place_first_line(self, scale=1.0):
        """Keep the first baseline at origin whatever the font size is."""
        layout = self.document().firstBlock().layout()
        base = layout.position().y() + (layout.lineAt(0).y() + layout.lineAt(0).ascent() if layout.lineCount() else 0)
        dx, dy = self.direction
        t = QTransform(dx, dy, -dy, dx, self.origin[0], self.origin[1])
        t.scale(scale / FINE, scale / FINE)
        t.translate(0, -base)
        self.setTransform(t)

    def content(self) -> list:
        out = []
        block = self.document().begin()
        while block.isValid():
            runs = []
            it = block.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid():
                    runs.append(format_run(frag.charFormat(), frag.text().replace("\u2028", " ")))
                it += 1
            out.append(runs)
            block = block.next()
        while len(out) > 1 and not any(r.text.strip() for r in out[-1]):
            out.pop()
        return out

    def style(self) -> Run:
        cursor = self.textCursor()
        return format_run(cursor.charFormat(), "")

    def apply(self, **change):
        """Restyle the selected text, or everything when nothing is selected."""
        cursor = self.textCursor()
        whole = not cursor.hasSelection()
        spot = QTextCursor(cursor)
        work = QTextCursor(self.document())
        a, b = (0, self.document().characterCount() - 1) if whole else (cursor.selectionStart(), cursor.selectionEnd())
        work.beginEditBlock()
        for pos in range(a, b):
            work.setPosition(pos)
            work.setPosition(pos + 1, QTextCursor.MoveMode.KeepAnchor)
            work.setCharFormat(char_format(self.cat, replace(format_run(work.charFormat(), ""), **change)))
        work.endEditBlock()
        new = char_format(self.cat, replace(format_run(spot.charFormat(), ""), **change))
        spot.setCharFormat(new)
        self.setTextCursor(spot)
        self._place()
        self.setFocus()

    def boundingRect(self):
        return super().boundingRect().adjusted(-self.edge * FINE, -self.edge * FINE / 2, self.edge * FINE, self.edge * FINE / 2)

    def paint(self, painter, option, widget=None):
        r = self.boundingRect()
        painter.fillRect(r, self.background)
        pen = QPen(ACCENT, 0)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawRect(r)
        option.state &= ~option.state.State_HasFocus
        super().paint(painter, option, widget)

    def finish(self, keep):
        if not self._done:
            self._done = True
            self.finished.emit(keep)

    def insert_plain(self, text):
        cursor = self.textCursor()
        cursor.insertText(text.replace("\r\n", "\n"), cursor.charFormat())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.finish(False)
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.finish(True)
        elif event.matches(QKeySequence.StandardKey.Paste):
            # Plain text only: text copied from the web would bring foreign fonts along.
            self.insert_plain(QGuiApplication.clipboard().text())
        else:
            super().keyPressEvent(event)

    def dropEvent(self, event):
        event.ignore()


class CellEditor(Editor):
    """The box for a cell of a table: as large as the cell, with its colour. Long text becomes smaller, as it will on the page."""
    stepped = Signal(str)   # the name of the method of PdfView that goes to the wanted cell

    def __init__(self, cat, text, background):
        self.text, self._is_placing = text, False
        leading = text.leading or text.style.size * LEADING
        super().__init__(cat, text.paragraphs, text.style, text.point(text.start, 0), text.direction, text.width, leading, 0, background)
        option = self.document().defaultTextOption()
        option.setAlignment({CENTER: Qt.AlignmentFlag.AlignHCenter, RIGHT: Qt.AlignmentFlag.AlignRight}.get(text.align, Qt.AlignmentFlag.AlignLeft))
        self.document().setDefaultTextOption(option)
        self._place()

    def _place(self):
        """Fit the text into the cell, and put its first baseline where it will be on the page."""
        if self._is_placing:
            return
        self._is_placing = True  # a new width tells the document that it has changed
        made = self.text.layout(self.cat, self.content())
        self.setTextWidth(self.wrap * FINE / made.scale)
        self._is_placing = False
        self.prepareGeometryChange()
        self.origin = self.text.point(self.text.start, made.first)
        self._place_first_line(made.scale)

    def _cell(self) -> QRectF:
        """The cell in the coordinates of this box."""
        cell = self.text.cell
        corners = QRectF(QPointF(cell.x0, cell.y0), QPointF(cell.x1, cell.y1)).adjusted(BORDER, BORDER, -BORDER, -BORDER)
        back, _ = self.transform().inverted()
        return back.mapRect(corners)

    def boundingRect(self):
        return self._cell() if hasattr(self, "text") else super().boundingRect()

    def shape(self):
        path = QPainterPath()
        path.addRect(self._cell())
        return path

    def contains(self, point):
        return self._cell().contains(point)

    def paint(self, painter, option, widget=None):
        painter.setClipRect(self._cell())
        super().paint(painter, option, widget)

    def put_cursor_at(self, point):
        """Put the cursor where the person clicked, point being in the coordinates of the page."""
        spot = self.document().documentLayout().hitTest(self.mapFromParent(point), Qt.HitTestAccuracy.FuzzyHit)
        cursor = self.textCursor()
        cursor.setPosition(max(0, spot))
        self.setTextCursor(cursor)

    def sceneEvent(self, event):
        """Qt would take the Tab key to go to the next thing on the page."""
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.keyPressEvent(event)
            return True
        return super().sceneEvent(event)

    def keyPressEvent(self, event):
        shift = event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        if event.key() in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
            self.stepped.emit("to_cell_before" if shift or event.key() == Qt.Key.Key_Backtab else "to_next_cell")
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if shift:
                self.textCursor().insertBlock()
            else:
                self.stepped.emit("to_cell_below")
        else:
            super().keyPressEvent(event)
