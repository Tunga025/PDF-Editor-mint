"""Main window, merge dialog and program start."""
import json
import os
import sys
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QLocale, QObject, QSettings, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QDesktopServices, QFont, QFontDatabase, QIcon, QImage, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QListView, QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QProgressDialog, QPushButton, QSpinBox, QSplitter, QStackedWidget, QTableWidget,
                               QTableWidgetItem, QTabWidget, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import LABEL
from . import document as pdf
from . import printing, theme, watermark
from .document import Document, NotAllowed, PasswordNeeded
from .fonts import BUNDLED, Catalogue
from .icons import icon
from .thaiqt import ThaiTranslator
from .watermarkdialog import WatermarkDialog
from .view import ERASE, READ, SELECT, TEXT, PdfView

NAME = "PDF ไทย"
NATIVE = QKeySequence.SequenceFormat.NativeText if sys.platform == "darwin" else QKeySequence.SequenceFormat.PortableText
OPEN_FILTER = "ไฟล์ PDF และรูปภาพ (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff *.webp);;ไฟล์ PDF (*.pdf)"

MAC = sys.platform == "darwin"

MAKER = "Nuttachat Kumnerdpetch"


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
        box.setContentsMargins(18, 18, 18, 18)
        box.setSpacing(12)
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
                pdf.open_source(path, password).close()
            except NotAllowed:
                QMessageBox.warning(self, NAME, f"เจ้าของไฟล์นี้ไม่อนุญาตให้นำหน้าไปรวมกับไฟล์อื่น\n{path}")
                continue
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
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setAccessibleName("รายการหน้า")

    def selected(self):
        return sorted(self.row(i) for i in self.selectedItems())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.setViewportMargins(max(0, (self.width() - 172) // 2), 0, 0, 0)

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


def recent_files():
    """[[path, page], ...], the latest first."""
    try:
        rows = json.loads(QSettings().value("recent", "[]"))
        return [[str(p), int(n)] for p, n in rows]
    except (TypeError, ValueError):
        return []


def remember_file(path, page):
    path = str(Path(path).resolve())
    rows = [[path, page]] + [r for r in recent_files() if r[0] != path]
    QSettings().setValue("recent", json.dumps(rows[:50]))


class FindBar(QWidget):
    """Search box above the pages."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("findbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.box = QLineEdit()
        self.box.setPlaceholderText("ค้นหาในเอกสาร")
        self.box.setAccessibleName("คำที่ค้นหา")
        self.box.setClearButtonEnabled(True)
        self.box.setMinimumHeight(30)
        self.box.setMaximumWidth(340)
        self.count = QLabel()
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.addWidget(self.box, 1)
        for name, tip, step in (("up", "ก่อนหน้า (Shift+F3)", -1), ("down", "ถัดไป (F3)", 1)):
            b = QToolButton()
            b.setIcon(icon(name))
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.clicked.connect(lambda _, s=step: view.step_hit(s))
            row.addWidget(b)
        row.addWidget(self.count)
        row.addStretch(1)
        close = QToolButton()
        close.setIcon(icon("close"))
        close.setToolTip("ปิดการค้นหา (Esc)")
        close.setAccessibleName("ปิดการค้นหา")
        close.clicked.connect(self.leave)
        row.addWidget(close)
        self._wait = QTimer(self, singleShot=True, interval=250)
        self._wait.timeout.connect(self._start)
        self.box.textChanged.connect(lambda: self._wait.start())
        self.box.installEventFilter(self)
        view.searchChanged.connect(self._show_count)
        self.hide()

    def enter(self):
        chosen = self.view.chosen_text()
        self.show()
        if chosen and "\n" not in chosen and len(chosen) < 80:
            self.box.setText(chosen)
        elif self.box.text():
            self._start()
        self.box.setFocus()
        self.box.selectAll()

    def leave(self):
        self._wait.stop()
        self.hide()
        self.view.search("")
        self.view.setFocus()

    def _start(self):
        self._wait.stop()
        self.view.search(self.box.text())

    def _show_count(self, busy):
        v = self.view
        if v.hits:
            place = f"{v.hit + 1} / " if v.hit >= 0 else ""
            self.count.setText(f"{place}{len(v.hits)}{' กำลังค้นหา…' if busy else ''}")
        else:
            self.count.setText("กำลังค้นหา…" if busy else "ไม่พบ" if self.box.text().strip() else "")

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self.leave()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._wait.isActive():
                    self._start()
                else:
                    self.view.step_hit(-1 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
                return True
        return super().eventFilter(watched, event)


class FontLoader(QObject):
    ready = Signal()


class MainWindow(QMainWindow):
    def __init__(self, catalogue, load_fonts=True):
        super().__init__()
        self.cat, self.document = catalogue, None
        self.resize(1240, 820)
        self.view = PdfView(catalogue)
        self.pages = PageList()
        self.contents = QTreeWidget()
        self.contents.setObjectName("contents")
        self.contents.setHeaderHidden(True)
        self.side = QTabWidget()
        self.side.setObjectName("side")
        self.side.setMinimumWidth(190)
        self.side.setMaximumWidth(420)
        self.side.setDocumentMode(True)
        self.side.tabBar().setDrawBase(False)
        self.side.addTab(self.pages, "หน้า")
        self.side.addTab(self.contents, "สารบัญ")
        self.find = FindBar(self.view)
        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.find)
        column.addWidget(self.view)
        split = QSplitter()
        split.addWidget(self.side)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setCollapsible(1, False)
        split.setHandleWidth(1)
        split.setSizes([190, 1050])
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
        v.linkClicked.connect(lambda uri: QDesktopServices.openUrl(QUrl(uri)))
        v.copyWanted.connect(self.copy)
        v.modeWanted.connect(lambda m: self.a_select.trigger())
        v.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        v.customContextMenuRequested.connect(self._view_menu)
        self.contents.itemClicked.connect(lambda i, _: v.go_to(i.data(0, Qt.ItemDataRole.UserRole)))
        self.contents.itemActivated.connect(lambda i, _: v.go_to(i.data(0, Qt.ItemDataRole.UserRole)))
        self.pages.itemClicked.connect(lambda i: v.go_to(self.pages.row(i)))
        self.pages.itemSelectionChanged.connect(self._sync)
        self.pages.reordered.connect(lambda o: self._page_action(lambda: self.document.reorder(o), "ย้ายหน้าแล้ว"))
        self.pages.verticalScrollBar().valueChanged.connect(self._thumbs)
        self.pages.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pages.customContextMenuRequested.connect(self._page_menu)
        self._sync()
        self.stack.setFocus()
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
        def label(text, name, wrap=False):
            made = QLabel(text)
            made.setObjectName(name)
            made.setWordWrap(wrap)
            return made

        cover = QWidget()
        cover.setObjectName("cover")
        cover.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        cover.setFixedWidth(370)
        left = QVBoxLayout(cover)
        left.setContentsMargins(38, 44, 30, 30)
        left.addWidget(label(NAME, "title"))
        left.addWidget(label("อ่าน แก้ไข พิมพ์ และรวมไฟล์ PDF\nได้ในโปรแกรมเดียว", "lead"))
        left.addStretch()
        left.addWidget(label("จัดทำโดย", "small"))
        sign = label(MAKER.replace(" ", "  "), "signature")  # the script letters need a wider gap
        sign.setAccessibleName(f"จัดทำโดย {MAKER}")
        left.addWidget(sign)
        left.addSpacing(12)
        left.addWidget(label(f"เวอร์ชัน {LABEL}", "small"))

        op, merge = QPushButton("เปิดไฟล์ PDF"), QPushButton(icon("merge"), "รวมไฟล์ PDF")
        blank = QPushButton(icon("blank"), "เริ่มจากหน้าเปล่า")
        op.setObjectName("main")
        op.clicked.connect(lambda: self.open())
        merge.clicked.connect(lambda: self.merge())
        blank.clicked.connect(self.new)
        for b in (op, merge, blank):
            b.setMinimumHeight(42)
            b.setIconSize(QSize(20, 20))
        drop = QFrame()
        drop.setObjectName("drop")
        inside = QVBoxLayout(drop)
        inside.setContentsMargins(24, 34, 24, 30)
        inside.setSpacing(12)
        op.setMinimumWidth(200)
        inside.addWidget(op, 0, Qt.AlignmentFlag.AlignCenter)
        inside.addWidget(label("หรือลากไฟล์มาวางที่นี่", "quiet"), 0, Qt.AlignmentFlag.AlignCenter)
        others = QHBoxLayout()
        others.setSpacing(12)
        others.addWidget(merge, 1)
        others.addWidget(blank, 1)

        body = QWidget()
        body.setMaximumWidth(620)
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(12)
        column.addStretch(2)
        column.addWidget(drop)
        column.addLayout(others)
        recent = [r for r in recent_files() if os.path.exists(r[0])][:5]
        if recent:
            column.addSpacing(16)
            column.addWidget(label("ไฟล์ล่าสุด", "heading"))
            rows = QVBoxLayout()
            rows.setSpacing(0)
            for path, _ in recent:
                b = QPushButton(icon("file"), "")
                b.setObjectName("row")
                b.setIconSize(QSize(20, 20))
                b.setToolTip(path)
                b.setText(b.fontMetrics().elidedText(Path(path).name, Qt.TextElideMode.ElideMiddle, 520).replace("&", "&&"))
                b.clicked.connect(lambda _, p=path: self.open(p))
                rows.addWidget(b)
            column.addLayout(rows)
        column.addStretch(3)

        start = QWidget()
        start.setObjectName("start")
        start.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        right = QHBoxLayout(start)
        right.setContentsMargins(44, 20, 44, 20)
        right.addStretch(1)
        right.addWidget(body, 20)
        right.addStretch(1)
        whole = QWidget()
        row = QHBoxLayout(whole)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(cover)
        row.addWidget(start, 1)
        return whole

    def _action(self, name, text, slot, keys=None, tip=None, check=False):
        a = QAction(icon(name) if name else QIcon(), text, self)
        if keys:
            a.setShortcuts([QKeySequence(k) for k in ([keys] if isinstance(keys, (str, QKeySequence.StandardKey)) else keys)])
        shortcut = a.shortcut().toString(NATIVE)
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
        self.a_merge = A("merge", "รวมไฟล์", self.merge, "Ctrl+Shift+M" if MAC else "Ctrl+M")  # Cmd+M minimises
        self.a_undo = A("undo", "เลิกทำ", self.undo, "Ctrl+Z")
        self.a_redo = A("redo", "ทำซ้ำ", self.redo, ["Ctrl+Y", "Ctrl+Shift+Z"])
        self.a_print = A("print", "พิมพ์", self.print, "Ctrl+P")
        self.a_find = A("find", "ค้นหา", self.find.enter, "Ctrl+F")
        self.a_next = A(None, "ผลถัดไป", lambda: self.view.step_hit(1), "Ctrl+G" if MAC else "F3")
        self.a_prev = A(None, "ผลก่อนหน้า", lambda: self.view.step_hit(-1), "Ctrl+Shift+G" if MAC else "Shift+F3")
        self.a_full = A("full", "เต็มจอ", self.full_screen, "Meta+Ctrl+F" if MAC else "F11")
        self.a_default = A(None, "ตั้งเป็นโปรแกรมเปิด PDF หลัก…", self.default_program)
        self.a_read = A("read", "อ่าน", lambda: self._set_mode(READ), "Ctrl+1" if MAC else "F5",
                        "ลากเพื่อเลือกข้อความ คลิกลิงก์ คลิกขวาเพื่อแก้", True)
        self.a_select = A("select", "แก้ข้อความ", lambda: self._set_mode(SELECT), "Ctrl+2" if MAC else "F6",
                          "คลิกเพื่อเลือก ดับเบิลคลิกเพื่อแก้ ลากเพื่อย้าย", True)
        self.a_text = A("text", "เพิ่มข้อความ", lambda: self._set_mode(TEXT), "Ctrl+3" if MAC else "F7", "คลิกบนหน้าแล้วพิมพ์", True)
        self.a_erase = A("erase", "ลบพื้นที่", lambda: self._set_mode(ERASE), "Ctrl+4" if MAC else "F8",
                         "ลากกรอบเพื่อลบทุกอย่างในกรอบ ใช้กับไฟล์สแกนได้", True)
        self.a_delete = A("delete", "ลบข้อความ", self.view.delete_selection)
        group = QActionGroup(self)
        for a in (self.a_read, self.a_select, self.a_text, self.a_erase):
            group.addAction(a)
        self.a_read.setChecked(True)
        self.a_rotate = A("rotate", "หมุนหน้า", lambda: self._page_action(
            lambda: self.document.rotate_pages(self._chosen(), 90), "หมุนหน้าแล้ว"), "Ctrl+R")
        self.a_blank = A("blank", "แทรกหน้าเปล่า", lambda: self._page_action(
            lambda: self.document.insert_blank(self._chosen()[-1] + 1), "แทรกหน้าเปล่าแล้ว"))
        self.a_insert = A("insert", "แทรกไฟล์ PDF…", self.insert_file)
        self.a_extract = A("extract", "แยกหน้าเป็นไฟล์ใหม่…", self.extract)
        self.a_mark = A("watermark", "ลบลายน้ำ…", self.remove_watermarks)
        self.a_drop = A("delete", "ลบหน้า", self.delete_pages)
        self.a_in = A("plus", "ขยาย", lambda: self.view.set_zoom(self.view.zoom * 1.2), ["Ctrl++", "Ctrl+="])
        self.a_out = A("minus", "ย่อ", lambda: self.view.set_zoom(self.view.zoom / 1.2), "Ctrl+-")
        self.a_fit = A("wide", "พอดีความกว้าง", self.view.fit_width, "Ctrl+0")
        self.a_fit_page = A("whole", "พอดีหน้า", self.view.fit_page, "Ctrl+9")

        bar = QToolBar("เครื่องมือ")
        bar.setMovable(False)
        bar.setIconSize(QSize(22, 22))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        bar.addAction(self.a_open)
        opener = bar.widgetForAction(self.a_open)
        self.open_menu = QMenu(opener)
        self.open_menu.aboutToShow.connect(self._fill_open_menu)
        opener.setMenu(self.open_menu)
        opener.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        bar.addAction(self.a_save)
        save = bar.widgetForAction(self.a_save)
        save_menu = QMenu(save)
        save_menu.addActions([self.a_save, self.a_save_as, self.a_new])
        save.setMenu(save_menu)
        save.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        bar.addActions([self.a_print, self.a_find, self.a_merge])
        bar.addSeparator()
        modes = QWidget()
        modes.setObjectName("modes")
        modes.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        inside = QHBoxLayout(modes)
        inside.setContentsMargins(4, 4, 4, 4)
        inside.setSpacing(2)
        for a in (self.a_read, self.a_select, self.a_text, self.a_erase):
            b = QToolButton()
            b.setDefaultAction(a)
            b.setIconSize(QSize(22, 22))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            inside.addWidget(b)
        bar.addWidget(modes)
        bar.addSeparator()
        bar.addActions([self.a_undo, self.a_redo])
        bar.addSeparator()
        page = QToolButton()
        page.setText("จัดการหน้า")
        page.setIcon(icon("pages"))
        page.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        page.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.page_menu = QMenu(page)
        self.page_menu.addActions([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop])
        self.page_menu.addSeparator()
        self.page_menu.addAction(self.a_mark)
        page.setMenu(self.page_menu)
        bar.addWidget(page)
        self.page_button = page
        self.tool_bar = bar
        self.edit_actions = [self.a_save, self.a_save_as, self.a_select, self.a_text, self.a_erase, self.a_rotate,
                             self.a_blank, self.a_insert, self.a_extract, self.a_drop, self.a_mark]
        self.doc_actions = [*self.edit_actions, self.a_read, self.a_print, self.a_find, self.a_next, self.a_prev,
                            self.a_full, self.a_in, self.a_out, self.a_fit, self.a_fit_page]
        if MAC:
            self._build_menu_bar()

    def _build_menu_bar(self):
        """A Mac keeps the menus at the top of the screen, whatever the window shows."""
        close = self._action(None, "ปิดหน้าต่าง", self.close, "Ctrl+W")
        for title, groups in (
                ("ไฟล์", ([self.a_open, self.a_new, self.a_merge], [self.a_save, self.a_save_as], [self.a_print],
                          [self.a_default], [close])),
                ("แก้ไข", ([self.a_undo, self.a_redo], [self.a_find, self.a_next, self.a_prev],
                          [self.a_read, self.a_select, self.a_text, self.a_erase])),
                ("มุมมอง", ([self.a_in, self.a_out, self.a_fit, self.a_fit_page], [self.a_full])),
                ("หน้า", ([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop],))):
            menu = self.menuBar().addMenu(title)
            for n, actions in enumerate(groups):
                if n:
                    menu.addSeparator()
                menu.addActions(actions)
        for a in self.findChildren(QAction):  # keep Qt from moving items by guessing from their names
            a.setMenuRole(QAction.MenuRole.NoRole)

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
        self.done.setToolTip(f"{'⌘↩' if MAC else 'Ctrl+Enter'} หรือคลิกนอกกรอบ")
        self.drop.setToolTip("Esc")
        self.done.clicked.connect(self.view.commit)
        self.drop.clicked.connect(self.view.cancel)
        for w in (self.unit, self.family, self.size):
            w.setMinimumHeight(30)
        for w in (self.unit, self.family, self.size, self.bold, self.italic, self.color):
            bar.addWidget(w)
        bar.addAction(self.a_delete)
        bar.widgetForAction(self.a_delete).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.done_action, self.drop_action = bar.addWidget(self.done), bar.addWidget(self.drop)
        for w in (self.bold, self.italic, self.color, self.done, self.drop):
            w.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.format_bar = bar
        self._show_color((0, 0, 0))

    def _build_status(self):
        self.page_label, self.zoom_label = QLabel(), QLabel("100%")
        self.page_box = QSpinBox()
        self.page_box.setMinimum(1)
        self.page_box.setKeyboardTracking(False)
        self.page_box.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.page_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_box.setMinimumWidth(48)
        self.page_box.setAccessibleName("ไปหน้า")
        self.page_box.setToolTip("พิมพ์เลขหน้าแล้วกด Enter")
        self.page_box.valueChanged.connect(lambda n: self.view.go_to(n - 1))
        bar = self.statusBar()
        self.credit = QLabel(f"จัดทำโดย {MAKER}")
        self.credit.setObjectName("credit")
        self.note = QLabel()
        self.note.setObjectName("note")
        self.note.setContentsMargins(8, 0, 0, 0)
        bar.addWidget(self.credit)
        bar.addWidget(self.note)
        bar.messageChanged.connect(self._show_left)
        for a in (self.a_out, self.a_in, self.a_fit, self.a_fit_page, self.a_full):
            b = QToolButton()
            b.setDefaultAction(a)
            b.setIconSize(QSize(18, 18))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            bar.addPermanentWidget(b)
            if a is self.a_out:
                bar.addPermanentWidget(self.zoom_label)
        self.page_word = QLabel("หน้า")
        for w in (self.page_word, self.page_box, self.page_label):
            bar.addPermanentWidget(w)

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
        if doc and not doc.can_edit:
            for a in self.edit_actions:
                a.setEnabled(False)
        self.a_print.setEnabled(bool(doc and doc.can_print))
        for w in (self.tool_bar, self.statusBar()):  # the first screen has its own buttons
            w.setVisible(doc is not None and not self.isFullScreen())
        self.page_button.setEnabled(bool(doc and doc.can_edit))
        self.format_bar.setVisible(bool(doc and v.mode != READ and not self.isFullScreen()))
        for w in (self.page_word, self.page_box, self.page_label):
            w.setVisible(doc is not None)
        self.a_undo.setEnabled(bool(doc and (doc.can_undo or v.editor)))
        self.a_redo.setEnabled(bool(doc and doc.can_redo and not v.editor))
        self.a_delete.setEnabled(bool(v.selection and not v.editor))
        self.a_drop.setEnabled(bool(doc and doc.can_edit and doc.page_count > 1))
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
        if v.selection and v.selection[1].hidden:
            self.note.setText("ข้อความจากไฟล์สแกน เมื่อแก้ โปรแกรมจะลบภาพเดิมตรงนี้แล้วพิมพ์ใหม่")
        elif missing:
            names = ", ".join(n.split("+")[-1] for n in missing if not n.startswith("Type3"))
            self.note.setText(f"ไม่มีฟอนต์ {names or 'เดิม'} ในเครื่อง จะใช้ {style.family} แทน")
        elif doc and v.mode == SELECT and not v.selection and not v.editor and v.pages and not doc.has_text(v.current()):
            self.note.setText("หน้านี้ไม่มีข้อความให้แก้ ถ้าเป็นไฟล์สแกน ให้ใช้ ลบพื้นที่ แล้ว เพิ่มข้อความ")
        else:
            self.note.setText("")
        self._show_left()
        name = doc.path.name if doc and doc.path else "เอกสารใหม่" if doc else ""
        self.setWindowTitle(f"{name}{' *' if doc and doc.dirty else ''} - {NAME} {LABEL}" if name else f"{NAME} {LABEL}")
        if doc:
            self._show_page(v.current())

    def _show_left(self, *_):
        """A passing message, the note or the credit: one of them at a time."""
        free = not self.statusBar().currentMessage()
        self.note.setVisible(free and bool(self.note.text()))
        self.credit.setVisible(free and not self.note.text())

    def _show_color(self, rgb):
        pix = QPixmap(32, 32)
        pix.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#c3c8da"))
        painter.setBrush(QColor.fromRgbF(*rgb))
        painter.drawEllipse(3, 3, 26, 26)
        painter.end()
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

    def _show_page(self, n):
        self.page_box.blockSignals(True)
        self.page_box.setMaximum(self.document.page_count)
        if not self.page_box.hasFocus() or self.page_box.value() != n + 1:
            self.page_box.setValue(n + 1)
        self.page_box.blockSignals(False)
        self.page_label.setText(f"/ {self.document.page_count}")

    def _page_changed(self, n):
        self._show_page(n)
        if len(self.pages.selectedItems()) <= 1 and n < self.pages.count():
            self.pages.blockSignals(True)
            self.pages.setCurrentRow(n)
            self.pages.blockSignals(False)
        self._sync()

    def _set_mode(self, mode):
        self.view.set_mode(mode)
        self._sync()

    def _edited(self, message):
        self.statusBar().showMessage(message, 4000 if len(message) < 40 else 12000)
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
        for n in range(max(0, top), min(self.pages.count(), self.document.page_count, top + rows)):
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
        except Exception as error:
            show_error(self, "เปิดไฟล์นี้ไม่ได้ ไฟล์อาจเสียหายหรือไม่ใช่ PDF", error)
            return
        remember_folder(path)
        self._keep_place()
        full = str(Path(path).resolve())
        place = next((n for p, n in recent_files() if p == full), 0)
        self._use(document)
        self.view.go_to(min(place, document.page_count - 1))
        remember_file(path, place)
        if not document.can_edit:
            self.statusBar().showMessage("เจ้าของไฟล์นี้ไม่อนุญาตให้แก้ไข เปิดอ่านได้อย่างเดียว", 10000)
        elif password:
            QMessageBox.information(self, NAME, "ไฟล์นี้มีรหัสผ่าน เมื่อบันทึกแล้ว ไฟล์ที่บันทึกจะไม่มีรหัสผ่าน")

    def new(self):
        if self._leave():
            self._keep_place()
            self._use(Document(self.cat))
            self.a_text.trigger()

    def _use(self, document):
        self.document = document
        self.stack.setCurrentIndex(1)
        self.find.leave()
        self.a_read.trigger()
        self.view.zoom = 1.0
        self.pages.clear()  # the old file's pages, before the new file is shown
        self.view.show_document(document)
        self._fill_contents()
        self._rebuild_pages()
        self._sync()
        QApplication.processEvents()
        self.view.setFocus()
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
        other = [Path(p).name for p in paths if p not in good]
        if other:
            QMessageBox.information(self, NAME, "เปิดได้เฉพาะไฟล์ PDF และรูปภาพ ไฟล์เหล่านี้เปิดไม่ได้\n" + "\n".join(other[:8]))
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
            message = ""
            show_error(self, "ทำรายการนี้ไม่สำเร็จ", error)
        self.view.show_document(self.document, True)
        self._rebuild_pages(where)
        self.statusBar().showMessage(message, 4000)
        self._sync()

    def _page_menu(self, pos):
        if self.document and self.document.can_edit:
            self.page_menu.exec(self.pages.mapToGlobal(pos))

    def delete_pages(self):
        chosen = self._chosen()
        if len(chosen) >= self.document.page_count:
            QMessageBox.information(self, NAME, "ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า")
            return
        self._page_action(lambda: self.document.delete_pages(chosen), f"ลบ {len(chosen)} หน้าแล้ว กด {self.a_undo.shortcut().toString(NATIVE)} เพื่อเอาคืน")

    def remove_watermarks(self):
        self.view.commit()
        doc = self.document
        box = QProgressDialog("กำลังหาลายน้ำ…", "ยกเลิก", 0, doc.page_count, self)
        box.setWindowTitle(NAME)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setMinimumDuration(500)
        box.setAutoReset(False)
        box.setAutoClose(False)
        stopped = False

        def progress(done):
            nonlocal stopped
            box.setValue(done)
            stopped = box.wasCanceled()
            return not stopped
        try:
            marks = watermark.find(doc, progress)
        except Exception as error:
            show_error(self, "หาลายน้ำไม่สำเร็จ", error)
            return
        finally:
            box.close()
        if stopped:
            return
        here = self.view.current()
        if not marks:
            QMessageBox.information(self, NAME, (
                "หน้านี้เป็นภาพสแกน ถ้ามีลายน้ำ ลายน้ำเป็นภาพเดียวกับเนื้อหา จึงแยกออกมาลบไม่ได้\n"
                "ใช้ ลบพื้นที่ กับส่วนที่ไม่ทับข้อความได้") if watermark.is_scan(doc, here) else (
                "ไม่พบลายน้ำที่แยกออกจากเนื้อหาได้\n"
                "ถ้ายังเห็นอยู่ ลองคลิกเลือกในโหมด แก้ข้อความ แล้วกด Delete หรือใช้ ลบพื้นที่"))
            return
        dialog = WatermarkDialog(self, doc, marks, here)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            chosen, pages = dialog.chosen(), dialog.pages()
            self._page_action(lambda: doc.remove_watermarks(chosen, pages),
                              f"ลบลายน้ำแล้ว {len(pages)} หน้า กด Ctrl+Z เพื่อเอาคืน")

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
        if self._leave():
            self._keep_place()
            event.accept()
        else:
            event.ignore()

    # -- reading ---------------------------------------------------------

    def _keep_place(self):
        if self.document and self.document.path:
            remember_file(self.document.path, self.view.current())

    def _fill_contents(self):
        self.contents.clear()
        parents = {}
        for level, title, page in self.document.contents():
            above = next((parents[n] for n in range(level - 1, 0, -1) if n in parents), None)
            item = QTreeWidgetItem(above or self.contents, [title.strip() or "-"])
            item.setData(0, Qt.ItemDataRole.UserRole, page)
            item.setToolTip(0, f"{title} (หน้า {page + 1})")
            parents = {n: i for n, i in parents.items() if n < level}
            parents[level] = item
        self.contents.expandToDepth(0)
        self.side.setTabVisible(1, self.contents.topLevelItemCount() > 0)
        self.side.setCurrentIndex(0)

    def _fill_open_menu(self):
        self.open_menu.clear()
        self.open_menu.addAction(self.a_open)
        recent = [r for r in recent_files() if os.path.exists(r[0])][:8]
        if recent:
            self.open_menu.addSection("ไฟล์ล่าสุด")
            for path, _ in recent:
                self.open_menu.addAction(Path(path).name.replace("&", "&&"), lambda p=path: self.open(p)).setToolTip(path)
        if sys.platform == "win32" or MAC:
            self.open_menu.addSeparator()
            self.open_menu.addAction(self.a_default)

    def _view_menu(self, point):
        v = self.view
        if not self.document or v.editor:
            return
        menu = QMenu(self)
        if v.mode == READ:
            copy = menu.addAction("คัดลอก", self.copy)
            copy.setEnabled(bool(v.chosen))
            menu.addAction("เลือกทั้งหมด", v.choose_all)
        if self.document.can_edit and v.mode in (READ, SELECT) and v.text_under(point):
            menu.addAction(icon("select"), "แก้ข้อความนี้", lambda: v.edit_at(point))
        menu.addSeparator()
        menu.addActions([self.a_find, self.a_print, self.a_full])
        menu.exec(v.viewport().mapToGlobal(point))

    def copy(self):
        if not self.view.chosen:
            return
        if not self.document.can_copy:
            self.statusBar().showMessage("เจ้าของไฟล์นี้ไม่อนุญาตให้คัดลอกข้อความ", 6000)
            return
        QApplication.clipboard().setText(self.view.chosen_text())
        self.statusBar().showMessage("คัดลอกแล้ว", 3000)

    def print(self):
        self.view.commit()
        if not printing.printer_names():
            QMessageBox.information(self, NAME, f"ไม่พบเครื่องพิมพ์ในเครื่องนี้\nเพิ่มเครื่องพิมพ์ใน การตั้งค่า ของ {printing.SYSTEM} ก่อน แล้วลองอีกครั้ง")
            return
        dialog = printing.PrintDialog(self, self.document.page_count, self.view.current(), self.pages.selected())
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.pages:
            self._print_to(dialog.printer, dialog.pages)

    def _print_to(self, printer, pages):
        box = QProgressDialog("กำลังส่งไปเครื่องพิมพ์…", "ยกเลิก", 0, len(pages), self)
        box.setWindowTitle(NAME)
        box.setWindowModality(Qt.WindowModality.WindowModal)
        box.setMinimumDuration(600)
        box.setAutoReset(False)
        box.setAutoClose(False)
        stopped = False

        def progress(done):
            nonlocal stopped
            box.setValue(done)
            QApplication.processEvents()
            stopped = box.wasCanceled()  # closing the box counts as cancelling, so note it now
            return not stopped
        try:
            printing.print_pages(self.document, printer, pages, progress)
        except Exception as error:
            show_error(self, "พิมพ์ไม่สำเร็จ", error)
            return
        finally:
            box.close()
        self.statusBar().showMessage("ยกเลิกการพิมพ์แล้ว" if stopped else f"ส่งพิมพ์แล้ว {len(pages)} หน้า", 6000)

    def full_screen(self):
        on = not self.isFullScreen()
        self.showFullScreen() if on else self.showNormal()
        for w in (self.tool_bar, self.statusBar(), self.side):
            w.setVisible(not on)
        if on:
            self.statusBar().clearMessage()
            self._zoom_before = self.view.zoom
            QTimer.singleShot(0, self.view.fit_page)
        else:
            self.view.set_zoom(self._zoom_before)
        self._sync()
        self.view.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.full_screen()
        else:
            super().keyPressEvent(event)

    def default_program(self):
        """The system lets only the person choose; show where."""
        if MAC:
            QMessageBox.information(self, NAME, "ใน Finder คลิกขวาที่ไฟล์ PDF แล้วเลือก รับข้อมูล (Get Info)\n"
                                    "ที่หัวข้อ เปิดด้วย (Open with) เลือก PDF ไทย แล้วกด เปลี่ยนทั้งหมด (Change All)")
            return
        QMessageBox.information(self, NAME, "หน้าตั้งค่าของ Windows จะเปิดขึ้น\nค้นหา .pdf ในหน้านั้น แล้วเลือก PDF ไทย")
        os.startfile("ms-settings:defaultapps")


class Application(QApplication):
    """macOS hands over double-clicked files as events, sometimes before the window exists."""
    window, waiting = None, None

    def event(self, event):
        if event.type() == QEvent.Type.FileOpen and event.file():
            self.waiting = event.file()
            QTimer.singleShot(0, self.open_waiting)
            return True
        return super().event(event)

    def open_waiting(self):
        if self.window and self.waiting and QApplication.activeModalWidget():
            QTimer.singleShot(500, self.open_waiting)  # let the person finish the open question first
        elif self.window and self.waiting:
            path, self.waiting = self.waiting, None
            self.window.open(path)


def main(argv=None):
    argv = sys.argv if argv is None else argv
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PDFThai.Editor")
    QApplication.setOrganizationName("PDFThai")
    QApplication.setApplicationName("PDFThai")
    # Arabic numerals everywhere, even where Windows is set to show Thai digits.
    numerals = QLocale(QLocale.Language.Thai, QLocale.Country.Thailand)
    if numerals.zeroDigit() != "0":
        numerals = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    numerals.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
    QLocale.setDefault(numerals)
    app = Application(argv)
    app.setStyle("Fusion")
    app.installTranslator(ThaiTranslator(app))
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)  # the page and the window are always light
    for f in BUNDLED.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    theme.apply(app)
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
    app.window = window
    app.open_waiting()
    if len(argv) > 1 and os.path.exists(argv[1]):
        window.load(argv[1])
    return app.exec()
