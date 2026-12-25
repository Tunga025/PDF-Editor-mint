"""The main window: ties the page area, the bars and the tools together."""
import os
import sys
import threading
import traceback
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
                               QSpinBox, QSplitter, QStackedWidget, QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)

from . import LABEL, printing
from . import document as pdf
from .contentstree import ContentsTree
from .document import Document
from .findbar import FindBar
from .fonts import Catalogue
from .formatbar import FormatBar
from .icons import icon
from .mergedialog import MergeDialog
from .messages import (MAC, MAKER, NAME, NATIVE, OPEN_FILTER, PDF_FILTER, UNDO_HINT, ProgressWindow, ask_password,
                       show_error)
from .pagelist import PageList
from .placement import PlacementBar
from .settings import last_folder, recent_files, remember_file, remember_folder
from .startpage import StartPage
from .tools import TOOLS, Merge, RemoveWatermark
from .view import ERASE, READ, SELECT, TEXT, PdfView


class FontLoader(QObject):
    ready = Signal()


class MainWindow(QMainWindow):
    def __init__(self, catalogue, load_fonts=True):
        super().__init__()
        self.cat, self.document = catalogue, None
        self.resize(1240, 820)
        self.view = PdfView(catalogue)
        self.pages, self.contents = PageList(), ContentsTree()
        self.find, self.placement_bar = FindBar(self.view), PlacementBar()
        self.setCentralWidget(self._build_center())
        self.setAcceptDrops(True)
        self._build_actions()
        self._build_tool_bar()
        self._build_format_bar()
        if MAC:
            self._build_menu_bar()
        self._build_status()
        self._connect_view()
        self._connect_side()
        self._sync()
        self.stack.setFocus()
        if load_fonts:
            self._load_fonts()

    def _load_fonts(self):
        """Read the fonts of this computer without keeping the person waiting."""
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

    def _build_center(self):
        self.side = QTabWidget()
        self.side.setObjectName("side")
        self.side.setMinimumWidth(190)
        self.side.setMaximumWidth(420)
        self.side.setDocumentMode(True)
        self.side.tabBar().setDrawBase(False)
        self.side.addTab(self.pages, "หน้า")
        self.side.addTab(self.contents, "สารบัญ")
        right = QWidget()
        column = QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        for widget in (self.find, self.placement_bar, self.view):
            column.addWidget(widget)
        split = QSplitter()
        split.addWidget(self.side)
        split.addWidget(right)
        split.setStretchFactor(1, 1)
        split.setCollapsible(1, False)
        split.setHandleWidth(1)
        split.setSizes([190, 1050])
        start = StartPage(TOOLS)
        start.openWanted.connect(self.open)
        start.fileWanted.connect(self.open)
        start.toolWanted.connect(lambda tool: tool.start(self))
        self.stack = QStackedWidget()
        self.stack.addWidget(start)
        self.stack.addWidget(split)
        return self.stack

    def _connect_view(self):
        view = self.view
        view.selectionChanged.connect(self._sync)
        view.editingChanged.connect(self._sync)
        view.edited.connect(self._edited)
        view.failed.connect(lambda e: show_error(self, "ทำรายการนี้ไม่สำเร็จ เอกสารกลับไปเป็นเหมือนเดิมแล้ว", e))
        view.currentPage.connect(self._page_changed)
        view.zoomChanged.connect(lambda z: self.zoom_label.setText(f"{round(z * 100)}%"))
        view.filesDropped.connect(self._dropped)
        view.linkClicked.connect(lambda uri: QDesktopServices.openUrl(QUrl(uri)))
        view.copyWanted.connect(self.copy)
        view.modeWanted.connect(lambda _: self.a_select.trigger())
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self._view_menu)
        view.placingChanged.connect(self.placement_bar.setVisible)
        self.placement_bar.placed.connect(view.commit)
        self.placement_bar.cancelled.connect(view.cancel)

    def _connect_side(self):
        self.contents.pageWanted.connect(self.view.go_to)
        self.pages.itemClicked.connect(lambda item: self.view.go_to(self.pages.row(item)))
        self.pages.itemSelectionChanged.connect(self._sync)
        self.pages.reordered.connect(lambda order: self.apply_change(lambda: self.document.reorder(order), "ย้ายหน้าแล้ว"))
        self.pages.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pages.customContextMenuRequested.connect(self._page_menu)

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
        self.tool_actions = {type(tool): A(tool.icon, tool.title, lambda tool=tool: tool.start(self), tip=tool.description)
                             for tool in TOOLS}
        self.a_merge, self.a_mark = self.tool_actions[Merge], self.tool_actions[RemoveWatermark]
        self.a_merge.setShortcut("Ctrl+Shift+M" if MAC else "Ctrl+M")  # Cmd+M minimises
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
        self.a_rotate = A("rotate", "หมุนหน้า", lambda: self.apply_change(
            lambda: self.document.rotate_pages(self.chosen_pages(), 90), "หมุนหน้าแล้ว"), "Ctrl+R")
        self.a_blank = A("blank", "แทรกหน้าเปล่า", lambda: self.apply_change(
            lambda: self.document.insert_blank(self.chosen_pages()[-1] + 1), "แทรกหน้าเปล่าแล้ว"))
        self.a_insert = A("insert", "แทรกไฟล์ PDF…", self.insert_file)
        self.a_extract = A("extract", "แยกหน้าเป็นไฟล์ใหม่…", self.extract)
        self.a_drop = A("delete", "ลบหน้า", self.delete_pages)
        self.a_in = A("plus", "ขยาย", lambda: self.view.set_zoom(self.view.zoom * 1.2), ["Ctrl++", "Ctrl+="])
        self.a_out = A("minus", "ย่อ", lambda: self.view.set_zoom(self.view.zoom / 1.2), "Ctrl+-")
        self.a_fit = A("wide", "พอดีความกว้าง", self.view.fit_width, "Ctrl+0")
        self.a_fit_page = A("whole", "พอดีหน้า", self.view.fit_page, "Ctrl+9")

        self.edit_actions = [self.a_save, self.a_save_as, self.a_select, self.a_text, self.a_erase, self.a_rotate,
                             self.a_blank, self.a_insert, self.a_extract, self.a_drop,
                             *(self.tool_actions[type(tool)] for tool in TOOLS if tool.needs_document)]
        self.doc_actions = [*self.edit_actions, self.a_read, self.a_print, self.a_find, self.a_next, self.a_prev,
                            self.a_full, self.a_in, self.a_out, self.a_fit, self.a_fit_page]

    def _build_tool_bar(self):
        bar = QToolBar("เครื่องมือ")
        bar.setMovable(False)
        bar.setIconSize(QSize(22, 22))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)
        bar.addAction(self.a_open)
        self.open_menu = self._attach_menu(bar, self.a_open, ())
        self.open_menu.aboutToShow.connect(self._fill_open_menu)
        bar.addAction(self.a_save)
        self._attach_menu(bar, self.a_save, (self.a_save, self.a_save_as, self.a_new))
        bar.addActions([self.a_print, self.a_find])
        bar.addSeparator()
        bar.addWidget(self._mode_buttons())
        bar.addSeparator()
        bar.addActions([self.a_undo, self.a_redo])
        bar.addSeparator()
        self.page_button, self.page_menu = self._menu_button("จัดการหน้า", "pages")
        self.page_menu.addActions([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop])
        self.tools_button, self.tools_menu = self._menu_button("เครื่องมือ", "tools")
        self.tools_menu.setToolTipsVisible(True)
        self.tools_menu.addActions(list(self.tool_actions.values()))
        bar.addWidget(self.page_button)
        bar.addWidget(self.tools_button)
        self.tool_bar = bar

    @staticmethod
    def _attach_menu(bar, action, entries):
        """Give the button of action a small arrow that opens a menu."""
        button = bar.widgetForAction(action)
        menu = QMenu(button)
        menu.addActions(list(entries))
        button.setMenu(menu)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        return menu

    @staticmethod
    def _menu_button(text, picture):
        button = QToolButton()
        button.setText(text)
        button.setIcon(icon(picture))
        button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(button)
        button.setMenu(menu)
        return button, menu

    def _mode_buttons(self):
        modes = QWidget()
        modes.setObjectName("modes")
        modes.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        inside = QHBoxLayout(modes)
        inside.setContentsMargins(4, 4, 4, 4)
        inside.setSpacing(2)
        for action in (self.a_read, self.a_select, self.a_text, self.a_erase):
            button = QToolButton()
            button.setDefaultAction(action)
            button.setIconSize(QSize(22, 22))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            inside.addWidget(button)
        return modes

    def _build_format_bar(self):
        self.addToolBarBreak()
        self.format_bar = FormatBar(self.cat.families(), self.a_delete)
        self.unit, self.done = self.format_bar.unit, self.format_bar.done
        self.format_bar.styleWanted.connect(lambda change: self._style(**change))
        self.format_bar.unitWanted.connect(self.view.set_paragraphs)
        self.format_bar.done.clicked.connect(self.view.commit)
        self.format_bar.drop.clicked.connect(self.view.cancel)
        self.addToolBar(self.format_bar)

    def _build_menu_bar(self):
        """A Mac keeps the menus at the top of the screen, whatever the window shows."""
        close = self._action(None, "ปิดหน้าต่าง", self.close, "Ctrl+W")
        for title, groups in (
                ("ไฟล์", ([self.a_open, self.a_new], [self.a_save, self.a_save_as], [self.a_print],
                          [self.a_default], [close])),
                ("แก้ไข", ([self.a_undo, self.a_redo], [self.a_find, self.a_next, self.a_prev],
                          [self.a_read, self.a_select, self.a_text, self.a_erase])),
                ("มุมมอง", ([self.a_in, self.a_out, self.a_fit, self.a_fit_page], [self.a_full])),
                ("หน้า", ([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop],)),
                ("เครื่องมือ", (list(self.tool_actions.values()),))):
            menu = self.menuBar().addMenu(title)
            for n, actions in enumerate(groups):
                if n:
                    menu.addSeparator()
                menu.addActions(actions)
        for a in self.findChildren(QAction):  # keep Qt from moving items by guessing from their names
            a.setMenuRole(QAction.MenuRole.NoRole)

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
        self.format_bar.set_families(self.cat.families())
        if self.document and not self.view.editor:
            # Fonts found on this computer may now match the ones in the file.
            self.document.forget_text()
            self.view.forget_text()

    # -- keeping buttons and state in step -------------------------------

    def _sync(self, *_):
        self._sync_actions()
        self._sync_bars()
        style, missing = self._style_in_hand()
        mode, typing = self.view.mode, bool(self.view.editor)
        self.format_bar.show_state(style, typing, mode == SELECT and not typing)
        self.note.setText(self._note(style, missing))
        self._show_left()
        self._show_title()
        if self.document:
            self._show_page(self.view.current())

    def _sync_actions(self):
        view, doc = self.view, self.document
        can_edit = bool(doc and doc.can_edit)
        for action in self.doc_actions:
            action.setEnabled(doc is not None)
        for action in self.edit_actions:
            action.setEnabled(can_edit)
        self.a_print.setEnabled(bool(doc and doc.can_print))
        self.page_button.setEnabled(can_edit)
        self.a_undo.setEnabled(bool(doc and (doc.can_undo or view.editor)))
        self.a_redo.setEnabled(bool(doc and doc.can_redo and not view.editor))
        self.a_delete.setEnabled(bool(view.selection and not view.editor))
        self.a_drop.setEnabled(can_edit and doc.page_count > 1)

    def _sync_bars(self):
        """The first screen has its own buttons, and a full screen shows only the page."""
        shown = self.document is not None and not self.isFullScreen()
        for bar in (self.tool_bar, self.statusBar()):
            bar.setVisible(shown)
        self.format_bar.setVisible(shown and self.view.mode != READ)
        for widget in (self.page_word, self.page_box, self.page_label):
            widget.setVisible(self.document is not None)

    def _style_in_hand(self):
        """(style, names of fonts that are missing) of the text being typed or selected."""
        view = self.view
        if view.editor:
            return view.editor.style(), view.editor.item and view.editor.item.substituted
        if view.selection:
            item = view.selection[1]
            return item.lines[0][0], item.substituted
        return (view.new_style if view.mode == TEXT else None), None

    def _note(self, style, missing):
        """A hint about the text in hand or the page in view."""
        view = self.view
        if view.selection and view.selection[1].hidden:
            return "ข้อความจากไฟล์สแกน เมื่อแก้ โปรแกรมจะลบภาพเดิมตรงนี้แล้วพิมพ์ใหม่"
        if missing:
            names = ", ".join(n.split("+")[-1] for n in missing if not n.startswith("Type3"))
            return f"ไม่มีฟอนต์ {names or 'เดิม'} ในเครื่อง จะใช้ {style.family} แทน"
        idle = self.document and view.pages and view.mode == SELECT and not view.selection and not view.editor
        if idle and not self.document.has_text(view.current()):
            return "หน้านี้ไม่มีข้อความให้แก้ ถ้าเป็นไฟล์สแกน ให้ใช้ ลบพื้นที่ แล้ว เพิ่มข้อความ"
        return ""

    def _show_title(self):
        if not self.document:
            self.setWindowTitle(f"{NAME} {LABEL}")
            return
        name = self.document.path.name if self.document.path else "เอกสารใหม่"
        self.setWindowTitle(f"{name}{' *' if self.document.dirty else ''} - {NAME} {LABEL}")

    def _style(self, **change):
        """Change the look of the text being typed, of the selected text, or of the next new text."""
        view = self.view
        if view.editor:
            view.editor.apply(**change)
        elif view.selection:
            view.restyle_selection(**change)
        else:
            view.new_style = replace(view.new_style, **change)
        self._sync()

    def _show_left(self, *_):
        """A passing message, the note or the credit: one of them at a time."""
        free = not self.statusBar().currentMessage()
        self.note.setVisible(free and bool(self.note.text()))
        self.credit.setVisible(free and not self.note.text())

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
        self.pages.refresh()
        self._sync()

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
        self.contents.fill(document.contents())
        self.side.setTabVisible(1, self.contents.topLevelItemCount() > 0)
        self.side.setCurrentIndex(0)
        self.pages.show_document(document)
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
        path, _ = QFileDialog.getSaveFileName(self, "บันทึกเป็นไฟล์ใหม่", str(start), PDF_FILTER)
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

    # -- telling -----------------------------------------------------------

    def say(self, message, milliseconds=6000):
        self.statusBar().showMessage(message, milliseconds)

    def tell_saved(self, message, folder):
        """Say that new files are ready, with a way to see them."""
        box = QMessageBox(QMessageBox.Icon.Information, NAME, message, parent=self)
        box.setInformativeText(str(folder))
        show = box.addButton("เปิดโฟลเดอร์", QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(box.addButton("ตกลง", QMessageBox.ButtonRole.AcceptRole))
        box.exec()
        if box.clickedButton() is show:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # -- pages and undo --------------------------------------------------

    def chosen_pages(self):
        """The pages marked in the strip, or the page in view."""
        return self.pages.selected() or [self.view.current()]

    def apply_change(self, action, message):
        """Run action, which changes the document, and show the result or what went wrong."""
        self.view.commit()
        where = self.chosen_pages()[0]
        try:
            action()
        except Exception as error:
            message = ""
            show_error(self, "ทำรายการนี้ไม่สำเร็จ", error)
        self.view.show_document(self.document, True)
        self.pages.show_document(self.document, where)
        self.statusBar().showMessage(message, 4000)
        self._sync()

    def _page_menu(self, pos):
        if self.document and self.document.can_edit:
            self.page_menu.exec(self.pages.mapToGlobal(pos))

    def delete_pages(self):
        chosen = self.chosen_pages()
        if len(chosen) >= self.document.page_count:
            QMessageBox.information(self, NAME, "ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า")
            return
        self.apply_change(lambda: self.document.delete_pages(chosen), f"ลบ {len(chosen)} หน้าแล้ว {UNDO_HINT}")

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
            at = self.chosen_pages()[-1] + 1
            self.apply_change(lambda: self.document.insert_file(path, at, password), "แทรกไฟล์แล้ว")

    def extract(self):
        self.view.commit()
        chosen = self.chosen_pages()
        path, _ = QFileDialog.getSaveFileName(self, f"แยก {len(chosen)} หน้าเป็นไฟล์ใหม่",
                                              str(Path(last_folder()) / "หน้าที่แยก.pdf"), PDF_FILTER)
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
            self.pages.show_document(self.document, self.view.current())
        self.pages.refresh()
        self._sync()

    def undo(self):
        if self.view.placement:
            self.view.cancel()
            return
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
        try:
            with ProgressWindow(self, "กำลังส่งไปเครื่องพิมพ์…", len(pages), 600) as progress:
                printing.print_pages(self.document, printer, pages, progress)
        except Exception as error:
            show_error(self, "พิมพ์ไม่สำเร็จ", error)
            return
        self.say("ยกเลิกการพิมพ์แล้ว" if progress.stopped else f"ส่งพิมพ์แล้ว {len(pages)} หน้า")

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
