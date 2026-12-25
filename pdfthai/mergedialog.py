"""The window for joining several files into one."""
from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel, QMessageBox,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from . import document as pdf
from .document import NotAllowed
from .fitting import FRAME
from .icons import icon
from .language import tr
from .messages import NAME, OPEN_FILTER, PDF_FILTER, ask_password, show_error
from .settings import last_folder, remember_folder


class MergeDialog(QDialog):
    """Choose files, their order and pages, then join them into one PDF."""

    def __init__(self, parent, paths=(), would_replace_open=lambda path: False):
        super().__init__(parent)
        self.setWindowTitle(tr("รวมไฟล์ PDF"))
        self.setMinimumSize(520, 320)
        self.target = None
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("ไฟล์ (เรียงจากบนลงล่าง)"), tr("จำนวนหน้า"), tr("หน้าที่ใช้")])
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 170)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        add, remove, up, down = (QPushButton(t) for t in (tr("เพิ่มไฟล์…"), tr("เอาออก"), tr("เลื่อนขึ้น"), tr("เลื่อนลง")))
        up.setIcon(icon("up"))
        down.setIcon(icon("down"))
        add.clicked.connect(self._pick)
        remove.clicked.connect(self._remove)
        up.clicked.connect(lambda: self._move(-1))
        down.clicked.connect(lambda: self._move(1))
        about = QLabel(tr("เพิ่มไฟล์ที่ต้องการ เรียงลำดับ แล้วกด รวมไฟล์ จะได้ PDF ไฟล์ใหม่ 1 ไฟล์ ไฟล์เดิมไม่เปลี่ยน"))
        about.setWordWrap(True)
        side = QHBoxLayout()
        for b in (add, remove, up, down):
            b.setAutoDefault(False)
            side.addWidget(b)
        side.addStretch()
        hint = QLabel(tr("ช่อง “หน้าที่ใช้” เว้นว่างไว้เพื่อใช้ทุกหน้า หรือพิมพ์ เช่น 1-3, 5"))
        hint.setWordWrap(True)
        self._would_replace_open = would_replace_open
        self.go = QPushButton(tr("รวมไฟล์"))
        self.go.setObjectName("main")
        self.go.clicked.connect(self._merge)
        close = QPushButton(tr("ยกเลิก"))
        close.clicked.connect(self.reject)
        close.setAutoDefault(False)
        foot = QHBoxLayout()
        foot.addWidget(hint, 1)
        foot.addWidget(close)
        foot.addWidget(self.go)
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        box.setSpacing(12)
        box.addWidget(about)
        box.addLayout(side)
        box.addWidget(self.table)
        box.addLayout(foot)
        self.resize(QSize(760, 470).boundedTo(self.screen().availableGeometry().size() - FRAME))
        self.add(paths)

    def _pick(self):
        self.add(QFileDialog.getOpenFileNames(self, tr("เลือกไฟล์ที่จะรวม"), last_folder(), tr(OPEN_FILTER))[0])

    def add(self, paths):
        for path in paths:
            try:
                ok, password = ask_password(self, path)
                if not ok:
                    continue
                with pdf.open_pdf(path, password) as doc:
                    count = doc.page_count
                pdf.open_source(path, password).close()
            except NotAllowed:
                QMessageBox.warning(self, NAME, tr("เจ้าของไฟล์นี้ไม่อนุญาตให้นำหน้าไปรวมกับไฟล์อื่น\n"
                                                   "{}", path))
                continue
            except Exception:
                QMessageBox.warning(self, NAME, tr("เปิดไฟล์นี้ไม่ได้ ไฟล์อาจเสียหายหรือไม่ใช่ไฟล์ PDF\n"
                                                   "{}", path))
                continue
            remember_folder(path)
            row = self.table.rowCount()
            self.table.insertRow(row)
            name = QTableWidgetItem(Path(path).name)
            name.setToolTip(str(path))
            name.setData(Qt.ItemDataRole.UserRole, (str(path), password, count))
            pages = QTableWidgetItem(str(count))
            pages.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            for cell in (name, pages):
                cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(row, 0, name)
            self.table.setItem(row, 1, pages)
            self.table.setItem(row, 2, QTableWidgetItem(""))
        self.go.setEnabled(self.table.rowCount() > 0)

    def _remove(self):
        for row in sorted({i.row() for i in self.table.selectedIndexes()}, reverse=True):
            self.table.removeRow(row)
        self.go.setEnabled(self.table.rowCount() > 0)

    def _move(self, step):
        row = self.table.currentRow()
        other = row + step
        if row < 0 or not 0 <= other < self.table.rowCount():
            return
        for col in range(3):
            a, b = self.table.takeItem(row, col), self.table.takeItem(other, col)
            self.table.setItem(row, col, b)
            self.table.setItem(other, col, a)
        self.table.selectRow(other)

    def sources(self):
        """Read the table; raises ValueError with a Thai message."""
        out = []
        for row in range(self.table.rowCount()):
            path, password, count = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
            text = self.table.item(row, 2).text()
            try:
                pdf.parse_ranges(text, count)
            except ValueError:
                raise ValueError(tr("หน้าที่ใช้ของ {} ไม่ถูกต้อง: {}\n"
                                    "ไฟล์นี้มี {} หน้า ให้พิมพ์แบบนี้ 1-3, 5", Path(path).name, text, count)) from None
            out.append((path, text, password))
        return out

    def _merge(self):
        try:
            sources = self.sources()
        except ValueError as error:
            QMessageBox.warning(self, NAME, str(error))
            return
        target, _ = QFileDialog.getSaveFileName(self, tr("บันทึกไฟล์ที่รวมแล้ว"), str(Path(last_folder()) / tr("ไฟล์รวม.pdf")),
                                                tr(PDF_FILTER))
        if not target or self._would_replace_open(target):
            return
        try:
            pdf.merge(sources, target)
        except Exception as error:
            show_error(self, tr("รวมไฟล์ไม่สำเร็จ"), error)
            return
        self.target = target
        self.accept()
