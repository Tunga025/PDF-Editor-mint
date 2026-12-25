"""Main window, merge dialog and program start."""
import os
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSettings, QSize, QStandardPaths, Qt, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QFont, QFontDatabase, QIcon, QImage, QKeySequence, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QPushButton, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QToolBar,
                               QToolButton, QVBoxLayout, QWidget)

from . import LABEL
from . import document as pdf
from .document import Document, NotAllowed, PasswordNeeded
from .fonts import BUNDLED, Catalogue
from .icons import icon
from .view import ERASE, SELECT, TEXT, PdfView

NAME = "PDF ไทย"
OPEN_FILTER = "ไฟล์ PDF และรูปภาพ (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;ไฟล์ PDF (*.pdf)"

STYLE = """
* { font-family: 'Sarabun', 'Leelawadee UI', 'Tahoma'; font-size: 11pt; color: #28374a; }
QMainWindow, QDialog, QMessageBox { background: #f6f7f9; }
QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid #d5dbe2; padding: 4px 8px; spacing: 2px; }
QToolBar#format { background: #f6f7f9; padding: 5px 10px; spacing: 6px; }
QToolBar::separator { background: #d5dbe2; width: 1px; margin: 6px 6px; }
QToolButton { border: 1px solid transparent; border-radius: 5px; padding: 4px 9px; background: transparent; }
QToolButton:hover { background: #eef1f5; }
QToolButton:checked { background: #fbe9e5; border-color: #c8452f; }
QToolButton:focus, QPushButton:focus { border-color: #5b7fa6; }
QToolButton:disabled { color: #a3acb7; }
QPushButton { background: #ffffff; border: 1px solid #b9c1cb; border-radius: 5px; padding: 6px 16px; }
QPushButton:hover { background: #eef1f5; }
QPushButton:default, QPushButton#main { background: #c8452f; border-color: #c8452f; color: #ffffff; }
QPushButton#main:hover, QPushButton:default:hover { background: #b03a26; }
QPushButton:disabled, QPushButton#main:disabled { background: #e6e9ed; border-color: #e6e9ed; color: #8a94a0; }
QListWidget#pages { background: #eef1f5; border: 0; border-right: 1px solid #d5dbe2; }
QListWidget#pages::item { border-radius: 5px; padding: 6px; margin: 2px 6px; }
QListWidget#pages::item:selected { background: #fbe9e5; border: 1px solid #c8452f; color: #28374a; }
QTableWidget { background: #ffffff; border: 1px solid #d5dbe2; gridline-color: #eef1f5;
  selection-background-color: #fbe9e5; selection-color: #28374a; }
QHeaderView::section { background: #eef1f5; border: 0; padding: 6px; }
QStatusBar { background: #ffffff; border-top: 1px solid #d5dbe2; }
QLabel#title { font-size: 26pt; font-weight: bold; }
QLabel#version { color: #66717e; }
QMenu { background: #ffffff; border: 1px solid #b9c1cb; } QMenu::item { padding: 6px 26px; }
QMenu::item:selected { background: #fbe9e5; } QMenu::item:disabled { color: #a3acb7; }
"""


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


class MergeDialog(QDialog):
    """Choose files, their order and pages, then join them into one PDF."""

    def __init__(self, parent, paths=()):
        super().__init__(parent)
        self.setWindowTitle("รวมไฟล์ PDF")
        self.resize(760, 470)
        self.target = None
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["ไฟล์ (เรียงจากบนลงล่าง)", "จำนวนหน้า", "หน้าที่ใช้"])
        head = self.table.horizontalHeader()
        head.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(1, 110)
        self.table.setColumnWidth(2, 170)
        self.table.verticalHeader().setDefaultSectionSize(36)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        add, remove, up, down = (QPushButton(t) for t in ("เพิ่มไฟล์…", "เอาออก", "เลื่อนขึ้น", "เลื่อนลง"))
        up.setIcon(icon("up"))
        down.setIcon(icon("down"))
        add.clicked.connect(self._pick)
        remove.clicked.connect(self._remove)
        up.clicked.connect(lambda: self._move(-1))
        down.clicked.connect(lambda: self._move(1))
        side = QHBoxLayout()
        for b in (add, remove, up, down):
            b.setAutoDefault(False)
            side.addWidget(b)
        side.addStretch()
        hint = QLabel("ช่อง “หน้าที่ใช้” เว้นว่างไว้เพื่อใช้ทุกหน้า หรือพิมพ์ เช่น 1-3, 5")
        self.go = QPushButton("รวมไฟล์")
        self.go.setObjectName("main")
        self.go.clicked.connect(self._merge)
        close = QPushButton("ยกเลิก")
        close.clicked.connect(self.reject)
        close.setAutoDefault(False)
        foot = QHBoxLayout()
        foot.addWidget(hint, 1)
        foot.addWidget(close)
        foot.addWidget(self.go)
        box = QVBoxLayout(self)
        box.addLayout(side)
        box.addWidget(self.table)
        box.addLayout(foot)
        self.add(paths)

    def _pick(self):
        self.add(QFileDialog.getOpenFileNames(self, "เลือกไฟล์ที่จะรวม", last_folder(), OPEN_FILTER)[0])

    def add(self, paths):
        for path in paths:
            try:
                ok, password = ask_password(self, path)
                if not ok:
                    continue
                with pdf.open_pdf(path, password) as doc:
                    count = doc.page_count
            except Exception:
                QMessageBox.warning(self, NAME, f"เปิดไฟล์นี้ไม่ได้ ไฟล์อาจเสียหายหรือไม่ใช่ PDF\n{path}")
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
                raise ValueError(f"หน้าที่ใช้ของ {Path(path).name} ไม่ถูกต้อง: {text}\n"
                                 f"ไฟล์นี้มี {count} หน้า พิมพ์ได้ เช่น 1-3, 5") from None
            out.append((path, text, password))
        return out

    def _merge(self):
        try:
            sources = self.sources()
        except ValueError as error:
            QMessageBox.warning(self, NAME, str(error))
            return
        target, _ = QFileDialog.getSaveFileName(self, "บันทึกไฟล์ที่รวมแล้ว", str(Path(last_folder()) / "ไฟล์รวม.pdf"),
                                                "ไฟล์ PDF (*.pdf)")
        if not target:
            return
        try:
            pdf.merge(sources, target)
        except Exception as error:
            show_error(self, "รวมไฟล์ไม่สำเร็จ", error)
            return
        self.target = target
        self.accept()


def last_folder():
    saved = QSettings().value("folder", "")
    if saved and Path(saved).is_dir():
        return saved
    return QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)


def remember_folder(path):
    QSettings().setValue("folder", str(Path(path).parent))


def show_error(parent, title, error):
    text = title
    if isinstance(error, PermissionError):
        text += "\nไฟล์อาจเปิดอยู่ในโปรแกรมอื่น หรือไม่มีสิทธิ์เขียนในโฟลเดอร์นี้"
    box = QMessageBox(QMessageBox.Icon.Warning, NAME, text, parent=parent)
    box.setInformativeText(str(error))
    box.exec()


class PageList(QListWidget):
    reordered = Signal(list)

    def __init__(self):
        super().__init__()
        self.setObjectName("pages")
        self.setViewMode(QListView.ViewMode.IconMode)
        self.setFlow(QListView.Flow.TopToBottom)
        self.setWrapping(False)
        self.setMovement(QListView.Movement.Snap)
        self.setIconSize(QSize(120, 150))
        self.setGridSize(QSize(158, 196))
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setMinimumWidth(176)
        self.setMaximumWidth(260)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAccessibleName("รายการหน้า")

    def selected(self):
        return sorted(self.row(i) for i in self.selectedItems())

    def dropEvent(self, event):
        # Work out the new order here; the list is rebuilt from the document afterwards.
        y = event.position().toPoint().y() + self.verticalScrollBar().value()
        at = max(0, min(self.count(), round(y / self.gridSize().height())))
        moving = self.selected()
        event.setDropAction(Qt.DropAction.IgnoreAction)
        event.accept()
        rest = [i for i in range(self.count()) if i not in moving]
        at -= sum(1 for i in moving if i < at)
        order = rest[:at] + moving + rest[at:]
        if moving and order != list(range(self.count())):
            self.reordered.emit(order)


class FontLoader(QObject):
    ready = Signal()


class MainWindow(QMainWindow):
    def __init__(self, catalogue, load_fonts=True):
        super().__init__()
        self.cat, self.document = catalogue, None
        self.resize(1240, 820)
        self.view = PdfView(catalogue)
        self.pages = PageList()
        split = QSplitter()
        split.addWidget(self.pages)
        split.addWidget(self.view)
        split.setStretchFactor(1, 1)
        split.setCollapsible(1, False)
        split.setHandleWidth(1)
        self.stack = QStackedWidget()
        self.stack.addWidget(self._welcome())
        self.stack.addWidget(split)
        self.setCentralWidget(self.stack)
        self.setAcceptDrops(True)
        self._build_actions()
        self._build_format_bar()
        self._build_status()
        v = self.view
        v.selectionChanged.connect(self._sync)
        v.editingChanged.connect(self._sync)
        v.edited.connect(self._edited)
        v.failed.connect(lambda e: show_error(self, "ทำรายการนี้ไม่สำเร็จ เอกสารกลับไปเป็นเหมือนเดิมแล้ว", e))
        v.currentPage.connect(self._page_changed)
        v.zoomChanged.connect(lambda z: self.zoom_label.setText(f"{round(z * 100)}%"))
        v.filesDropped.connect(self._dropped)
        self.pages.itemClicked.connect(lambda i: v.go_to(self.pages.row(i)))
        self.pages.itemSelectionChanged.connect(self._sync)
        self.pages.reordered.connect(lambda o: self._page_action(lambda: self.document.reorder(o), "ย้ายหน้าแล้ว"))
        self.pages.verticalScrollBar().valueChanged.connect(self._thumbs)
        self.pages.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pages.customContextMenuRequested.connect(self._page_menu)
        self._sync()
        if load_fonts:
            self._loader = FontLoader()
            self._loader.ready.connect(self._fonts_ready)
            cache = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "fonts.json"

            def work():
                fresh = Catalogue()
                try:
                    fresh.load_system(cache)
                except Exception:
                    traceback.print_exc()
                self._fresh = fresh.faces
                self._loader.ready.emit()
            threading.Thread(target=work, daemon=True).start()

    # -- building the window ---------------------------------------------

    def _welcome(self):
        w = QWidget()
        title = QLabel("แก้ไข PDF ภาษาไทย")
        title.setObjectName("title")
        text = QLabel("เปิดไฟล์เพื่อแก้ ลบ หรือเพิ่มข้อความ หรือรวมหลายไฟล์เป็นไฟล์เดียว\nลากไฟล์มาวางในหน้าต่างนี้ได้เลย")
        text.setAlignment(Qt.AlignmentFlag.AlignCenter)
        op, merge = QPushButton("เปิดไฟล์ PDF"), QPushButton("รวมไฟล์ PDF")
        op.setObjectName("main")
        op.clicked.connect(lambda: self.open())
        merge.clicked.connect(lambda: self.merge())
        blank = QPushButton("เริ่มจากหน้าเปล่า")
        blank.clicked.connect(self.new)
        row = QHBoxLayout()
        row.addStretch()
        for b in (op, merge, blank):
            b.setMinimumHeight(42)
            row.addWidget(b)
        row.addStretch()
        box = QVBoxLayout(w)
        box.addStretch(2)
        box.addWidget(title, 0, Qt.AlignmentFlag.AlignCenter)
        box.addSpacing(6)
        box.addWidget(text, 0, Qt.AlignmentFlag.AlignCenter)
        box.addSpacing(18)
        box.addLayout(row)
        box.addStretch(3)
        version = QLabel(f"เวอร์ชัน {LABEL}")
        version.setObjectName("version")
        box.addWidget(version, 0, Qt.AlignmentFlag.AlignCenter)
        box.addSpacing(10)
        return w

    def _action(self, name, text, slot, keys=None, tip=None, check=False):
        a = QAction(icon(name) if name else QIcon(), text, self)
        if keys:
            a.setShortcuts([QKeySequence(k) for k in ([keys] if isinstance(keys, (str, QKeySequence.StandardKey)) else keys)])
        shortcut = a.shortcut().toString()
        a.setToolTip((tip or text) + (f" ({shortcut})" if shortcut else ""))
        a.setCheckable(check)
        a.triggered.connect(lambda *_: slot())
        self.addAction(a)
        return a

    def _build_actions(self):
        A = self._action
        self.a_open = A("open", "เปิด", self.open, "Ctrl+O")
        self.a_save = A("save", "บันทึก", self.save, "Ctrl+S")
        self.a_save_as = A(None, "บันทึกเป็นไฟล์ใหม่…", self.save_as, "Ctrl+Shift+S")
        self.a_new = A(None, "เอกสารเปล่า", self.new, "Ctrl+N")
        self.a_merge = A("merge", "รวมไฟล์", self.merge, "Ctrl+M")
        self.a_undo = A("undo", "เลิกทำ", self.undo, "Ctrl+Z")
        self.a_redo = A("redo", "ทำซ้ำ", self.redo, ["Ctrl+Y", "Ctrl+Shift+Z"])
        self.a_select = A("select", "แก้ข้อความ", lambda: self.view.set_mode(SELECT), "F6",
                          "คลิกเพื่อเลือก ดับเบิลคลิกเพื่อแก้ ลากเพื่อย้าย", True)
        self.a_text = A("text", "เพิ่มข้อความ", lambda: self.view.set_mode(TEXT), "F7", "คลิกบนหน้าแล้วพิมพ์", True)
        self.a_erase = A("erase", "ลบพื้นที่", lambda: self.view.set_mode(ERASE), "F8",
                         "ลากกรอบเพื่อลบทุกอย่างในกรอบ ใช้กับไฟล์สแกนได้", True)
        self.a_delete = A("delete", "ลบข้อความ", self.view.delete_selection)
        group = QActionGroup(self)
        for a in (self.a_select, self.a_text, self.a_erase):
            group.addAction(a)
        self.a_select.setChecked(True)
        self.a_rotate = A("rotate", "หมุนหน้า", lambda: self._page_action(
            lambda: self.document.rotate_pages(self._chosen(), 90), "หมุนหน้าแล้ว"), "Ctrl+R")
        self.a_blank = A("blank", "แทรกหน้าเปล่า", lambda: self._page_action(
            lambda: self.document.insert_blank(self._chosen()[-1] + 1), "แทรกหน้าเปล่าแล้ว"))
        self.a_insert = A("insert", "แทรกไฟล์ PDF…", self.insert_file)
        self.a_extract = A("extract", "แยกหน้าเป็นไฟล์ใหม่…", self.extract)
        self.a_drop = A("delete", "ลบหน้า", self.delete_pages)
        self.a_in = A(None, "ขยาย", lambda: self.view.set_zoom(self.view.zoom * 1.2), ["Ctrl++", "Ctrl+="])
        self.a_out = A(None, "ย่อ", lambda: self.view.set_zoom(self.view.zoom / 1.2), "Ctrl+-")
        self.a_fit = A(None, "พอดีความกว้าง", self.view.fit_width, "Ctrl+0")

        bar = QToolBar("เครื่องมือ")
        bar.setMovable(False)
        bar.setIconSize(QSize(24, 24))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        bar.addAction(self.a_open)
        bar.addAction(self.a_save)
        save = bar.widgetForAction(self.a_save)
        save_menu = QMenu(save)
        save_menu.addActions([self.a_save, self.a_save_as, self.a_new])
        save.setMenu(save_menu)
        save.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        bar.addAction(self.a_merge)
        bar.addSeparator()
        bar.addActions([self.a_undo, self.a_redo])
        bar.addSeparator()
        bar.addActions([self.a_select, self.a_text, self.a_erase, self.a_delete])
        bar.addSeparator()
        page = QToolButton()
        page.setText("จัดการหน้า")
        page.setIcon(icon("blank"))
        page.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        page.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.page_menu = QMenu(page)
        self.page_menu.addActions([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop])
        page.setMenu(self.page_menu)
        bar.addWidget(page)
        self.page_button = page
        self.doc_actions = [self.a_save, self.a_save_as, self.a_select, self.a_text, self.a_erase, self.a_rotate,
                            self.a_blank, self.a_insert, self.a_extract, self.a_drop, self.a_in, self.a_out, self.a_fit]

    def _build_format_bar(self):
        self.addToolBarBreak()
        bar = QToolBar("รูปแบบ")
        bar.setObjectName("format")
        bar.setMovable(False)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        self.unit = QComboBox()
        self.unit.addItems(["เลือกทีละบรรทัด", "เลือกทั้งย่อหน้า"])
        self.unit.setToolTip("ทั้งย่อหน้า: ข้อความจะตัดบรรทัดใหม่ให้เองเมื่อแก้")
        self.unit.currentIndexChanged.connect(lambda i: self.view.set_paragraphs(i == 1))
        self.family = QComboBox()
        self.family.setMinimumWidth(210)
        self.family.setMaxVisibleItems(20)
        self.family.setAccessibleName("แบบอักษร")
        self.family.addItems(self.cat.families())
        self.family.setCurrentText("Sarabun")
        self.family.textActivated.connect(lambda t: self._style(family=t))
        self.size = QDoubleSpinBox()
        self.size.setRange(2, 400)
        self.size.setDecimals(1)
        self.size.setValue(16)
        self.size.setKeyboardTracking(False)
        self.size.setAccessibleName("ขนาดตัวอักษร")
        self.size.valueChanged.connect(lambda v: self._style(size=v))
        self.bold, self.italic, self.color = QToolButton(), QToolButton(), QToolButton()
        for b, t, tip, kw in ((self.bold, "B", "ตัวหนา", "bold"), (self.italic, "I", "ตัวเอียง", "italic")):
            b.setText(t)
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.setCheckable(True)
            f = QFont(b.font())
            f.setBold(kw == "bold")
            f.setItalic(kw == "italic")
            b.setFont(f)
            b.clicked.connect(lambda on, kw=kw: self._style(**{kw: on}))
        self.color.setText("สีตัวอักษร")
        self.color.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.color.clicked.connect(self._pick_color)
        self.done, self.drop = QPushButton("เสร็จ"), QPushButton("ยกเลิก")
        self.done.setObjectName("main")
        self.done.setToolTip("Ctrl+Enter หรือคลิกนอกกรอบ")
        self.drop.setToolTip("Esc")
        self.done.clicked.connect(self.view.commit)
        self.drop.clicked.connect(self.view.cancel)
        for w in (self.unit, self.family, self.size):
            w.setMinimumHeight(30)
        for w in (self.unit, self.family, self.size, self.bold, self.italic, self.color):
            bar.addWidget(w)
        self.done_action, self.drop_action = bar.addWidget(self.done), bar.addWidget(self.drop)
        for w in (self.bold, self.italic, self.color, self.done, self.drop):
            w.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.note = QLabel()
        bar.addWidget(self.note)
        self.format_bar = bar
        self._show_color((0, 0, 0))

    def _build_status(self):
        self.page_label, self.zoom_label = QLabel(), QLabel("100%")
        bar = self.statusBar()
        for a in (self.a_out, self.a_in, self.a_fit):
            b = QToolButton()
            b.setDefaultAction(a)
            bar.addPermanentWidget(b)
            if a is self.a_out:
                bar.addPermanentWidget(self.zoom_label)
        bar.addPermanentWidget(self.page_label)

    def _fonts_ready(self):
        self.cat.faces.clear()
        self.cat.faces.update(self._fresh)
        now = self.family.currentText()
        self.family.clear()
        self.family.addItems(self.cat.families())
        self.family.setCurrentText(now)
        if self.document and not self.view.editor:
            # Fonts found on this computer may now match the ones in the file.
            self.document._cache.clear()
            for p in self.view.pages:
                p.items = p.hover = None
            self.view.select(None)

    # -- keeping buttons and state in step -------------------------------

    def _sync(self, *_):
        v, doc = self.view, self.document
        for a in self.doc_actions:
            a.setEnabled(doc is not None)
        self.page_button.setEnabled(doc is not None)
        self.format_bar.setVisible(doc is not None)
        self.a_undo.setEnabled(bool(doc and (doc.can_undo or v.editor)))
        self.a_redo.setEnabled(bool(doc and doc.can_redo and not v.editor))
        self.a_delete.setEnabled(bool(v.selection and not v.editor))
        self.a_drop.setEnabled(bool(doc and doc.page_count > 1))
        self.done_action.setVisible(bool(v.editor))
        self.drop_action.setVisible(bool(v.editor))
        self.unit.setEnabled(v.mode == SELECT and not v.editor)
        style = missing = None
        if v.editor:
            style, missing = v.editor.style(), v.editor.item and v.editor.item.substituted
        elif v.selection:
            style, missing = v.selection[1].lines[0][0], v.selection[1].substituted
        elif v.mode == TEXT:
            style = v.new_style
        for w in (self.family, self.size, self.bold, self.italic, self.color):
            w.setEnabled(style is not None)
        if style:
            for w in (self.family, self.size):
                w.blockSignals(True)
            self.family.setCurrentText(style.family)
            if not self.size.hasFocus():
                self.size.setValue(style.size)
            for w in (self.family, self.size):
                w.blockSignals(False)
            self.bold.setChecked(style.bold)
            self.italic.setChecked(style.italic)
            self._show_color(style.color)
        if missing:
            names = ", ".join(n.split("+")[-1] for n in missing if not n.startswith("Type3"))
            self.note.setText(f"ไม่มีฟอนต์ {names or 'เดิม'} ในเครื่อง จะใช้ {style.family} แทน")
        elif doc and v.mode == SELECT and not v.selection and not v.editor and v.pages and not doc.has_text(v.current()):
            self.note.setText("หน้านี้ไม่มีข้อความให้แก้ ถ้าเป็นไฟล์สแกน ให้ใช้ ลบพื้นที่ แล้ว เพิ่มข้อความ")
        else:
            self.note.setText("")
        name = doc.path.name if doc and doc.path else "เอกสารใหม่" if doc else ""
        self.setWindowTitle(f"{name}{' *' if doc and doc.dirty else ''} - {NAME} {LABEL}" if name else f"{NAME} {LABEL}")
        if doc:
            self.page_label.setText(f"หน้า {v.current() + 1} / {doc.page_count}")

    def _show_color(self, rgb):
        pix = QPixmap(32, 32)
        pix.fill(QColor.fromRgbF(*rgb))
        self.color.setIcon(QIcon(pix))
        self._rgb = rgb

    def _style(self, **change):
        from dataclasses import replace
        v = self.view
        if v.editor:
            v.editor.apply(**change)
        elif v.selection:
            v.restyle_selection(**change)
        else:
            v.new_style = replace(v.new_style, **change)
        self._sync()

    def _pick_color(self):
        c = QColorDialog.getColor(QColor.fromRgbF(*self._rgb), self, "เลือกสีตัวอักษร")
        if c.isValid():
            self._style(color=(c.redF(), c.greenF(), c.blueF()))

    def _page_changed(self, n):
        self.page_label.setText(f"หน้า {n + 1} / {self.document.page_count}")
        if len(self.pages.selectedItems()) <= 1 and n < self.pages.count():
            self.pages.blockSignals(True)
            self.pages.setCurrentRow(n)
            self.pages.blockSignals(False)
        self._sync()

    def _edited(self, message):
        self.statusBar().showMessage(message, 4000)
        self._refresh_thumbs()
        self._sync()

    def _rebuild_pages(self, current=0):
        self.pages.blockSignals(True)
        self.pages.clear()
        for n in range(self.document.page_count):
            item = QListWidgetItem(str(n + 1))
            item.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            item.setSizeHint(QSize(150, 188))
            self.pages.addItem(item)
        self.pages.setCurrentRow(min(current, self.document.page_count - 1))
        self.pages.blockSignals(False)
        self._refresh_thumbs()

    def _refresh_thumbs(self):
        for i in range(self.pages.count()):
            self.pages.item(i).setData(Qt.ItemDataRole.UserRole, None)
        self._thumbs()

    def _thumbs(self, *_):
        """Draw only the thumbnails in sight."""
        if not self.document:
            return
        top = self.pages.verticalScrollBar().value() // self.pages.gridSize().height()
        rows = self.pages.viewport().height() // self.pages.gridSize().height() + 2
        for n in range(max(0, top), min(self.pages.count(), top + rows)):
            item = self.pages.item(n)
            if item.data(Qt.ItemDataRole.UserRole):
                continue
            from PySide6.QtGui import QTransform
            w, h, rotation = self.document.geometry(n)
            shown = (h, w) if rotation in (90, 270) else (w, h)
            scale = min(120 / shown[0], 150 / shown[1]) * self.devicePixelRatioF()
            pw, ph, stride, data = self.document.render(n, scale)
            image = QImage(data, pw, ph, stride, QImage.Format.Format_RGB888).transformed(QTransform().rotate(rotation))
            pix = QPixmap.fromImage(image)
            pix.setDevicePixelRatio(self.devicePixelRatioF())
            picture = QIcon(pix)
            picture.addPixmap(pix, QIcon.Mode.Selected)  # no blue tint when selected
            item.setIcon(picture)
            item.setData(Qt.ItemDataRole.UserRole, True)

    # -- files -----------------------------------------------------------

    def _leave(self) -> bool:
        """Ask about unsaved work. False means stay."""
        self.view.commit()
        if not self.document or not self.document.dirty:
            return True
        box = QMessageBox(QMessageBox.Icon.Question, NAME, "บันทึกการแก้ไขก่อนหรือไม่", parent=self)
        yes = box.addButton("บันทึก", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("ไม่บันทึก", QMessageBox.ButtonRole.DestructiveRole)
        stay = box.addButton("ยกเลิก", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(yes)
        box.exec()
        if box.clickedButton() is yes:
            return self.save()
        return box.clickedButton() is not stay

    def open(self, path=None):
        if not self._leave():
            return
        path = path or QFileDialog.getOpenFileName(self, "เปิดไฟล์", last_folder(), OPEN_FILTER)[0]
        if path:
            self.load(path)

    def load(self, path):
        try:
            ok, password = ask_password(self, path)
            if not ok:
                return
            document = Document(self.cat, path, password)
        except NotAllowed:
            QMessageBox.warning(self, NAME, "เจ้าของไฟล์นี้ไม่อนุญาตให้แก้ไข\nถ้ามีรหัสผ่านของเจ้าของไฟล์ ให้ปลดล็อกไฟล์ก่อนแล้วเปิดใหม่")
            return
        except Exception as error:
            show_error(self, "เปิดไฟล์นี้ไม่ได้ ไฟล์อาจเสียหายหรือไม่ใช่ PDF", error)
            return
        remember_folder(path)
        self._use(document)
        if password:
            QMessageBox.information(self, NAME, "ไฟล์นี้มีรหัสผ่าน เมื่อบันทึกแล้ว ไฟล์ที่บันทึกจะไม่มีรหัสผ่าน")

    def new(self):
        if self._leave():
            self._use(Document(self.cat))
            self.a_text.trigger()

    def _use(self, document):
        self.document = document
        self.stack.setCurrentIndex(1)
        self.a_select.trigger()
        self.view.zoom = 1.0
        self.view.show_document(document)
        self._rebuild_pages()
        self._sync()
        QApplication.processEvents()
        self.view.set_zoom(1.25)
        if self.view.sceneRect().width() * 1.25 * 96 / 72 > self.view.viewport().width():
            self.view.fit_width()
        self.view.go_to(0)

    def save(self) -> bool:
        self.view.commit()
        if not self.document.path:
            return self.save_as()
        return self._save_to(self.document.path)

    def save_as(self) -> bool:
        self.view.commit()
        start = self.document.path or Path(last_folder()) / "เอกสารใหม่.pdf"
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกเป็นไฟล์ใหม่", str(start), "ไฟล์ PDF (*.pdf)")
        return bool(path) and self._save_to(path)

    def _save_to(self, path):
        try:
            self.document.save(path)
        except Exception as error:
            show_error(self, "บันทึกไม่สำเร็จ ไฟล์เดิมไม่ถูกเปลี่ยน", error)
            return False
        remember_folder(path)
        self.statusBar().showMessage(f"บันทึกแล้ว: {path}", 6000)
        self._sync()
        return True

    def merge(self, paths=()):
        if not paths and self.document and self.document.path and not self.document.dirty:
            paths = [str(self.document.path)]
        dialog = MergeDialog(self, paths)
        if dialog.exec() == QDialog.DialogCode.Accepted and self._leave():
            self.load(dialog.target)
            self.statusBar().showMessage(f"รวมไฟล์แล้ว: {dialog.target}", 8000)

    def _dropped(self, paths):
        good = [p for p in paths if p.lower().endswith((".pdf", *pdf.IMAGE_TYPES))]
        if len(good) == 1:
            self.open(good[0])
        elif good:
            self.merge(good)

    def dragEnterEvent(self, event):
        self.view.dragEnterEvent(event)

    def dropEvent(self, event):
        self.view.dropEvent(event)

    # -- pages and undo --------------------------------------------------

    def _chosen(self):
        return self.pages.selected() or [self.view.current()]

    def _page_action(self, action, message):
        self.view.commit()
        where = self._chosen()[0]
        try:
            action()
        except Exception as error:
            show_error(self, "ทำรายการนี้ไม่สำเร็จ", error)
        self.view.show_document(self.document, True)
        self._rebuild_pages(where)
        self.statusBar().showMessage(message, 4000)
        self._sync()

    def _page_menu(self, pos):
        if self.document:
            self.page_menu.exec(self.pages.mapToGlobal(pos))

    def delete_pages(self):
        chosen = self._chosen()
        if len(chosen) >= self.document.page_count:
            QMessageBox.information(self, NAME, "ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า")
            return
        self._page_action(lambda: self.document.delete_pages(chosen), f"ลบ {len(chosen)} หน้าแล้ว กด Ctrl+Z เพื่อเอาคืน")

    def insert_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "เลือกไฟล์ที่จะแทรก", last_folder(), OPEN_FILTER)
        if not path:
            return
        try:
            ok, password = ask_password(self, path)
        except Exception as error:
            show_error(self, "เปิดไฟล์นี้ไม่ได้", error)
            return
        if ok:
            at = self._chosen()[-1] + 1
            self._page_action(lambda: self.document.insert_file(path, at, password), "แทรกไฟล์แล้ว")

    def extract(self):
        self.view.commit()
        chosen = self._chosen()
        path, _ = QFileDialog.getSaveFileName(self, f"แยก {len(chosen)} หน้าเป็นไฟล์ใหม่",
                                              str(Path(last_folder()) / "หน้าที่แยก.pdf"), "ไฟล์ PDF (*.pdf)")
        if path:
            try:
                self.document.extract_pages(chosen, path)
                self.statusBar().showMessage(f"แยกหน้าแล้ว: {path}", 6000)
            except Exception as error:
                show_error(self, "แยกหน้าไม่สำเร็จ", error)

    def _time_travel(self, step):
        step()
        self.view.show_document(self.document, True)
        if self.pages.count() != self.document.page_count:
            self._rebuild_pages(self.view.current())
        self._refresh_thumbs()
        self._sync()

    def undo(self):
        if self.view.editor:
            self.view.editor.document().undo()
        elif self.document and self.document.can_undo:
            self._time_travel(self.document.undo)

    def redo(self):
        if self.view.editor:
            self.view.editor.document().redo()
        elif self.document and self.document.can_redo:
            self._time_travel(self.document.redo)

    def closeEvent(self, event):
        event.accept() if self._leave() else event.ignore()


def main(argv=None):
    argv = sys.argv if argv is None else argv
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PDFThai.Editor")
    QApplication.setOrganizationName("PDFThai")
    QApplication.setApplicationName("PDFThai")
    app = QApplication(argv)
    app.setStyle("Fusion")
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)  # the page and the window are always light
    for f in BUNDLED.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    app.setStyleSheet(STYLE)
    picture = Path(__file__).resolve().parent.parent / "data" / "icon.png"
    app.setWindowIcon(QIcon(str(picture)))
    window = MainWindow(Catalogue())

    def crash(kind, error, trace):
        text = "".join(traceback.format_exception(kind, error, trace))
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation))
        try:
            folder.mkdir(parents=True, exist_ok=True)
            with open(folder / "error.log", "a", encoding="utf-8") as log:
                log.write(text + "\n")
        except OSError:
            pass
        show_error(window, "เกิดข้อผิดพลาดที่ไม่คาดคิด งานที่เปิดอยู่ยังอยู่ ลองบันทึกเป็นไฟล์ใหม่ไว้ก่อน", error)
    sys.excepthook = crash
    window.show()
    if len(argv) > 1 and os.path.exists(argv[1]):
        window.load(argv[1])
    return app.exec()
