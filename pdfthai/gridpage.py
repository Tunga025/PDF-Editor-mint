"""The work area for putting pages in order: a heading, all pages, and a bar for the ones that are chosen."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from .floating import SelectionBar
from .language import tr
from .pagelist import PageGrid
from .parts import label
from .theme import px


class GridPage(QWidget):
    def __init__(self, rotate, delete, extract):
        super().__init__()
        self.setObjectName("gridPage")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.grid = PageGrid()
        self._heading, hint = label("", "cardTitle"), label(tr("คลิกเพื่อเลือกหน้า ลากหน้าไปวางเพื่อเปลี่ยนลำดับ ดับเบิลคลิกเพื่ออ่านหน้านั้น"), "cardText", True)
        column = QVBoxLayout(self)
        column.setContentsMargins(px(32), px(20), px(6), 0)
        column.setSpacing(px(3))
        column.addWidget(self._heading)
        column.addWidget(hint)
        column.addWidget(self.grid, 1)
        self.bar = SelectionBar(self, rotate, delete, extract)
        self.grid.itemSelectionChanged.connect(self.show_chosen)

    def show_document(self, document, name, chosen=()):
        self._heading.setText(tr("{} · {} หน้า", name, document.page_count))
        self.grid.show_document(document, chosen)
        self.show_chosen()

    def show_nothing(self):
        self.grid.show_nothing()
        self.show_chosen()

    def show_chosen(self):
        self.bar.show_count(len(self.grid.selected()))
