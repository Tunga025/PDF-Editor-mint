"""Tools that change the opened document: edit, sign, rotate, delete pages, watermarks."""
from PySide6.QtWidgets import QComboBox, QMessageBox

from ..system import SYSTEM
from .. import watermark
from ..messages import NAME, UNDO_HINT, ProgressWindow
from ..pagescope import PageScope
from ..signature import SignatureDialog
from ..stampdialog import StampDialog
from ..tooldialog import ToolDialog
from ..watermarkdialog import WatermarkDialog
from .base import PAGES, WORDS, Tool, confirmed


class Edit(Tool):
    title, icon = "แก้ไขข้อความ", "select"
    kind = WORDS
    description = "แก้คำผิด ลบข้อความ\nหรือพิมพ์ข้อความเพิ่ม"

    def run(self, window):
        window.a_select.trigger()


class Sign(Tool):
    title, icon = "ใส่ลายเซ็น", "sign"
    kind = WORDS
    description = "เซ็นชื่อลงในเอกสาร\nวาด พิมพ์ หรือใช้รูปลายเซ็น"

    def run(self, window):
        dialog = SignatureDialog(window)
        if confirmed(dialog):
            window.view.start_placing(dialog.picture(), f"ใส่ลายเซ็นแล้ว {UNDO_HINT}")


class RotateDialog(ToolDialog):
    TURNS = (("ตามเข็มนาฬิกา 90°", 90), ("ทวนเข็มนาฬิกา 90°", 270), ("กลับหัว 180°", 180))

    def __init__(self, parent, page_count, current, marked):
        super().__init__(parent, "หมุนหน้า", "หมุน", "เลือกทิศที่จะหมุน และหน้าที่ต้องการหมุน")
        self.turn = QComboBox()
        self.turn.setMinimumHeight(30)
        for title, degrees in self.TURNS:
            self.turn.addItem(title, degrees)
        self.scope = PageScope(page_count, current, marked)
        self.form.addRow("หมุน", self.turn)
        self.form.addRow("หน้า", self.scope)

    def problem(self):
        return self.scope.problem()


class Rotate(Tool):
    title, icon = "หมุนหน้า", "rotate"
    kind = PAGES
    description = "หมุนหน้าที่ตะแคงหรือกลับหัว\nให้อ่านได้ตรง"

    def run(self, window):
        dialog = RotateDialog(window, window.document.page_count, window.view.current(), window.pages.selected())
        if not confirmed(dialog):
            return
        pages, degrees = sorted(set(dialog.scope.pages())), dialog.turn.currentData()
        window.apply_change(lambda: window.document.rotate_pages(pages, degrees), f"หมุน {len(pages)} หน้าแล้ว {UNDO_HINT}")


class DeleteDialog(ToolDialog):
    def __init__(self, parent, page_count, current, marked):
        super().__init__(parent, "ลบหน้า", "ลบหน้า",
                         f"บอกหน้าที่ไม่ต้องการ แล้วกด ลบหน้า\nถ้าลบผิด กด {SYSTEM.undo_key} เพื่อเอาคืน")
        self.scope = PageScope(page_count, current, marked, every_page=False)
        self.form.addRow("หน้าที่จะลบ", self.scope)

    def problem(self):
        if self.scope.problem():
            return self.scope.problem()
        if len(set(self.scope.pages())) >= self.scope.page_count:
            return "ลบทุกหน้าไม่ได้ เอกสารต้องเหลืออย่างน้อย 1 หน้า"
        return None


class DeletePages(Tool):
    title, icon = "ลบหน้า", "delete"
    kind = PAGES
    description = "เลือกหน้าที่ไม่ต้องการ\nแล้วลบออกจากเอกสาร"

    def run(self, window):
        dialog = DeleteDialog(window, window.document.page_count, window.view.current(), window.pages.selected())
        if not confirmed(dialog):
            return
        pages = sorted(set(dialog.scope.pages()))
        window.apply_change(lambda: window.document.delete_pages(pages), f"ลบ {len(pages)} หน้าแล้ว {UNDO_HINT}")


class AddWatermark(Tool):
    title, icon = "ใส่ลายน้ำ", "stamp"
    kind = WORDS
    description = "พิมพ์คำหรือใส่โลโก้จาง ๆ\nลงบนหน้าเอกสาร"

    def run(self, window):
        dialog = StampDialog(window, window.document, window.view.current(), window.pages.selected())
        if not confirmed(dialog):
            return
        stamp, pages, behind = dialog.stamp(), sorted(set(dialog.scope.pages())), dialog.is_behind()
        window.apply_change(lambda: window.document.add_watermark(stamp, pages, behind),
                            f"ใส่ลายน้ำแล้ว {len(pages)} หน้า {UNDO_HINT}")


class RemoveWatermark(Tool):
    title, icon = "ลบลายน้ำ", "watermark"
    kind = WORDS
    description = "ค้นหาลายน้ำแล้วลบออก\nดูตัวอย่างก่อนลบได้"

    def run(self, window):
        document, here = window.document, window.view.current()
        with ProgressWindow(window, "กำลังหาลายน้ำ…", document.page_count) as progress:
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
        window.apply_change(lambda: document.remove_watermarks(chosen, pages), f"ลบลายน้ำแล้ว {len(pages)} หน้า {UNDO_HINT}")

    @staticmethod
    def _nothing_found(document, page_number):
        if watermark.is_scan(document, page_number):
            return ("หน้านี้เป็นภาพสแกน ถ้ามีลายน้ำ ลายน้ำเป็นภาพเดียวกับเนื้อหา จึงแยกออกมาลบไม่ได้\n"
                    "ใช้ ลบพื้นที่ กับส่วนที่ไม่ทับข้อความได้")
        return ("ไม่พบลายน้ำที่แยกออกจากเนื้อหาได้\n"
                "ถ้ายังเห็นอยู่ ลองคลิกเลือกในโหมด แก้ข้อความ แล้วกด Delete หรือใช้ ลบพื้นที่")
