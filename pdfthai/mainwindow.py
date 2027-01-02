"""The main window: ties the page area, the ribbon, the panels and the tools together."""
import threading
import traceback
from dataclasses import replace
from functools import partial
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, QStandardPaths, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QFileDialog, QMainWindow, QMenu, QMessageBox, QSplitter, QStackedWidget,
                               QTabWidget, QVBoxLayout, QWidget)

from . import LABEL, home, paragraphs, printing, worktabs
from . import document as pdf
from .actions import Actions
from .bottombar import BottomBar
from .contentstree import ContentsTree
from .document import Document
from .editor import font_sample
from .findbar import FindBar
from .fitting import FRAME
from .floating import PlacementBar, TypingBar
from .fonts import Catalogue
from .formatbar import FormatBar
from .gridpage import GridPage
from .highlightbar import HighlightBar
from .home import HomePage
from .icons import icon
from .language import current_language, tr, use_language
from .languagesdialog import choose_languages
from .linkdialog import LinkDialog
from .mergedialog import MergeDialog
from .messages import NAME, OPEN_FILTER, PDF_FILTER, ProgressWindow, ask_password, show_error, undo_hint
from .notedialog import NoteDialog
from .openfiles import FileTabs, Look, OpenFiles
from .pagelist import PageList
from .pictures import ask_picture, read_picture
from .ribbon import Ribbon
from .settings import (default_font, last_folder, recent_files, remember_file, remember_folder, remember_language,
                       remember_page_count, remember_text_size)
from .shapemenu import ShapeMenu
from .sidepanels import NotesPanel, SignPanel
from .signature import SignatureDialog
from .signatures import PICTURE, SIGNATURE
from .system import SYSTEM
from .tabrow import TabRow
from .textfinder import TextFinder
from .theme import px, use_text_size
from .titlerow import TitleRow
from .updater import Updater
from .view import READ, SELECT, TEXT, TOOL, PdfView

NARROW = 760    # a window below this width shows no pages beside the page
STRIP = 196     # the usual width of the pages beside the page
LOW = 640       # a window below this height has a lower ribbon
HOME, WORK = 0, 1   # the places in the stack


class FontLoader(QObject):
    ready = Signal()


class MainWindow(QMainWindow):
    def __init__(self, catalogue, load_fonts=True):
        super().__init__()
        self.cat, self.files = catalogue, OpenFiles()
        self._waiting = []  # files from the desktop that came while a question was open
        self.setMinimumSize(680, 440)
        self.updater = Updater(self)
        self.resize(QSize(1280, 860).boundedTo(self.screen().availableGeometry().size() - FRAME))
        self.setAcceptDrops(True)
        self._updating = self._shows_only_page = False
        self.tab = worktabs.VIEW
        self._hint = ""
        self._strip_width = STRIP
        self._build()
        if load_fonts:
            self._load_fonts()

    @property
    def document(self) -> Document | None:
        """The document in front."""
        return self.files.front.document if self.files.front else None

    def is_at_home(self) -> bool:
        """Whether the first screens are shown instead of a document."""
        return self.stack.currentIndex() == HOME

    def _build(self):
        """Make everything in the window, in the language and the text size in use."""
        self.view = PdfView(self.cat)
        self.pages, self.contents = PageList(), ContentsTree()
        self.sign_panel, self.notes_panel, self.shape_menu = SignPanel(), NotesPanel(), ShapeMenu()
        self.find = FindBar(self.view)
        Actions(self)
        self.format_bar = FormatBar(self.cat.families(), partial(font_sample, self.cat), self.a_delete)
        self.highlight_bar = HighlightBar()
        self._build_bars()
        self.setCentralWidget(self._build_center())
        SYSTEM.build_menu_bar(self)
        self._divide()
        self._connect_view()
        self._connect_format()
        self._connect_side()
        self._use_default_font()
        self._show_tab(self.tab)
        self._sync()
        self.stack.setFocus()

    def change_language(self, code):
        """Show the window in another language. The open files stay as they are."""
        if code != current_language():
            use_language(code)
            remember_language(code)
            self._build_later()

    def change_text_size(self, name):
        """Show menus and buttons larger or smaller."""
        remember_text_size(name)
        use_text_size(name, QApplication.instance())
        self._build_later()

    def _build_later(self):
        self.view.cancel() if self.view.placement else self.view.commit()
        QTimer.singleShot(0, self._build_again)  # after the button that asked for it has done its work

    def _build_again(self):
        look, new_style, place = self._look(), self.view.new_style, self.home.place if self.is_at_home() else None
        self.finder.stop()
        self._take_down()
        self._build()
        self.view.new_style = new_style
        if self.document:
            self._show_document()
            self._show_as(look)
        if place:
            self.show_home(place)

    def _look(self) -> Look:
        view = self.view
        return Look(view.mode, view.unit, view.zoom, view.fit, view.top(), self.tab)

    def _show_as(self, look):
        self.format_bar.show_unit(look.unit)
        self.open_tab(look.tab)
        if look.mode not in (self.view.mode, TOOL):
            self.work_with(self.mode_actions[look.mode], look.tab)
        self.view.set_zoom(look.zoom)
        self.view.fit = look.fit
        self.view.scroll_to(look.top)

    def _take_down(self):
        for action in self.findChildren(QAction, options=Qt.FindChildOption.FindDirectChildrenOnly):
            self.removeAction(action)
            action.deleteLater()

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

    def _build_bars(self):
        """The rows at the top and at the bottom."""
        self.title_row = TitleRow(self.a_undo, self.a_redo, self.a_save)
        self.file_menu, self.language_menu = QMenu(self), QMenu(self)
        self.file_menu.aboutToShow.connect(self._fill_file_menu)
        self.language_menu.addActions(self.language_actions)
        self.tab_row = TabRow({key: tr(title) for key, title in worktabs.TITLES.items()}, self.file_menu, self.language_menu)
        self.tab_row.tabWanted.connect(self.open_tab)
        self.tab_row.searchWanted.connect(self.a_find.trigger)
        self.ribbon = Ribbon()
        worktabs.fill_ribbon(self.ribbon, self)
        self.shape_menu.wanted.connect(self.a_shape.trigger)
        self.update_bar = self.updater.make_bar()
        self.setStatusBar(BottomBar(self.updater.make_reminder()))
        bar = self.statusBar()
        self.page_box, self.page_label, self.zoom_label, self.note = bar.page_box, bar.page_label, bar.zoom_label, bar.note
        self.page_box.valueChanged.connect(lambda number: self.view.go_to(number - 1))
        bar.slider.zoomWanted.connect(self.view.set_zoom)

    def _build_center(self):
        self.home = self._make_home()
        self.stack = QStackedWidget()
        self.stack.addWidget(self.home)
        self.stack.addWidget(self._build_work_area())
        self.title_row.supportWanted.connect(self.home.show_support)
        center = _column(self.title_row, self.tab_row, self.update_bar, self.stack)
        SYSTEM.join_title_row(self, self.title_row)
        return center

    def _make_home(self) -> HomePage:
        page = HomePage(self.cat.families, partial(font_sample, self.cat))
        page.openWanted.connect(self.open)
        page.fileWanted.connect(self.load)
        page.toolWanted.connect(lambda tool: tool.start(self))
        page.languageWanted.connect(self.change_language)
        page.textSizeWanted.connect(self.change_text_size)
        page.fontChanged.connect(self._use_default_font)
        page.readingWanted.connect(self.choose_reading_languages)
        page.signaturesRemoved.connect(self.sign_panel.refresh)
        page.updateWanted.connect(self.updater.look_now)
        page.backWanted.connect(self.show_work)
        return page

    def _build_work_area(self):
        self.side = QTabWidget()
        self.side.setObjectName("side")
        self.side.setDocumentMode(True)
        self.side.tabBar().setDrawBase(False)
        self.side.addTab(self.pages, tr("หน้า"))
        self.side.addTab(self.contents, tr("สารบัญ"))
        self.left = QStackedWidget()
        for panel in (self.side, self.sign_panel, self.notes_panel):
            self.left.addWidget(panel)
        self.placement_bar, self.typing_bar = PlacementBar(self.view), TypingBar(self.view)
        self.done = self.typing_bar.done
        self.splitter = QSplitter()
        self.splitter.addWidget(self.left)
        self.splitter.addWidget(_column(self.find, self.view))
        self.splitter.setStretchFactor(1, 1)
        for place in (0, 1):
            self.splitter.setCollapsible(place, False)
        self.splitter.setHandleWidth(1)
        self.grid_page = GridPage(self.a_rotate.trigger, self.a_drop.trigger, self.a_extract.trigger)
        self.desk = QStackedWidget()
        self.desk.addWidget(self.splitter)
        self.desk.addWidget(self.grid_page)
        self.tabs = FileTabs(self.files)
        self.tabs.fileWanted.connect(self.show_file)
        self.tabs.closeWanted.connect(self.close_file)
        return _column(self.ribbon, self.tabs, self.desk)

    def _connect_view(self):
        view = self.view
        view.selectionChanged.connect(self._sync)
        view.editingChanged.connect(self._sync)
        view.edited.connect(self._edited)
        view.failed.connect(lambda e: show_error(self, tr("ทำรายการนี้ไม่สำเร็จ เอกสารกลับไปเป็นเหมือนเดิมแล้ว"), e))
        view.currentPage.connect(self._page_changed)
        self.finder = TextFinder(view, lambda words: self.say(words, 12000), self._sync)
        view.zoomChanged.connect(self.statusBar().show_zoom)
        view.filesDropped.connect(self._dropped)
        view.linkClicked.connect(lambda uri: QDesktopServices.openUrl(QUrl(uri)))
        view.copyWanted.connect(self.copy)
        view.modeWanted.connect(lambda _: self.a_select.trigger())
        view.newRemarkWanted.connect(self.add_note)
        view.remarkWanted.connect(self.change_note)
        view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        view.customContextMenuRequested.connect(self._view_menu)
        view.placingChanged.connect(lambda on: self.placement_bar.show_for(on, view.lifted is not None))
        self.placement_bar.placed.connect(view.commit)
        self.placement_bar.cancelled.connect(view.cancel)
        self.placement_bar.removed.connect(view.remove_lifted)

    def _connect_format(self):
        bar = self.format_bar
        self.unit = bar.unit
        bar.styleWanted.connect(lambda change: self._style(**change))
        bar.unitWanted.connect(self.view.set_unit)
        bar.alignWanted.connect(lambda wanted: self._arrange_lines(paragraphs.align, wanted, tr("จัดบรรทัดแล้ว")))
        bar.spacingWanted.connect(lambda wanted: self._arrange_lines(paragraphs.space, wanted, tr("เปลี่ยนระยะห่างแล้ว")))
        self.highlight_bar.colorWanted.connect(self._highlight_with)
        self.view.mark_color = self.highlight_bar.wanted()

    def _connect_side(self):
        self.contents.pageWanted.connect(self.view.go_to)
        self.pages.itemClicked.connect(lambda item: self.view.go_to(self.pages.row(item)))
        grid = self.grid_page.grid
        # Reading empties the grid, which it survives only after it has finished with the click.
        grid.doubleClicked.connect(lambda index: QTimer.singleShot(0, self, partial(self._read_page, index.row())))
        for pictures in (self.pages, grid):
            pictures.itemSelectionChanged.connect(self._sync)
            pictures.reordered.connect(self._reorder)
            pictures.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            pictures.customContextMenuRequested.connect(partial(self._page_menu, pictures))
        self.sign_panel.chosen.connect(self.a_place.trigger)
        self.sign_panel.addWanted.connect(self.a_signature_picture.trigger)
        self.notes_panel.list.itemSelectionChanged.connect(self._sync)
        self.notes_panel.noteWanted.connect(lambda number, _: self.view.go_to(number))
        self.notes_panel.openWanted.connect(self.change_note)

    def _use_default_font(self):
        self.view.new_style = replace(self.view.new_style, family=default_font(self.view.new_style.family))

    def _fonts_ready(self):
        self.cat.faces.clear()
        self.cat.faces.update(self._fresh)
        self.format_bar.set_families(self.cat.families())
        if self.document and not self.view.editor:
            # Fonts found on this computer may now match the ones in the file.
            self.document.forget_text()
            self.view.forget_text()

    # -- tabs --------------------------------------------------------------

    def open_tab(self, key):
        """Show the tools of a tab, and take up the first one."""
        self.show_work()
        first = {worktabs.EDIT: self.a_select, worktabs.FILL: self._first_way_to_fill(), worktabs.SIGN: self.a_place,
                 worktabs.HIGHLIGHT: self.a_highlight, worktabs.NOTES: self.a_note}.get(key, self.a_read)
        self.work_with(first if first.isEnabled() else self.a_read, key)

    def _first_way_to_fill(self):
        is_form = bool(self.document) and self.document.additions.has_fields()
        return self.a_fill if is_form else self.a_type

    def work_with(self, action, tab=None):
        """From now on the mouse does on the pages what this action is for."""
        way = self.ways[action]
        self._show_tab(tab or way.tab)
        action.setChecked(True)
        tool = way.make_tool()
        self.view.set_mode(way.mode, tool)
        self.finder.page_shown()
        self._sync()
        self._tell_hint(tool.hint if tool and self.document else "")

    def _tell_hint(self, hint):
        """How to use the tool in hand. The words for the tool before it are taken away."""
        if hint:
            self.say(hint, 12000)
        elif self._hint and self.statusBar().currentMessage() == self._hint:
            self.statusBar().clearMessage()
        self._hint = hint

    def _show_tab(self, key):
        """Bring the buttons and the panel of a tab to the front."""
        already_there, self.tab = self.tab == key, key
        self.tab_row.show_tab(key)
        self.ribbon.show_page(key)
        panel = {worktabs.SIGN: self.sign_panel, worktabs.NOTES: self.notes_panel}.get(key, self.side)
        self._change_panel(panel)
        arranging = key == worktabs.PAGES
        if arranging and self.document and not already_there:
            marked = self.pages.selected() if len(self.pages.selected()) > 1 else ()
            self.grid_page.show_document(self.document, self.files.front.name, marked)
        elif not arranging:
            self.grid_page.show_nothing()  # it is filled anew when the tab is opened again
        if key == worktabs.NOTES:
            self.notes_panel.show_notes(self.document)
        self.desk.setCurrentWidget(self.grid_page if arranging else self.splitter)
        self.statusBar().show_zoom_controls(not arranging)
        self._fit_window()

    def _change_panel(self, panel):
        """The strip of pages keeps the width that the person gave it."""
        before = self.left.currentWidget()
        if panel is before:
            return
        if before is self.side and self.left.isVisible():
            self._strip_width = round(self.left.width() / px(1000) * 1000)
        self.left.setCurrentWidget(panel)
        self._fit_window()
        self._divide()

    def _divide(self):
        """Give the panel at the left its width, and the pages the rest."""
        width = px(self._strip_width) if self.left.currentWidget() is self.side else self.left.maximumWidth()
        self.splitter.setSizes([width, max(1, self.width() - width)])

    def _read_page(self, number):
        self.open_tab(worktabs.VIEW)
        self.view.go_to(number)

    # -- the first screens -------------------------------------------------

    def show_home(self, place=home.START):
        """The first screens. Open files stay open behind them."""
        if self._shows_only_page:
            self.full_screen()
        self.view.commit()
        self.home.back_to(self.files.front.name if self.document else None)
        self.home.show_place(place)
        self.stack.setCurrentIndex(HOME)
        self._sync()

    def show_settings(self):
        self.show_home(home.SETTINGS)

    def show_work(self):
        """Go back to the document in front."""
        if self.document and self.is_at_home():
            self.stack.setCurrentIndex(WORK)
            self._sync()
            self.view.setFocus()

    # -- keeping buttons and state in step -------------------------------

    def _sync(self, *_):
        self._sync_actions()
        self._sync_bars()
        style, missing = self._style_in_hand()
        typing = bool(self.view.editor)
        self.format_bar.show_state(style, self.view.mode == SELECT and not typing)
        self._show_paragraph()
        self.typing_bar.show_if(typing)
        self.statusBar().show_note(self._note(style, missing))
        self._show_title()
        self.tabs.refresh()
        if self.document:
            self.statusBar().show_page(self.view.current(), self.document.page_count)

    def _sync_actions(self):
        view, doc = self.view, None if self.is_at_home() else self.document
        can_edit = bool(doc and doc.can_edit)
        for action in self.doc_actions:
            action.setEnabled(doc is not None)
        for action in self.edit_actions:
            action.setEnabled(can_edit if doc else action in self.tool_actions.values())
            self._explain(action, locked=bool(doc) and not can_edit)
        self.highlight_bar.set_enabled(can_edit)
        self.a_print.setEnabled(bool(doc and doc.can_print))
        self.a_undo.setEnabled(bool(doc and (doc.can_undo or view.editor or view.field)))
        self.a_redo.setEnabled(bool(doc and doc.can_redo and not view.editor and not view.field))
        self.a_delete.setEnabled(bool(view.selection and not view.editor))
        self.a_drop.setEnabled(can_edit and doc.page_count > 1)
        for action in (self.a_change_note, self.a_remove_note):
            action.setEnabled(can_edit and self.notes_panel.chosen() is not None)

    def _sync_bars(self):
        """The first screens have their own buttons, and a full screen shows only the page."""
        working = self.document is not None and not self.is_at_home() and not self._shows_only_page
        self.title_row.setVisible(not self._shows_only_page)
        for bar in (self.tab_row, self.ribbon, self.statusBar()):
            bar.setVisible(working)
        self.statusBar().unsaved.setVisible(bool(self.document and self.document.dirty))
        self._fit_window()

    def _fit_window(self):
        """Leave out what a small window has no room for."""
        whole, wide = not self._shows_only_page, self.width() >= px(NARROW)
        beside_pages = self.left.currentWidget() is self.side
        self.left.setVisible(whole and (wide or not beside_pages))
        width = px(self.sign_panel.WIDTH if wide else 230)
        self.left.setMinimumWidth(px(176) if beside_pages else width)
        self.left.setMaximumWidth(px(420) if beside_pages else width)
        self.tabs.setVisible(whole and len(self.files) > 1)
        self.ribbon.show_compact(self.height() < px(LOW))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit_window()

    @staticmethod
    def _explain(action, locked):
        """Say in the tip of a grey button why it is grey."""
        tip = action.property("tip") or action.toolTip()
        action.setProperty("tip", tip)
        action.setToolTip(f"{tip}\n{tr('เจ้าของไฟล์นี้ไม่อนุญาตให้แก้ไข')}" if locked else tip)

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
        if view.selection and view.selection[1].is_unreadable:
            return tr("ไฟล์นี้ไม่ได้บอกว่าตรงนี้เป็นตัวอักษรอะไร โปรแกรมจึงอ่านไม่ออก แต่พิมพ์ข้อความใหม่แทนได้")
        if view.selection and view.selection[1].note:
            return tr("ข้อความนี้อยู่ในช่องแบบฟอร์มหรือกล่องข้อความ เมื่อแก้ไขแล้วจะเป็นข้อความธรรมดาบนหน้า")
        if missing:
            names = ", ".join(n.split("+")[-1] for n in missing if not n.startswith("Type3"))
            return tr("ไม่มีฟอนต์ {} ในเครื่อง จะใช้ {} แทน", names or tr("เดิม"), style.family)
        if view.selection:
            return tr("พิมพ์เพื่อแทนที่ กด Delete เพื่อลบ คลิกอีกครั้งเพื่อแก้บางส่วน")
        idle = view.pages and view.document is self.document and view.mode == SELECT and not view.editor
        if idle and self.finder.is_reading():
            return tr("กำลังอ่านตัวอักษรจากภาพ คลิกคำที่ต้องการแก้ได้เลย")
        if idle and not self.document.has_text(view.current()):
            return tr("หน้านี้ไม่มีข้อความให้แก้ไข แต่ เพิ่มข้อความ ได้")
        return ""

    def _show_paragraph(self):
        """How the lines of the chosen text lie."""
        if self.view.editor or not self.view.selection:
            self.format_bar.show_paragraph(None, None)
            return
        number, item = self.view.selection
        self.format_bar.show_paragraph(paragraphs.alignment(self.document, number, item), paragraphs.spacing(self.document, number, item))

    def _arrange_lines(self, change, wanted, message):
        """change is paragraphs.align or paragraphs.space."""
        if self.view.selection and not self.view.editor:
            self.view.change_selection(lambda number, item: change(self.document, number, item, wanted), message)

    def _show_title(self):
        name = "" if self.is_at_home() or not self.document else self.files.front.name
        self.title_row.show_file(name, bool(name))
        changed = " *" if name and self.document.dirty else ""
        self.setWindowTitle(f"{name}{changed} - {NAME} {LABEL}" if name else f"{NAME} {LABEL}")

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

    def _highlight_with(self, color):
        self.view.mark_color = color

    def _page_changed(self, n):
        self.statusBar().show_page(n, self.document.page_count)
        if len(self.pages.selectedItems()) <= 1 and n < self.pages.count():
            self.pages.blockSignals(True)
            self.pages.setCurrentRow(n)
            self.pages.blockSignals(False)
        self.finder.page_shown()
        self._sync()

    def choose_reading_languages(self):
        """Ask in which languages letters are read from pictures, and read them again."""
        self.view.commit()
        if not choose_languages(self):
            return
        for file in self.files:
            self.finder.forget(file.document)
            file.document.forget_read()
        self.view.forget_text()
        self.finder.page_shown()

    def _edited(self, message):
        self.say(message, 4000 if len(message) < 40 else 12000)
        self._draw_pages_again()
        self._sync()

    def _draw_pages_again(self):
        self.pages.refresh()
        if self.tab == worktabs.PAGES:
            self.grid_page.grid.refresh()
        if self.tab == worktabs.NOTES:
            self.notes_panel.show_notes(self.document)

    def _list_pages(self, chosen):
        """List the pages again after some came, went or moved."""
        self.pages.show_document(self.document, chosen[:1])
        if self.tab == worktabs.PAGES:
            self.grid_page.show_document(self.document, self.files.front.name, chosen)
        if self.tab == worktabs.NOTES:
            self.notes_panel.show_notes(self.document)

    # -- files -----------------------------------------------------------

    def _leave(self) -> bool:
        """Ask about unsaved work in every file. False means stay."""
        self.view.commit()
        return all(self._may_close(file) for file in self.files)

    def _may_close(self, file) -> bool:
        """Show a file with unsaved work and ask about it. False means keep it open."""
        if file is self.files.front:
            self.view.commit()
        if not file.document.dirty:
            return True
        self.show_file(file)
        box = QMessageBox(QMessageBox.Icon.Question, NAME, tr("บันทึกการแก้ไขใน {} ก่อนหรือไม่", file.name), parent=self)
        yes = box.addButton(tr("บันทึก"), QMessageBox.ButtonRole.AcceptRole)
        box.addButton(tr("ไม่บันทึก"), QMessageBox.ButtonRole.DestructiveRole)
        stay = box.addButton(tr("ยกเลิก"), QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(yes)
        box.exec()
        if box.clickedButton() is yes:
            return self.save()
        return box.clickedButton() is not stay

    def open(self):
        paths = QFileDialog.getOpenFileNames(self, tr("เปิดไฟล์"), last_folder(), tr(OPEN_FILTER))[0]
        self.open_files(paths)

    def open_files(self, paths):
        for path in paths:
            self.load(path)

    def receive(self, paths):
        """Files that were opened outside the program, for instance with a double click."""
        self._waiting += paths
        self._open_waiting()

    def _open_waiting(self):
        if QApplication.activeModalWidget():
            QTimer.singleShot(500, self._open_waiting)  # let the person finish the open question first
            return
        paths, self._waiting = self._waiting, []
        self.open_files(paths)

    def come_forward(self):
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def load(self, path):
        """Open a file in a tab of its own, or go to its tab when it is open already."""
        opened = self.files.at(path)
        if opened and not opened.is_out_of_date():
            self.show_file(opened)
            return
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
        self._put_away()
        full = str(Path(path).resolve())
        place = next((n for p, n in recent_files() if p == full), 0)
        if opened:
            self.files.remove(opened)
        self._use(document)
        self.view.go_to(min(place, document.page_count - 1))
        remember_file(path, place)
        if not document.can_edit:
            self.statusBar().showMessage(tr("เจ้าของไฟล์นี้ไม่อนุญาตให้แก้ไข เปิดอ่านได้อย่างเดียว"), 10000)
        elif password:
            QMessageBox.information(self, NAME, tr("ไฟล์นี้มีรหัสผ่าน เมื่อบันทึกแล้ว ไฟล์ที่บันทึกจะไม่มีรหัสผ่าน"))

    def _use(self, document):
        self._put_away()
        self.files.add(document)
        self._show_document()
        self.view.fit_readable()
        self.view.go_to(0)

    def _put_away(self):
        """Finish the typing in the file in front and remember how it looks, before another one is shown."""
        if not self.document:
            return
        if self._shows_only_page:
            self.full_screen()
        self.view.commit()
        self.files.front.look = self._look()
        self._keep_place()

    def show_file(self, file):
        """Bring the tab of an open file to the front."""
        if file is self.files.front:
            self.show_work()  # it may lie behind the first screens
            return
        self._put_away()
        self.files.front = file
        self._show_document()
        if self.files.front is file and file.look:  # drawing lets the person choose yet another tab
            self._show_as(file.look)
            self.view.fit_again()
            self._keep_place()  # the file now comes first among the latest ones

    def close_file(self, file):
        if not self._may_close(file):
            return
        if file is self.files.front:
            self._put_away()
        self.finder.forget(file.document)
        neighbour = self.files.remove(file)
        if neighbour:
            self.show_file(neighbour)
        elif self.files.front:
            self.tabs.refresh()
        else:
            self._leave_document()

    def _leave_document(self):
        """Once the last file is closed, the first screen comes back."""
        self.find.leave()
        self.view.show_nothing()
        for pictures in (self.pages, self.grid_page):
            pictures.show_nothing()
        self.contents.clear()
        self.notes_panel.show_notes(None)
        self.statusBar().clearMessage()
        self.show_home()
        self.stack.setFocus()

    def _show_document(self):
        document = self.document
        self.stack.setCurrentIndex(WORK)
        self.find.leave()
        self.view.zoom = 1.0
        self.pages.clear()  # the old file's pages, before the new file is shown
        self.statusBar().clearMessage()
        self.view.set_mode(READ)
        self.view.show_document(document)
        self.contents.fill(document.contents())
        has_contents = self.contents.topLevelItemCount() > 0
        self.side.setTabVisible(1, has_contents)
        self.side.tabBar().setVisible(has_contents)
        self.side.setCurrentIndex(0)
        self.pages.show_document(document, [0])
        self.a_read.trigger()
        QApplication.processEvents()
        self.view.setFocus()

    def save(self) -> bool:
        self.view.commit()
        if not self.document.path:
            return self.save_as()
        return self._save_to(self.document.path)

    def save_as(self) -> bool:
        self.view.commit()
        path = self.document.path
        start = path.with_stem(tr("{} แก้ไขแล้ว", path.stem)) if path else Path(last_folder()) / tr("เอกสารใหม่.pdf")
        path, _ = QFileDialog.getSaveFileName(self, tr("บันทึกเป็นไฟล์ใหม่"), str(start), tr(PDF_FILTER))
        return bool(path) and self._save_to(path)

    def would_replace_open(self, path) -> bool:
        """Tell the person when a new file would replace one that is open in a tab."""
        if self.files.at(path):
            QMessageBox.warning(self, NAME, tr("ไฟล์นี้เปิดอยู่ ตั้งชื่อใหม่เพื่อเก็บไฟล์เดิมไว้"))
            return True
        return False

    def _save_to(self, path):
        if self.files.at(path) not in (None, self.files.front) and self.would_replace_open(path):
            return False
        try:
            self.document.save(path)
        except Exception as error:
            show_error(self, tr("บันทึกไม่สำเร็จ ไฟล์เดิมไม่ถูกเปลี่ยน"), error)
            return False
        self.files.front.note_saved()
        remember_folder(path)
        self.say(tr("บันทึกแล้ว: {}", path), 6000)
        self._sync()
        return True

    def merge(self, paths=()):
        if not paths and self.document and self.document.path and not self.document.dirty:
            paths = [str(self.document.path)]
        dialog = MergeDialog(self, paths, self.would_replace_open)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.load(dialog.target)
            self.say(tr("รวมไฟล์แล้ว: {}", dialog.target), 8000)

    def _dropped(self, paths):
        good = [p for p in paths if p.lower().endswith((".pdf", *pdf.IMAGE_TYPES))]
        other = [Path(p).name for p in paths if p not in good]
        if other:
            QMessageBox.information(self, NAME, tr("เปิดได้เฉพาะไฟล์ PDF และรูปภาพ ไฟล์เหล่านี้เปิดไม่ได้\n") + "\n".join(other[:8]))
        self.open_files(good)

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

    # -- pages -------------------------------------------------------------

    def marked_pages(self) -> list[int]:
        """The pages that the person has chosen in the grid or in the strip."""
        return (self.grid_page.grid if self.tab == worktabs.PAGES else self.pages).selected()

    def chosen_pages(self) -> list[int]:
        """The marked pages, or the page in view. In the grid no page is in view, so there may be none."""
        return self.marked_pages() or ([] if self.tab == worktabs.PAGES else [self.view.current()])

    def _with_chosen(self, work):
        """work(pages) with the chosen pages, or a word that some have to be chosen first."""
        pages = self.chosen_pages()
        if pages:
            work(pages)
        else:
            self.say(tr("คลิกเลือกหน้าที่ต้องการก่อน"))

    def apply_change(self, action, message, chosen=None):
        """Run action, which changes the document, and show the result or what went wrong. Then these pages are chosen."""
        self.view.commit()
        chosen = self.chosen_pages() if chosen is None else chosen
        try:
            action()
        except Exception as error:
            message = ""
            show_error(self, tr("ทำรายการนี้ไม่สำเร็จ"), error)
        self.view.show_document(self.document, True)
        self._list_pages(chosen)
        self.say(message, 4000)
        self._sync()

    def _reorder(self, order, moved):
        self.apply_change(lambda: self.document.reorder(order), tr("ย้ายหน้าแล้ว"), moved)

    def _page_menu(self, pictures, place):
        if self.document and self.document.can_edit:
            menu = QMenu(self)
            menu.addActions([self.a_rotate, self.a_blank, self.a_insert, self.a_extract, self.a_drop])
            menu.exec(pictures.mapToGlobal(place))

    def choose_every_page(self):
        """Choose all pages, or none when all are chosen."""
        self._show_tab(worktabs.PAGES)
        grid = self.grid_page.grid
        grid.clearSelection() if len(grid.selected()) == grid.count() else grid.selectAll()

    def rotate_pages(self):
        self._with_chosen(lambda pages: self.apply_change(lambda: self.document.rotate_pages(pages, 90), tr("หมุนหน้าแล้ว")))

    def insert_blank(self):
        at = self._after_chosen()
        self.apply_change(lambda: self.document.insert_blank(at), tr("เพิ่มหน้าว่างแล้ว {}", undo_hint()), [at])

    def _after_chosen(self) -> int:
        """New pages go after the chosen ones, or at the end."""
        chosen = self.chosen_pages()
        return chosen[-1] + 1 if chosen else self.document.page_count

    def delete_pages(self):
        self._with_chosen(self._delete)

    def _delete(self, chosen):
        if len(chosen) >= self.document.page_count:
            QMessageBox.information(self, NAME, tr("ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า"))
            return
        after = [] if self.tab == worktabs.PAGES else [min(chosen[0], self.document.page_count - len(chosen) - 1)]
        self.apply_change(lambda: self.document.delete_pages(chosen), tr("ลบ {} หน้าแล้ว {}", len(chosen), undo_hint()), after)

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
            at = self._after_chosen()
            self.apply_change(lambda: self.document.insert_file(path, at, password), tr("แทรกไฟล์แล้ว"))

    def extract(self):
        self.view.commit()
        self._with_chosen(self._extract)

    def _extract(self, chosen):
        path, _ = QFileDialog.getSaveFileName(self, tr("แยก {} หน้าเป็นไฟล์ใหม่", len(chosen)),
                                              str(Path(last_folder()) / tr("หน้าที่แยก.pdf")), tr(PDF_FILTER))
        if path and not self.would_replace_open(path):
            try:
                self.document.extract_pages(chosen, path)
                self.say(tr("แยกหน้าแล้ว: {}", path), 6000)
            except Exception as error:
                show_error(self, tr("แยกหน้าไม่สำเร็จ"), error)

    # -- additions to a page -----------------------------------------------

    def add_image(self):
        """A picture from this computer, to be dragged to its place."""
        path = ask_picture(self, tr("เลือกรูปที่จะเพิ่ม"))
        if not path:
            return
        image = read_picture(path)
        if image is None:
            self.say(tr("เปิดรูปนี้ไม่ได้ ลองใช้ไฟล์ PNG หรือ JPG"))
            return
        self.work_with(self.a_select)
        self.view.start_placing(image, tr("เพิ่มรูปแล้ว {}", undo_hint()), PICTURE)

    def add_signature(self, way=SignatureDialog.FROM_PICTURE):
        """Make a signature. It is then the chosen one, and a click puts it on the page."""
        self.a_place.trigger()
        dialog = SignatureDialog(self, way)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.sign_panel.refresh(None if dialog.keep() else dialog.picture())

    def ask_link_target(self) -> str | int | None:
        dialog = LinkDialog(self, self.document.page_count)
        return dialog.target() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def add_note(self, number, x, y):
        dialog = NoteDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.view.change_page(lambda additions: additions.add_remark(number, (x, y), dialog.text()), tr("เพิ่มโน้ตแล้ว"))

    def change_note(self, number, remark):
        dialog = NoteDialog(self, remark.text)
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.text() != remark.text:
            self.view.change_page(lambda additions: additions.change_remark(number, remark, dialog.text()), tr("แก้โน้ตแล้ว"))

    def remove_note(self, number, remark):
        self.view.change_page(lambda additions: additions.remove_remark(number, remark), tr("ลบโน้ตแล้ว {}", undo_hint()))

    # -- undo and closing --------------------------------------------------

    def _time_travel(self, step):
        before = self.document.page_order()
        step()
        self.view.show_document(self.document, True)
        if self.document.page_order() != before:
            self._list_pages([self.view.current()] if self.tab != worktabs.PAGES else [])
        self._draw_pages_again()
        self._sync()

    def undo(self):
        if self.view.placement and self._put_back():
            return
        if self.view.field and self.view.field.take_back():
            return
        if self.view.editor:
            self.view.editor.document().undo()
        elif self.document and self.document.can_undo:
            self._time_travel(self.document.undo)

    def _put_back(self) -> bool:
        """Let go of the picture in hand. True when that undid something: it was new, or it had been moved."""
        undone = self.view.placement.changed or not self.view.lifted
        self.view.cancel()
        return undone

    def redo(self):
        if self.view.editor:
            self.view.editor.document().redo()
        elif self.document and self.document.can_redo:
            self._time_travel(self.document.redo)

    def is_typing(self) -> bool:
        """Whether something is open on the page that the person has not finished."""
        return bool(self.view.editor or self.view.placement or self.view.field)

    def leave_for_update(self) -> bool:
        """Finish the open work first, so that nothing is left to ask once the installer waits."""
        return self._leave()

    def close_for_update(self):
        self._updating = True
        self.close()

    def closeEvent(self, event):
        if self._updating or self._leave():
            self._keep_place()
            self.finder.stop()
            event.accept()
        else:
            event.ignore()

    # -- reading ---------------------------------------------------------

    def _keep_place(self):
        if self.document and self.document.path:
            remember_file(self.document.path, self.view.current())
            remember_page_count(self.document.path, self.document.page_count)

    def _fill_file_menu(self):
        """The menu at the left: everything that is about whole files."""
        menu = self.file_menu
        menu.clear()
        menu.addAction(self.a_open)
        recent = [path for path, _ in recent_files() if Path(path).exists()][:8]
        latest = menu.addMenu(icon("clock"), tr("เปิดล่าสุด"))
        latest.setEnabled(bool(recent))
        for path in recent:
            latest.addAction(Path(path).name.replace("&", "&&"), lambda path=path: self.load(path)).setToolTip(path)
        for actions in ((self.a_save, self.a_save_as), (self.a_print,), (self.a_home, self.a_settings), (self.a_close,)):
            menu.addSeparator()
            menu.addActions(actions)
        if SYSTEM.can_choose_default_program:
            menu.insertAction(self.a_close, self.a_default)
            menu.insertSeparator(self.a_close)

    def search(self):
        """The search box is above the pages, not above the grid."""
        if self.tab == worktabs.PAGES:
            self.open_tab(worktabs.VIEW)
        self.find.enter()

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
            is_picture = signature[1].kind != SIGNATURE
            menu.addAction(icon("hand"), tr("ย้ายหรือปรับขนาดรูป") if is_picture else tr("ย้ายหรือปรับขนาดลายเซ็น"), lambda: v.lift(*signature))
            menu.addAction(icon("delete"), tr("ลบรูป") if is_picture else tr("ลบลายเซ็น"), lambda: v.remove_signature(*signature))
        marked = self.document.can_edit and v.highlight_under(point)
        if marked:
            menu.addAction(icon("unmark"), tr("ยกเลิกไฮไลต์"), lambda: v.remove_highlight(*marked))
        if self.document.can_edit:
            self._offer_additions(menu, point)
        if self.document.can_edit and v.mode in (READ, SELECT) and v.text_under(point):
            menu.addAction(icon("edit"), tr("แก้ไขข้อความนี้"), lambda: v.edit_at(point))
        menu.addSeparator()
        menu.addActions([self.a_find, self.a_print, self.a_full])
        menu.exec(v.viewport().mapToGlobal(point))

    def _offer_additions(self, menu, point):
        """What can be done with the note, shape or link under the mouse."""
        view = self.view
        note = view.thing_under(point, lambda page, pos: page.remark_at(pos))
        if note:
            menu.addAction(icon("note"), tr("แก้โน้ต"), lambda: self.change_note(*note))
            menu.addAction(icon("delete"), tr("ลบโน้ต"), lambda: self.remove_note(*note))
        shape = view.thing_under(point, view.shape_at)
        if shape:
            menu.addAction(icon("delete"), tr("ลบรูปทรง"), lambda: view.remove_shape(*shape))
        link = view.thing_under(point, lambda page, pos: page.link_at(pos))
        if link:
            menu.addAction(icon("delete"), tr("ลบลิงก์"), lambda: view.remove_link(link[0], link[1][0]))

    def copy(self):
        if not self.view.chosen:
            return
        if not self.document.can_copy:
            self.say(tr("เจ้าของไฟล์นี้ไม่อนุญาตให้คัดลอกข้อความ"), 6000)
            return
        QApplication.clipboard().setText(self.view.chosen_text())
        self.say(tr("คัดลอกแล้ว"), 3000)

    def print(self):
        self.view.commit()
        if not printing.printer_names():
            QMessageBox.information(self, NAME, tr("ไม่พบเครื่องพิมพ์ในเครื่องนี้\n"
                                                   "เพิ่มเครื่องพิมพ์ใน การตั้งค่า ของ {} ก่อน แล้วลองอีกครั้ง", SYSTEM.name))
            return
        dialog = printing.PrintDialog(self, self.document, self.view.current(), self.marked_pages(), self.files.front.name)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.run_print_job(dialog.job)

    def run_print_job(self, job):
        try:
            with ProgressWindow(self, tr("กำลังส่งไปเครื่องพิมพ์…"), job.side_count, 600) as progress:
                job.run(progress)
        except Exception as error:
            show_error(self, tr("พิมพ์ไม่สำเร็จ"), error)
            return
        self.say(tr("ยกเลิกการพิมพ์แล้ว") if progress.stopped else tr("ส่งไปพิมพ์แล้ว {} หน้า", job.page_count))

    def full_screen(self):
        """Show only the page on the whole screen, or go back.

        The system's own full screen, such as the green button of a Mac, keeps all tools: it is only a larger window.
        """
        on = self._shows_only_page = not self._shows_only_page
        whole_screen = Qt.WindowState.WindowFullScreen
        self.setWindowState(self.windowState() | whole_screen if on else self.windowState() & ~whole_screen)  # a maximised window stays so
        if on and self.tab == worktabs.PAGES:
            self.open_tab(worktabs.VIEW)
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

    def changeEvent(self, event):
        super().changeEvent(event)
        left = event.type() == QEvent.Type.WindowStateChange and not self.isFullScreen()
        if left and event.oldState() & Qt.WindowState.WindowFullScreen and self._shows_only_page:
            self.full_screen()  # left by a way of the system, so the tools come back too

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self._shows_only_page:
            self.full_screen()
        else:
            super().keyPressEvent(event)

    def default_program(self):
        SYSTEM.choose_default_program(self)


def _column(*widgets) -> QWidget:
    """Widgets below one another without gaps. The last one takes the room that is left."""
    whole = QWidget()
    column = QVBoxLayout(whole)
    column.setContentsMargins(0, 0, 0, 0)
    column.setSpacing(0)
    for widget in widgets:
        column.addWidget(widget, int(widget is widgets[-1]))
    return whole
