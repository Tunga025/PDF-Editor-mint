"""The box for choosing a font: type a part of the name to search, and see each font in its own letters."""
from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtWidgets import QComboBox, QCompleter, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from .language import tr

ROW_HEIGHT = 34
LIST_WIDTH = 460
SAMPLE_PIXELS = 20


class _SampleRows(QStyledItemDelegate):
    """Draws the name of a font, with a few words set in it at the right."""

    def __init__(self, sample, parent):
        super().__init__(parent)
        self._sample = sample

    def sizeHint(self, option, index):
        return QSize(LIST_WIDTH, ROW_HEIGHT)

    def paint(self, painter, option, index):
        row = QStyleOptionViewItem(option)
        self.initStyleOption(row, index)
        family, row.text = row.text, ""
        row.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, row, painter, row.widget)
        painter.save()
        space = row.rect.adjusted(12, 0, -12, 0)
        half = space.width() // 2
        painter.drawText(QRect(space.left(), space.top(), half, space.height()), Qt.AlignmentFlag.AlignVCenter, family)
        words, font = self._sample(family)
        font.setPixelSize(SAMPLE_PIXELS)
        painter.setFont(font)
        painter.setClipRect(space)
        painter.drawText(QRect(space.left() + half, space.top(), half, space.height()),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, words)
        painter.restore()


class FontBox(QComboBox):
    def __init__(self, families, sample):
        """sample(family) gives the words to show for a font, and the font to draw them with."""
        super().__init__()
        self.setEditable(True)
        self.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.setMaxVisibleItems(14)
        self.setAccessibleName(tr("แบบอักษร"))
        self.setToolTip(tr("พิมพ์ชื่อฟอนต์เพื่อค้นหา หรือกดลูกศรเพื่อดูทั้งหมด"))
        self._family = ""
        self._rows = _SampleRows(sample, self)
        self.setItemDelegate(self._rows)
        self.view().setMinimumWidth(LIST_WIDTH)
        self.addItems(families)
        self._search_anywhere()
        self.textActivated.connect(self.show_family)
        self.lineEdit().editingFinished.connect(self._undo_unknown)

    def _search_anywhere(self):
        finder = QCompleter(self.model(), self)
        finder.setFilterMode(Qt.MatchFlag.MatchContains)
        finder.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        finder.setMaxVisibleItems(10)
        self.setCompleter(finder)
        finder.popup().setItemDelegate(self._rows)
        finder.popup().setMinimumWidth(LIST_WIDTH)

    def set_families(self, families):
        self.blockSignals(True)
        self.clear()
        self.addItems(families)
        self.blockSignals(False)
        self.show_family(self._family)

    def show_family(self, family):
        self._family = family
        self.setCurrentIndex(self.findText(family, Qt.MatchFlag.MatchExactly))
        self.setEditText(family)
        self.lineEdit().setCursorPosition(0)

    def _undo_unknown(self):
        """Words that are not the name of a font must not stay in the box."""
        if self.findText(self.currentText(), Qt.MatchFlag.MatchFixedString) < 0:
            self.show_family(self._family)
