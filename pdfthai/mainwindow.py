"""The main window: ties the page area, the bars and the tools together."""
import os
import threading
import traceback
from functools import partial
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QIcon, QKeySequence
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
                               QSpinBox, QSplitter, QStackedWidget, QStatusBar, QTabWidget, QToolButton, QVBoxLayout, QWidget)

from . import LABEL, printing
from . import document as pdf
from .contentstree import ContentsTree
from .document import Document
from .findbar import FindBar
from .fitting import FRAME, FittingToolBar, ShortenedLabel
from .fonts import Catalogue
from .formatbar import FormatBar
from .highlightbar import HighlightBar
from .icons import icon
from .language import LANGUAGES, current_language, tr, use_language
from .mergedialog import MergeDialog
from .messages import (MAKER, NAME, OPEN_FILTER, PDF_FILTER, undo_hint, ProgressWindow, ask_password,
                       show_error)
from .pagelist import PageList
from .placement import PlacementBar
from .settings import last_folder, recent_files, remember_file, remember_folder, remember_language
from .startpage import StartPage
from .system import SYSTEM
from .tools import TOOLS, Merge, RemoveWatermark
from .toolpanel import ToolPanel
from .updater import Updater
from .view import ERASE, MARK, READ, SELECT, TEXT, PdfView, font_sample


NARROW = 760  # a window below this width shows less around the page
ROOMY = 1000  # from this width on, the tools beside the page have their names


class FontLoader(QObject):
    ready = Signal()


class MainWindow(QMainWindow):
    def __init__(self, catalogue, load_fonts=True):
        super().__init__()
        self.cat, self.document = catalogue, None
        self.setMinimumSize(680, 440)
        self.updater = Updater(self)
        self.resize(QSize(1240, 820).boundedTo(self.screen().availableGeometry().size() - FRAME))
        self.setAcceptDrops(True)
        self._updating = False
        self._build()
        if load_fonts:
            self._load_fonts()

    def _build(self):
        """Make everything in the window, in the language in use."""
        self.view = PdfView(self.cat)
        self.pages, self.contents = PageList(), ContentsTree()
        self.find, self.placement_bar = FindBar(self.view), PlacementBar()
        self._build_actions()
        self.setCentralWidget(self._build_center())
        self._build_tool_bar()
        self._build_format_bar()
        self._build_highlight_bar()
        SYSTEM.build_menu_bar(self)
        self._build_status()
        self._connect_view()
        self._connect_side()
        self._sync()
        self.stack.setFocus()

    def change_language(self, code):
        """Show the window in another language. The open document stays as it is."""
        if code == current_language():
            return
        self.view.cancel() if self.view.placement else self.view.commit()
        use_language(code)
        remember_language(code)
        QTimer.singleShot(0, self._build_again)  # after the button that asked for it has done its work

    def _build_again(self):
        old = self.view
        top, mode, new_style, paragraphs = old.top(), old.mode, old.new_style, old.paragraphs
        zoom, fit = old.zoom, old.fit
        self._take_down()
        self._build()
        self.view.new_style = new_style
        if not self.document:
            return
        self._show_document()
        self.format_bar.unit.setCurrentIndex(int(paragraphs))
        self.mode_actions[mode].trigger()
        self.view.set_zoom(zoom)
        self.view.fit = fit
        self.view.scroll_to(top)

    def _take_down(self):
        for bar in (self.tool_bar, self.format_bar, self.highlight_bar):
            self.removeToolBarBreak(bar)
            self.removeToolBar(bar)
            bar.deleteLater()
        for action in self.findChildren(QAction, options=Qt.FindChildOption.FindDirectChildrenOnly):
            self.removeAction(action)
            action.deleteLater()
        self.setStatusBar(QStatusBar())

    def _load_fonts(self):
        """Read the fonts of this computer without keeping the person waiting."""
        self._loader = FontLoader()
        self._loader.ready.connect(self._fonts_ready)
        cache = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)) / "fonts-2.json"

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
        self.side.setMinimumWidth(176)
        self.side.setMaximumWidth(420)
        self.side.setDocumentMode(True)
        self.side.tabBar().setDrawBase(False)
        self.side.addTab(self.pages, tr("หน้า"))
        self.side.addTab(self.contents, tr("สารบัญ"))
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
        self.tool_panel = ToolPanel(TOOLS, lambda tool: self.tool_actions[type(tool)])
        work = QWidget()
        beside = QHBoxLayout(work)
        beside.setContentsMargins(0, 0, 0, 0)
        beside.setSpacing(0)
        beside.addWidget(split, 1)
        beside.addWidget(self.tool_panel)
        start = StartPage(TOOLS)
        start.openWanted.connect(self.open)
        start.fileWanted.connect(self.open)
        start.toolWanted.connect(lambda tool: tool.start(self))
        start.languageWanted.connect(self.change_language)
        start.updateWanted.connect(self.updater.look_now)
        self.stack = QStackedWidget()
        self.stack.addWidget(start)
        self.stack.addWidget(work)
        center = QWidget()
        column = QVBoxLayout(center)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.updater.make_bar())
        column.addWidget(self.stack, 1)
        return center

    def _connect_view(self):
        view = self.view
        view.selectionChanged.connect(self._sync)
        view.editingChanged.connect(self._sync)
        view.edited.connect(self._edited)
        view.failed.connect(lambda e: show_error(self, tr("ทำรายการนี้ไม่สำเร็จ เอกสารกลับไปเป็นเหมือนเดิมแล้ว"), e))
        view.currentPage.connect(self._page_changed)
        view.zoomChanged.connect(lambda z: self.zoom_label.setText(f"{round(z * 100)}%"))
        view.filesDropped.connect(self._dropped)
        view.linkClicked.connect(lambda uri: QDesktopServices.openUrl(QUrl(uri)))
        view.copyWanted.connect(self.copy)
        view.modeWanted.connect(lambda _: self.a_select.trigger())
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self._view_menu)
        view.placingChanged.connect(lambda on: self.placement_bar.show_for(on, view.lifted is not None))
        self.placement_bar.placed.connect(view.commit)
        self.placement_bar.cancelled.connect(view.cancel)
        self.placement_bar.removed.connect(view.remove_lifted)

    def _connect_side(self):
        self.contents.pageWanted.connect(self.view.go_to)
        self.pages.itemClicked.connect(lambda item: self.view.go_to(self.pages.row(item)))
        self.pages.itemSelectionChanged.connect(self._sync)
        self.pages.reordered.connect(lambda order: self.apply_change(lambda: self.document.reorder(order), tr("ย้ายหน้าแล้ว")))
        self.pages.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.pages.customContextMenuRequested.connect(self._page_menu)

    def _action(self, name, text, slot, keys=None, tip=None, check=False):
        a = QAction(icon(name) if name else QIcon(), text, self)
        if keys:
            a.setShortcuts([QKeySequence(k) for k in ([keys] if isinstance(keys, (str, QKeySequence.StandardKey)) else keys)])
        shortcut = SYSTEM.shortcut_text(a.shortcut())
        a.setToolTip((tip or text) + (f" ({shortcut})" if shortcut else ""))
        a.setCheckable(check)
        a.triggered.connect(lambda *_: slot())
        self.addAction(a)
        return a

    def _build_actions(self):
        A, keys = self._action, SYSTEM.shortcuts
        self.a_open = A("open", tr("เปิด"), self.open, "Ctrl+O")
        self.a_save = A("save", tr("บันทึก"), self.save, "Ctrl+S")
        self.a_save_as = A(None, tr("บันทึกเป็นไฟล์ใหม่…"), self.save_as, "Ctrl+Shift+S")
        self.a_new = A(None, tr("เอกสารเปล่า"), self.new, "Ctrl+N")
        self.tool_actions = {type(tool): A(tool.icon, tr(tool.title), lambda tool=tool: tool.start(self),
                                          tip=tr(tool.description))
                             for tool in TOOLS}
        self.a_merge, self.a_mark = self.tool_actions[Merge], self.tool_actions[RemoveWatermark]
        self.a_merge.setShortcut(keys["merge"])
        self.a_undo = A("undo", tr("เลิกทำ"), self.undo, "Ctrl+Z")
        self.a_redo = A("redo", tr("ทำซ้ำ"), self.redo, ["Ctrl+Y", "Ctrl+Shift+Z"])
        self.a_print = A("print", tr("พิมพ์"), self.print, "Ctrl+P")
        self.a_find = A("find", tr("ค้นหา"), self.find.enter, "Ctrl+F")
        self.a_next = A(None, tr("ผลถัดไป"), lambda: self.view.step_hit(1), keys["next"])
        self.a_prev = A(None, tr("ผลก่อนหน้า"), lambda: self.view.step_hit(-1), keys["previous"])
        self.a_full = A("full", tr("เต็มจอ"), self.full_screen, keys["full screen"])
        self.a_default = A(None, tr("ตั้งเป็นโปรแกรมเปิด PDF หลัก…"), self.default_program)
        self.a_read = A("read", tr("อ่าน"), lambda: self._set_mode(READ), keys["read"],
                        tr("ลากเพื่อเลือกข้อความ คลิกลิงก์ คลิกขวาเพื่อแก้ไข"), True)
        self.a_select = A("edit", tr("แก้ไขข้อความ"), lambda: self._set_mode(SELECT), keys["select"],
                          tr("คลิกเพื่อเลือก ดับเบิลคลิกเพื่อแก้ไข ลากเพื่อย้าย"), True)
        self.a_text = A("text", tr("เพิ่มข้อความ"), lambda: self._set_mode(TEXT), keys["text"], tr("คลิกบนหน้าแล้วพิมพ์"), True)
        self.a_highlight = A("highlight", tr("ไฮไลต์"), lambda: self._set_mode(MARK), keys["highlight"],
                             tr("ลากทับข้อความเพื่อไฮไลต์ คลิกไฮไลต์เดิมเพื่อเปลี่ยนสี"), True)
        self.a_erase = A("erase", tr("ลบพื้นที่"), lambda: self._set_mode(ERASE), keys["erase"],
                         tr("ลากกรอบเพื่อลบทุกอย่างในกรอบ ใช้กับไฟล์สแกนได้"), True)
        self.a_delete = A("delete", tr("ลบข้อความ"), self.view.delete_selection)
        group = QActionGroup(self)
        for a in (self.a_read, self.a_select, self.a_text, self.a_highlight, self.a_erase):
            group.addAction(a)
        self.a_read.setChecked(True)
        self.mode_actions = {READ: self.a_read, SELECT: self.a_select, TEXT: self.a_text, MARK: self.a_highlight,
                             ERASE: self.a_erase}
        self.language_actions = [self._language_action(code, name) for code, name in LANGUAGES.items()]
        self.a_rotate = A("rotate", tr("หมุนหน้า"), lambda: self.apply_change(
            lambda: self.document.rotate_pages(self.chosen_pages(), 90), tr("หมุนหน้าแล้ว")), "Ctrl+R")
        self.a_blank = A("blank", tr("แทรกหน้าเปล่า"), lambda: self.apply_change(
            lambda: self.document.insert_blank(self.chosen_pages()[-1] + 1), tr("แทรกหน้าเปล่าแล้ว")))
        self.a_insert = A("insert", tr("แทรกไฟล์ PDF…"), self.insert_file)
        self.a_extract = A("extract", tr("แยกหน้าเป็นไฟล์ใหม่…"), self.extract)
        self.a_drop = A("delete", tr("ลบหน้า"), self.delete_pages)
        self.a_in = A("plus", tr("ขยาย"), lambda: self.view.set_zoom(self.view.zoom * 1.2), ["Ctrl++", "Ctrl+="])
        self.a_out = A("minus", tr("ย่อ"), lambda: self.view.set_zoom(self.view.zoom / 1.2), "Ctrl+-")
        self.a_fit = A("wide", tr("พอดีความกว้าง"), self.view.fit_width, "Ctrl+0")
        self.a_fit_page = A("whole", tr("พอดีหน้า"), self.view.fit_page, "Ctrl+9")

        self.edit_actions = [self.a_save, self.a_save_as, self.a_select, self.a_text, self.a_highlight,
                             self.a_erase, self.a_rotate,
                             self.a_blank, self.a_insert, self.a_extract, self.a_drop,
                             *(self.tool_actions[type(tool)] for tool in TOOLS if tool.needs_document)]
        self.doc_actions = [*self.edit_actions, self.a_read, self.a_print, self.a_find, self.a_next, self.a_prev,
                            self.a_full, self.a_in, self.a_out, self.a_fit, self.a_fit_page]

    def _language_action(self, code, name):
        action = QAction(name, self, checkable=True, checked=code == current_language())
        action.triggered.connect(lambda *_: self.change_language(code))
        return action

    def _build_tool_bar(self):
        bar = FittingToolBar(tr("เครื่องมือ"))
        bar.setIconSize(QSize(22, 22))
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.addToolBar(bar)
        bar.addAction(self.a_open)
        self.open_menu = self._attach_menu(bar, self.a_open, ())
        self.open_menu.aboutToShow.connect(self._fill_open_menu)
        bar.addAction(self.a_save)
        self._attach_menu(bar, self.a_save, (self.a_save, self.a_save_as))
        bar.addActions([self.a_print, self.a_find])
        bar.addSeparator()
        bar.addWidget(self._mode_buttons())
        bar.addSeparator()
        bar.addActions([self.a_undo, self.a_redo])
        bar.addSeparator()
        self.page_button, self.page_menu = self._menu_button(tr("จัดการหน้า"), "pages")
        self.page_menu.addActions([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop])
        self.language_button, language_menu = self._menu_button(tr("ภาษา"), "language")
        self.language_button.setToolTip(tr("ภาษาของโปรแกรม"))
        language_menu.addActions(self.language_actions)
        bar.addWidget(self.page_button)
        bar.addWidget(self.language_button)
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
        button.setToolTip(text)  # a narrow window shows only the picture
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
        for action in (self.a_read, self.a_select, self.a_text, self.a_highlight, self.a_erase):
            button = QToolButton()
            button.setDefaultAction(action)
            button.setIconSize(QSize(22, 22))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            inside.addWidget(button)
        return modes

    def _build_format_bar(self):
        self.addToolBarBreak()
        self.format_bar = FormatBar(self.cat.families(), partial(font_sample, self.cat), self.a_delete)
        self.unit, self.done = self.format_bar.unit, self.format_bar.done
        self.format_bar.styleWanted.connect(lambda change: self._style(**change))
        self.format_bar.unitWanted.connect(self.view.set_paragraphs)
        self.format_bar.done.clicked.connect(self.view.commit)
        self.format_bar.drop.clicked.connect(self.view.cancel)
        self.addToolBar(self.format_bar)

    def _build_highlight_bar(self):
        self.highlight_bar = HighlightBar()
        self.highlight_bar.colorWanted.connect(self._highlight_with)
        self._highlight_with(self.highlight_bar.wanted())
        self.addToolBar(self.highlight_bar)

    def _highlight_with(self, color):
        self.view.mark_color = color

    def _build_status(self):
        self.page_label, self.zoom_label = QLabel(), QLabel("100%")
        self.page_box = QSpinBox()
        self.page_box.setMinimum(1)
        self.page_box.setKeyboardTracking(False)
        self.page_box.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.page_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_box.setMinimumWidth(48)
        self.page_box.setAccessibleName(tr("ไปหน้า"))
        self.page_box.setToolTip(tr("พิมพ์เลขหน้าแล้วกด Enter"))
        self.page_box.valueChanged.connect(lambda n: self.view.go_to(n - 1))
        bar = self.statusBar()
        self.credit = ShortenedLabel(tr("จัดทำโดย {}", MAKER))
        self.credit.setObjectName("credit")
        self.note = ShortenedLabel()
        self.note.setObjectName("note")
        self.note.setContentsMargins(8, 0, 0, 0)
        bar.addWidget(self.credit)
        bar.addWidget(self.note)
        bar.messageChanged.connect(self._show_left)
        bar.messageChanged.connect(lambda message: bar.setToolTip(message))  # a small window has no room for a long message
        bar.setContentsMargins(0, 0, 10, 0)
        self.status_buttons = {}
        for a in (self.a_out, self.a_in, self.a_fit, self.a_fit_page, self.a_full):
            b = QToolButton()
            b.setDefaultAction(a)
            b.setIconSize(QSize(18, 18))
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
            bar.addPermanentWidget(b)
            self.status_buttons[a] = b
            if a is self.a_out:
                bar.addPermanentWidget(self.zoom_label)
        self.page_word = QLabel(tr("หน้าที่"))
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
        self.format_bar.setVisible(shown and self.view.mode not in (READ, MARK))
        self.highlight_bar.setVisible(shown and self.view.mode == MARK)
        for widget in (self.page_box, self.page_label):
            widget.setVisible(self.document is not None)
        self._fit_window()

    def _fit_window(self):
        """Leave out what a narrow window has no room for."""
        reading = not self.isFullScreen()
        self.side.setVisible(reading and self.width() >= NARROW)
        self.tool_panel.setVisible(reading)
        self.tool_panel.show_words(self.width() >= ROOMY)
        for action in (self.a_fit, self.a_fit_page):
            self.status_buttons[action].setVisible(self.width() >= NARROW)
        self.page_word.setVisible(self.document is not None and self.width() >= NARROW)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_window()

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
            return tr("ข้อความจากไฟล์สแกน เมื่อแก้ไข โปรแกรมจะลบภาพเดิมตรงนี้แล้วพิมพ์ใหม่")
        if missing:
            names = ", ".join(n.split("+")[-1] for n in missing if not n.startswith("Type3"))
            return tr("ไม่มีฟอนต์ {} ในเครื่อง จะใช้ {} แทน", names or tr("เดิม"), style.family)
        idle = self.document and view.pages and view.mode == SELECT and not view.selection and not view.editor
        if idle and not self.document.has_text(view.current()):
            return tr("หน้านี้ไม่มีข้อความให้แก้ไข ถ้าเป็นไฟล์สแกน ให้ใช้ ลบพื้นที่ แล้ว เพิ่มข้อความ")
        return ""

    def _show_title(self):
        if not self.document:
            self.setWindowTitle(f"{NAME} {LABEL}")
            return
        name = self.document.path.name if self.document.path else tr("เอกสารใหม่")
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
        box = QMessageBox(QMessageBox.Icon.Question, NAME, tr("บันทึกการแก้ไขก่อนหรือไม่"), parent=self)
        yes = box.addButton(tr("บันทึก"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("ไม่บันทึก"), QMessageBox.ButtonRole.DestructiveRole)
        stay = box.addButton(tr("ยกเลิก"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(yes)
        box.exec()
        if box.clickedButton() is yes:
            return self.save()
        return box.clickedButton() is not stay

    def open(self, path=None):
        if not self._leave():
            return
        path = path or QFileDialog.getOpenFileName(self, tr("เปิดไฟล์"), last_folder(), tr(OPEN_FILTER))[0]
        if path:
            self.load(path)

    def load(self, path):
        try:
            ok, password = ask_password(self, path)
            if not ok:
                return
            document = Document(self.cat, path, password)
            document.check_pages()
        except Exception as error:
            show_error(self, tr("เปิดไฟล์นี้ไม่ได้ ไฟล์อาจเสียหายหรือไม่ใช่ไฟล์ PDF"), error)
            return
        remember_folder(path)
        self._keep_place()
        full = str(Path(path).resolve())
        place = next((n for p, n in recent_files() if p == full), 0)
        self._use(document)
        self.view.go_to(min(place, document.page_count - 1))
        remember_file(path, place)
        if not document.can_edit:
            self.statusBar().showMessage(tr("เจ้าของไฟล์นี้ไม่อนุญาตให้แก้ไข เปิดอ่านได้อย่างเดียว"), 10000)
        elif password:
            QMessageBox.information(self, NAME, tr("ไฟล์นี้มีรหัสผ่าน เมื่อบันทึกแล้ว ไฟล์ที่บันทึกจะไม่มีรหัสผ่าน"))

    def new(self):
        if self._leave():
            self._keep_place()
            self._use(Document(self.cat))
            self.a_text.trigger()

    def _use(self, document):
        self.document = document
        self._show_document()
        self.view.fit_readable()
        self.view.go_to(0)

    def _show_document(self):
        document = self.document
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

    def save(self) -> bool:
        self.view.commit()
        if not self.document.path:
            return self.save_as()
        return self._save_to(self.document.path)

    def save_as(self) -> bool:
        self.view.commit()
        start = self.document.path or Path(last_folder()) / tr("เอกสารใหม่.pdf")
        path, _ = QFileDialog.getSaveFileName(self, tr("บันทึกเป็นไฟล์ใหม่"), str(start), tr(PDF_FILTER))
        return bool(path) and self._save_to(path)

    def _save_to(self, path):
        try:
            self.document.save(path)
        except Exception as error:
            show_error(self, tr("บันทึกไม่สำเร็จ ไฟล์เดิมไม่ถูกเปลี่ยน"), error)
            return False
        remember_folder(path)
        self.statusBar().showMessage(tr("บันทึกแล้ว: {}", path), 6000)
        self._sync()
        return True

    def merge(self, paths=()):
        if not paths and self.document and self.document.path and not self.document.dirty:
            paths = [str(self.document.path)]
        dialog = MergeDialog(self, paths)
        if dialog.exec() == QDialog.DialogCode.Accepted and self._leave():
            self.load(dialog.target)
            self.statusBar().showMessage(tr("รวมไฟล์แล้ว: {}", dialog.target), 8000)

    def _dropped(self, paths):
        good = [p for p in paths if p.lower().endswith((".pdf", *pdf.IMAGE_TYPES))]
        other = [Path(p).name for p in paths if p not in good]
        if other:
            QMessageBox.information(self, NAME, tr("เปิดได้เฉพาะไฟล์ PDF และรูปภาพ ไฟล์เหล่านี้เปิดไม่ได้\n") + "\n".join(other[:8]))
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
        show = box.addButton(tr("เปิดโฟลเดอร์"), QMessageBox.ButtonRole.ActionRole)
        box.setDefaultButton(box.addButton(tr("ตกลง"), QMessageBox.ButtonRole.AcceptRole))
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
            show_error(self, tr("ทำรายการนี้ไม่สำเร็จ"), error)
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
            QMessageBox.information(self, NAME, tr("ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า"))
            return
        self.apply_change(lambda: self.document.delete_pages(chosen), tr("ลบ {} หน้าแล้ว {}", len(chosen), undo_hint()))

    def insert_file(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("เลือกไฟล์ที่จะแทรก"), last_folder(), tr(OPEN_FILTER))
        if not path:
            return
        try:
            ok, password = ask_password(self, path)
        except Exception as error:
            show_error(self, tr("เปิดไฟล์นี้ไม่ได้"), error)
            return
        if ok:
            at = self.chosen_pages()[-1] + 1
            self.apply_change(lambda: self.document.insert_file(path, at, password), tr("แทรกไฟล์แล้ว"))

    def extract(self):
        self.view.commit()
        chosen = self.chosen_pages()
        path, _ = QFileDialog.getSaveFileName(self, tr("แยก {} หน้าเป็นไฟล์ใหม่", len(chosen)),
                                              str(Path(last_folder()) / tr("หน้าที่แยก.pdf")), tr(PDF_FILTER))
        if path:
            try:
                self.document.extract_pages(chosen, path)
                self.statusBar().showMessage(tr("แยกหน้าแล้ว: {}", path), 6000)
            except Exception as error:
                show_error(self, tr("แยกหน้าไม่สำเร็จ"), error)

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

    def leave_for_update(self) -> bool:
        """Finish the open work first, so that nothing is left to ask once the installer waits."""
        return self._leave()

    def close_for_update(self):
        self._updating = True
        self.close()

    def closeEvent(self, event):
        if self._updating or self._leave():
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
            self.open_menu.addSection(tr("ไฟล์ล่าสุด"))
            for path, _ in recent:
                self.open_menu.addAction(Path(path).name.replace("&", "&&"), lambda p=path: self.open(p)).setToolTip(path)
        if SYSTEM.can_choose_default_program:
            self.open_menu.addSeparator()
            self.open_menu.addAction(self.a_default)

    def _view_menu(self, point):
        v = self.view
        if not self.document or v.editor:
            return
        menu = QMenu(self)
        if v.mode == READ:
            copy = menu.addAction(tr("คัดลอก"), self.copy)
            copy.setEnabled(bool(v.chosen))
            menu.addAction(tr("เลือกทั้งหมด"), v.choose_all)
        if self.document.can_edit and v.mode == READ and v.chosen:
            menu.addAction(icon("highlight"), tr("ไฮไลต์ข้อความที่เลือก"), lambda: v.highlight_chosen(self.highlight_bar.color))
        signature = v.can_lift() and v.signature_under(point)
        if signature:
            menu.addAction(icon("sign"), tr("ย้ายหรือปรับขนาดลายเซ็น"), lambda: v.lift(*signature))
            menu.addAction(icon("delete"), tr("ลบลายเซ็น"), lambda: v.remove_signature(*signature))
        marked = self.document.can_edit and v.highlight_under(point)
        if marked:
            menu.addAction(icon("unmark"), tr("ยกเลิกไฮไลต์"), lambda: v.remove_highlight(*marked))
        if self.document.can_edit and v.mode in (READ, SELECT) and v.text_under(point):
            menu.addAction(icon("edit"), tr("แก้ไขข้อความนี้"), lambda: v.edit_at(point))
        menu.addSeparator()
        menu.addActions([self.a_find, self.a_print, self.a_full])
        menu.exec(v.viewport().mapToGlobal(point))

    def copy(self):
        if not self.view.chosen:
            return
        if not self.document.can_copy:
            self.statusBar().showMessage(tr("เจ้าของไฟล์นี้ไม่อนุญาตให้คัดลอกข้อความ"), 6000)
            return
        QApplication.clipboard().setText(self.view.chosen_text())
        self.statusBar().showMessage(tr("คัดลอกแล้ว"), 3000)

    def print(self):
        self.view.commit()
        if not printing.printer_names():
            QMessageBox.information(self, NAME, tr("ไม่พบเครื่องพิมพ์ในเครื่องนี้\n"
                                                   "เพิ่มเครื่องพิมพ์ใน การตั้งค่า ของ {} ก่อน แล้วลองอีกครั้ง", SYSTEM.name))
            return
        dialog = printing.PrintDialog(self, self.document.page_count, self.view.current(), self.pages.selected())
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.pages:
            self._print_to(dialog.printer, dialog.pages)

    def _print_to(self, printer, pages):
        try:
            with ProgressWindow(self, tr("กำลังส่งไปเครื่องพิมพ์…"), len(pages), 600) as progress:
                printing.print_pages(self.document, printer, pages, progress)
        except Exception as error:
            show_error(self, tr("พิมพ์ไม่สำเร็จ"), error)
            return
        self.say(tr("ยกเลิกการพิมพ์แล้ว") if progress.stopped else tr("ส่งไปพิมพ์แล้ว {} หน้า", len(pages)))

    def full_screen(self):
        on = not self.isFullScreen()
        self.showFullScreen() if on else self.showNormal()
        for w in (self.tool_bar, self.statusBar()):
            w.setVisible(not on)
        if on:
            self.statusBar().clearMessage()
            self._zoom_before = self.view.zoom, self.view.fit
            QTimer.singleShot(0, self.view.fit_page)
        else:
            zoom, fit = self._zoom_before
            self.view.set_zoom(zoom)
            self.view.fit = fit
        self._sync()
        self.view.setFocus()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.full_screen()
        else:
            super().keyPressEvent(event)

    def default_program(self):
        SYSTEM.choose_default_program(self)
