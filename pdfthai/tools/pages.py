"""Tools that change the opened document: edit, sign, rotate, delete pages, watermarks."""
from PySide6.QtWidgets import QComboBox, QMessageBox

from ..language import tr
from ..system import SYSTEM
from .. import watermark
from ..messages import NAME, undo_hint, ProgressWindow
from ..pagescope import PageScope
from ..scans import is_scan
from ..stampdialog import StampDialog
from ..tooldialog import ToolDialog
from ..watermarkdialog import WatermarkDialog
from .base import PAGES, WORDS, Tool, confirmed


class Edit(Tool):
    title, icon = "แก้ข้อความ", "edit"
    kind = WORDS
    description = "แก้ ลบ หรือเพิ่มข้อความ"

    def run(self, window):
        window.a_select.trigger()


class Sign(Tool):
    title, icon = "เซ็นชื่อ", "sign"
    kind = WORDS
    description = "วางรูปลายเซ็นในเอกสาร"

    def run(self, window):
        window.a_place.trigger()
        if window.sign_panel.picture() is None:
            window.add_signature()


class RotateDialog(ToolDialog):
    TURNS = (("ตามเข็มนาฬิกา 90°", 90), ("ทวนเข็มนาฬิกา 90°", 270), ("กลับหัว 180°", 180))

    def __init__(self, parent, page_count, current, marked):
        super().__init__(parent, tr("หมุนหน้า"), tr("หมุน"), tr("เลือกทิศที่จะหมุน และหน้าที่ต้องการหมุน"), "rotate")
        self.turn = QComboBox()
        self.turn.setMinimumHeight(30)
        for title, degrees in self.TURNS:
            self.turn.addItem(tr(title), degrees)
        self.scope = PageScope(page_count, current, marked)
        self.form.addRow(tr("หมุน"), self.turn)
        self.form.addRow(tr("หน้า"), self.scope)

    def problem(self):
        return self.scope.problem()


class Rotate(Tool):
    title, icon = "หมุนหน้า", "rotate"
    kind = PAGES
    description = "แก้หน้าที่กลับหัวหรือตะแคง"

    def run(self, window):
        dialog = RotateDialog(window, window.document.page_count, window.view.current(), window.marked_pages())
        if not confirmed(dialog):
            return
        pages, degrees = sorted(set(dialog.scope.pages())), dialog.turn.currentData()
        window.apply_change(lambda: window.document.rotate_pages(pages, degrees), tr("หมุน {} หน้าแล้ว {}", len(pages), undo_hint()))


class DeleteDialog(ToolDialog):
    def __init__(self, parent, page_count, current, marked):
        super().__init__(parent, tr("ลบหน้า"), tr("ลบหน้า"),
                         tr("ระบุหน้าที่ไม่ต้องการ แล้วกด ลบหน้า\n"
                            "ถ้าลบผิด กด {} เพื่อเอาคืน", SYSTEM.undo_key), "delete")
        self.scope = PageScope(page_count, current, marked, every_page=False)
        self.form.addRow(tr("หน้าที่จะลบ"), self.scope)

    def problem(self):
        if self.scope.problem():
            return self.scope.problem()
        if len(set(self.scope.pages())) >= self.scope.page_count:
            return tr("ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า")
        return None


class DeletePages(Tool):
    title, icon = "ลบหน้า", "delete"
    kind = PAGES
    description = "ลบหน้าที่ไม่ต้องการออก"

    def run(self, window):
        dialog = DeleteDialog(window, window.document.page_count, window.view.current(), window.marked_pages())
        if not confirmed(dialog):
            return
        pages = sorted(set(dialog.scope.pages()))
        window.apply_change(lambda: window.document.delete_pages(pages), tr("ลบ {} หน้าแล้ว {}", len(pages), undo_hint()))


class AddWatermark(Tool):
    title, icon = "ใส่ลายน้ำ", "stamp"
    kind = WORDS
    description = "ใส่ข้อความจาง ๆ ทุกหน้า"

    def run(self, window):
        dialog = StampDialog(window, window.document, window.view.current(), window.marked_pages())
        if not confirmed(dialog):
            return
        stamp, pages, behind = dialog.stamp(), sorted(set(dialog.scope.pages())), dialog.is_behind()
        window.apply_change(lambda: window.document.add_watermark(stamp, pages, behind),
                            tr("ใส่ลายน้ำแล้ว {} หน้า {}", len(pages), undo_hint()))


class RemoveWatermark(Tool):
    title, icon = "ลบลายน้ำ", "watermark"
    kind = WORDS
    description = "ค้นหาลายน้ำแล้วลบออก"

    def run(self, window):
        document, here = window.document, window.view.current()
        with ProgressWindow(window, tr("กำลังหาลายน้ำ…"), document.page_count) as progress:
            marks = watermark.find(document, progress)
        if progress.stopped:
            return
        if not marks:
            QMessageBox.information(window, NAME, self._nothing_found(document, here))
            return
        dialog = WatermarkDialog(window, document, marks, here)
        if not confirmed(dialog):
            return
        chosen, pages = dialog.chosen(), dialog.pages()
        window.apply_change(lambda: document.remove_watermarks(chosen, pages), tr("ลบลายน้ำแล้ว {} หน้า {}", len(pages), undo_hint()))

    @staticmethod
    def _nothing_found(document, page_number):
        if is_scan(document, page_number):
            return (tr("หน้านี้เป็นภาพสแกน ถ้ามีลายน้ำ ลายน้ำเป็นภาพเดียวกับเนื้อหา จึงแยกออกมาลบไม่ได้"))
        return (tr("ไม่พบลายน้ำที่แยกออกจากเนื้อหาได้\n"
                   "ถ้ายังเห็นอยู่ ลองคลิกเลือกในโหมด แก้ไขข้อความ แล้วกด Delete"))
