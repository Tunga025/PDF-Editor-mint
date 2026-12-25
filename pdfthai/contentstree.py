"""The table of contents beside the pages."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem

from .language import tr


class ContentsTree(QTreeWidget):
    pageWanted = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("contents")
        self.setHeaderHidden(True)
        self.itemClicked.connect(self._chosen)
        self.itemActivated.connect(self._chosen)

    def _chosen(self, item, _column=0):
        self.pageWanted.emit(item.data(0, Qt.ItemDataRole.UserRole))

    def fill(self, rows):
        """rows holds (level, title, page number from 0)."""
        self.clear()
        parents = {}
        for level, title, page in rows:
            above = next((parents[n] for n in range(level - 1, 0, -1) if n in parents), None)
            item = QTreeWidgetItem(above or self, [title.strip() or "-"])
            item.setData(0, Qt.ItemDataRole.UserRole, page)
            item.setToolTip(0, tr("{} (หน้า {})", title, page + 1))
            parents = {n: i for n, i in parents.items() if n < level}
            parents[level] = item
        self.expandToDepth(0)
