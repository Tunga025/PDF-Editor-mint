"""Every command of the window: its name, picture, keys and what it does.

The buttons, the menus and the menu bar of a Mac all use these actions.
"""
from dataclasses import dataclass
from typing import Callable

from PySide6.QtGui import QAction, QActionGroup, QIcon, QKeySequence

from . import worktabs
from .icons import icon
from .language import LANGUAGES, current_language, tr
from .messages import undo_hint
from .pagetools import FillTool, LinkTool, MarkTool, NoteTool, PageTool, StampTool, TypeTool, date_tool
from .signature import SignatureDialog
from .signatures import SIGNATURE
from .system import SYSTEM
from .tools import TOOLS, AddWatermark, Merge, RemoveWatermark, SetPassword, Split
from .view import MARK, READ, SELECT, TEXT, TOOL


@dataclass(frozen=True)
class Way:
    """What the mouse does on a page once an action is chosen, and the tab where the action lives."""
    tab: str
    mode: str
    make_tool: Callable[[], PageTool | None] = lambda: None


class Actions:
    """Makes the actions as attributes of the window, so that a_save is window.a_save."""

    def __init__(self, window):
        self._window = window
        self._add_file_actions()
        self._add_tools()
        self._add_step_actions()
        self._add_ways()
        self._add_page_actions()
        self._add_note_actions()
        self._add_view_actions()
        self._add_program_actions()
        self._sort_by_need()

    def _add(self, name, text, slot, keys=None, tip=None, check=False, short="") -> QAction:
        window = self._window
        action = QAction(icon(name) if name else QIcon(), text, window)
        if keys:
            single = isinstance(keys, (str, QKeySequence.StandardKey))
            action.setShortcuts([QKeySequence(key) for key in ([keys] if single else keys)])
        shortcut = SYSTEM.shortcut_text(action.shortcut())
        action.setToolTip((tip or text) + (f" ({shortcut})" if shortcut else ""))
        action.setIconText(short or text)
        action.setCheckable(check)
        action.triggered.connect(lambda *_: slot())
        window.addAction(action)
        return action

    def _add_file_actions(self):
        w, keys = self._window, SYSTEM.shortcuts
        w.a_open = self._add("open", tr("เปิดไฟล์…"), w.open, "Ctrl+O")
        w.a_save = self._add("save", tr("บันทึก"), w.save, "Ctrl+S")
        w.a_save_as = self._add("save", tr("บันทึกเป็นไฟล์ใหม่…"), w.save_as, "Ctrl+Shift+S")
        w.a_print = self._add("print", tr("พิมพ์"), w.print, "Ctrl+P")
        w.a_close = self._add("close", tr("ปิดไฟล์นี้"), lambda: w.close_file(w.files.front), "Ctrl+W")
        w.a_next_file = self._add(None, tr("ไฟล์ถัดไป"), lambda: w.show_file(w.files.beside(1)), keys["next file"])
        w.a_previous_file = self._add(None, tr("ไฟล์ก่อนหน้า"), lambda: w.show_file(w.files.beside(-1)), keys["previous file"])

    def _add_tools(self):
        """One action for each tool that has work of its own."""
        w, keys = self._window, SYSTEM.shortcuts
        own_keys = {Merge: keys["merge"], RemoveWatermark: keys["remove watermark"]}
        w.tool_actions = {type(tool): self._add(tool.icon, tr(tool.title), lambda tool=tool: tool.start(w), own_keys.get(type(tool)),
                                                tr(tool.description), short=tr(tool.short or tool.title))
                          for tool in TOOLS}
        w.a_merge, w.a_mark, w.a_stamp, w.a_split, w.a_password = (
            w.tool_actions[kind] for kind in (Merge, RemoveWatermark, AddWatermark, Split, SetPassword))

    def _add_step_actions(self):
        w, keys = self._window, SYSTEM.shortcuts
        w.a_undo = self._add("undo", tr("เลิกทำ"), w.undo, "Ctrl+Z")
        w.a_redo = self._add("redo", tr("ทำซ้ำ"), w.redo, ["Ctrl+Y", "Ctrl+Shift+Z"])
        w.a_find = self._add("find", tr("ค้นหา"), w.search, "Ctrl+F")
        w.a_next = self._add(None, tr("ผลถัดไป"), lambda: w.view.step_hit(1), keys["next"])
        w.a_prev = self._add(None, tr("ผลก่อนหน้า"), lambda: w.view.step_hit(-1), keys["previous"])
        w.a_delete = self._add("delete", tr("ลบที่เลือก"), w.view.delete_selection, tip=tr("ลบข้อความที่เลือกไว้"))

    def _add_ways(self):
        """The actions of which one is chosen: they say what the mouse does on the pages."""
        w, keys = self._window, SYSTEM.shortcuts
        put = tr("ใส่ลายเซ็นแล้ว {}", undo_hint())
        ways = (
            ("a_read", "read", tr("อ่าน"), keys["read"], tr("ลากเพื่อเลือกข้อความ คลิกลิงก์ คลิกขวาเพื่อแก้ไข"), Way(worktabs.VIEW, READ)),
            ("a_select", "edit", tr("แก้ข้อความ"), keys["select"], tr("คลิกที่คำแล้วพิมพ์แทนได้เลย กด Delete เพื่อลบ ลากเพื่อย้าย"),
             Way(worktabs.EDIT, SELECT)),
            ("a_text", "text", tr("เพิ่มข้อความ"), keys["text"], tr("คลิกบนหน้าแล้วพิมพ์"), Way(worktabs.EDIT, TEXT)),
            ("a_link", "link", tr("เพิ่มลิงก์"), None, tr("ลากกรอบ แล้วเลือกว่าคลิกแล้วไปไหน"),
             Way(worktabs.EDIT, TOOL, lambda: LinkTool(w.ask_link_target))),
            ("a_shape", "shapes", tr("วาดรูปทรง"), None, tr("เลือกรูปทรง สีและความหนา แล้วลากบนหน้า"),
             Way(worktabs.EDIT, TOOL, lambda: w.shape_menu.tool())),
            ("a_fill", "field", tr("กรอกช่อง"), None, tr("คลิกช่องของแบบฟอร์มแล้วพิมพ์"), Way(worktabs.FILL, TOOL, FillTool)),
            ("a_type", "text", tr("พิมพ์ตรงไหนก็ได้"), None, tr("สำหรับแบบฟอร์มที่ไม่มีช่องให้คลิก"),
             Way(worktabs.FILL, TOOL, lambda: TypeTool(tr("คลิกตรงที่จะกรอก แล้วพิมพ์")))),
            ("a_check", "check", tr("เครื่องหมายถูก"), None, tr("คลิกบนหน้าเพื่อใส่เครื่องหมายถูก"), Way(worktabs.FILL, TOOL, lambda: MarkTool("check"))),
            ("a_cross", "close", tr("กากบาท"), None, tr("คลิกบนหน้าเพื่อใส่กากบาท"), Way(worktabs.FILL, TOOL, lambda: MarkTool("cross"))),
            ("a_date", "calendar", tr("ใส่วันที่"), None, tr("คลิกบนหน้าเพื่อใส่วันที่ของวันนี้"), Way(worktabs.FILL, TOOL, date_tool)),
            ("a_place", "sign", tr("วางลายเซ็น"), None, tr("เลือกลายเซ็น แล้วคลิกตรงที่จะวาง"),
             Way(worktabs.SIGN, TOOL, lambda: StampTool(w.sign_panel.picture, SIGNATURE, put))),
            ("a_highlight", "highlight", tr("ไฮไลต์"), keys["highlight"], tr("ลากทับข้อความเพื่อไฮไลต์ คลิกไฮไลต์เดิมเพื่อเปลี่ยนสี"),
             Way(worktabs.HIGHLIGHT, MARK)),
            ("a_note", "note", tr("เพิ่มโน้ต"), None, tr("คลิกบนหน้าเพื่อแปะโน้ต"), Way(worktabs.NOTES, TOOL, NoteTool)),
        )
        group = QActionGroup(w)
        w.ways = {}
        for name, picture, words, key, tip, way in ways:
            action = self._add(picture, words, lambda name=name: w.work_with(getattr(w, name)), key, tip, check=True)
            setattr(w, name, action)
            group.addAction(action)
            w.ways[action] = way
        w.a_read.setChecked(True)
        w.mode_actions = {READ: w.a_read, SELECT: w.a_select, TEXT: w.a_text, MARK: w.a_highlight}
        w.a_image = self._add("image", tr("เพิ่มรูป"), w.add_image, tip=tr("เลือกรูปจากเครื่องมาวางบนหน้า"))
        for name, picture, words, way in (("a_signature_picture", "upload", tr("เพิ่มรูปลายเซ็น"), SignatureDialog.FROM_PICTURE),
                                          ("a_draw_signature", "pen", tr("วาดลายเซ็น"), SignatureDialog.DRAWN),
                                          ("a_type_signature", "text", tr("พิมพ์ชื่อ"), SignatureDialog.TYPED)):
            setattr(w, name, self._add(picture, words, lambda way=way: w.add_signature(way)))

    def _add_page_actions(self):
        w = self._window
        w.a_arrange = self._add("pages", tr("จัดการหน้า"), lambda: w.open_tab(worktabs.PAGES))
        w.a_every_page = self._add("check", tr("เลือกทุกหน้า"), w.choose_every_page, tip=tr("กดอีกครั้งเพื่อเลิกเลือก"))
        w.a_rotate = self._add("rotate", tr("หมุนหน้า"), w.rotate_pages, "Ctrl+R", tr("หมุนหน้าที่เลือกไปทางขวา"))
        w.a_drop = self._add("delete", tr("ลบหน้า"), w.delete_pages, tip=tr("ลบหน้าที่เลือก"))
        w.a_blank = self._add("blank", tr("เพิ่มหน้าว่าง"), w.insert_blank, tip=tr("เพิ่มหน้าว่างต่อจากหน้าที่เลือก"))
        w.a_insert = self._add("insert", tr("แทรกไฟล์ PDF…"), w.insert_file, tip=tr("เอาหน้าจากไฟล์อื่นมาต่อจากหน้าที่เลือก"), short=tr("แทรกไฟล์"))
        w.a_extract = self._add("extract", tr("แยกหน้าเป็นไฟล์ใหม่…"), w.extract)

    def _add_note_actions(self):
        w = self._window
        w.a_change_note = self._add("edit", tr("แก้โน้ต"), lambda: w.change_note(*w.notes_panel.chosen()))
        w.a_remove_note = self._add("delete", tr("ลบโน้ต"), lambda: w.remove_note(*w.notes_panel.chosen()))

    def _add_view_actions(self):
        w, keys = self._window, SYSTEM.shortcuts
        w.a_in = self._add("in", tr("ขยาย"), lambda: w.view.set_zoom(w.view.zoom * 1.2), ["Ctrl++", "Ctrl+="])
        w.a_out = self._add("out", tr("ย่อ"), lambda: w.view.set_zoom(w.view.zoom / 1.2), "Ctrl+-")
        w.a_fit = self._add("wide", tr("พอดีความกว้าง"), w.view.fit_width, "Ctrl+0")
        w.a_fit_page = self._add("whole", tr("พอดีหน้า"), w.view.fit_page, "Ctrl+9")
        w.a_full = self._add("full", tr("เต็มจอ"), w.full_screen, keys["full screen"])

    def _add_program_actions(self):
        w = self._window
        w.a_home = self._add("home", tr("หน้าแรก"), w.show_home)
        w.a_settings = self._add("gear", tr("การตั้งค่า"), w.show_settings, "Ctrl+,")
        w.a_default = self._add(None, tr("ตั้งเป็นโปรแกรมเปิด PDF หลัก…"), w.default_program)
        w.a_reading = self._add(None, tr("ภาษาที่อ่านจากภาพ…"), w.choose_reading_languages)
        w.language_actions = [self._language(code, name) for code, name in LANGUAGES.items()]

    def _language(self, code, name):
        action = QAction(name, self._window, checkable=True, checked=code == current_language())
        action.triggered.connect(lambda *_: self._window.change_language(code))
        return action

    def _sort_by_need(self):
        """Which actions need a document, and which of them one that may be changed."""
        w = self._window
        w.edit_actions = [w.a_save, w.a_save_as, w.a_image, w.a_signature_picture, w.a_draw_signature, w.a_type_signature,
                          w.a_rotate, w.a_drop, w.a_blank, w.a_insert, w.a_extract, w.a_change_note, w.a_remove_note,
                          *(action for action in w.ways if action is not w.a_read),
                          *(w.tool_actions[type(tool)] for tool in TOOLS if tool.needs_document)]
        w.doc_actions = [*w.edit_actions, w.a_read, w.a_print, w.a_find, w.a_next, w.a_prev, w.a_close, w.a_next_file, w.a_previous_file,
                         w.a_full, w.a_in, w.a_out, w.a_fit, w.a_fit_page, w.a_arrange, w.a_every_page]
