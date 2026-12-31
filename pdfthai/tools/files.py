"""Tools that make new files: merge, split, extract, protect."""
from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QLineEdit, QMessageBox, QRadioButton, QSpinBox

from .. import splitting
from ..language import tr
from ..messages import NAME, ProgressWindow
from ..pagescope import PageScope
from ..passworddialog import PasswordDialog
from ..protection import save_protected
from ..settings import last_folder, remember_folder
from ..tooldialog import ToolDialog
from .base import FILES, PAGES, Tool, ask_new_file, confirmed


class Merge(Tool):
    title, short, icon = "รวมไฟล์ PDF", "รวมไฟล์", "merge"
    kind = FILES
    description = "รวมหลายไฟล์เป็นไฟล์เดียว"
    needs_document = False

    def run(self, window):
        window.merge()


class SplitDialog(ToolDialog):
    def __init__(self, parent, page_count):
        super().__init__(parent, tr("แยกไฟล์"), tr("เลือกโฟลเดอร์…"),
                         tr("แบ่งเอกสารนี้เป็นหลายไฟล์\n"
                            "เลือกวิธีแบ่ง แล้วเลือกโฟลเดอร์ที่จะเก็บ"), "split")
        self._page_count = page_count
        self.every_few = QRadioButton(tr("แยกทุก"))
        self.by_ranges = QRadioButton(tr("แยกตามช่วงหน้า"))
        self.every_few.setChecked(True)
        self.pages_per_file = QSpinBox()
        self.pages_per_file.setRange(1, max(1, page_count - 1))
        self.pages_per_file.setSuffix(tr(" หน้า"))
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText(tr("เช่น 1-3, 4-6 ได้ 2 ไฟล์"))
        for box in (self.pages_per_file, self.ranges, self.every_few, self.by_ranges):
            box.setMinimumHeight(30)
        self.pages_per_file.valueChanged.connect(lambda: self.every_few.setChecked(True))
        self.ranges.textEdited.connect(lambda: self.by_ranges.setChecked(True))
        self.form.addRow(self.every_few, self.pages_per_file)
        self.form.addRow(self.by_ranges, self.ranges)
        self.outcome = self.add_note("")
        for signal in (self.pages_per_file.valueChanged, self.ranges.textChanged, self.every_few.toggled):
            signal.connect(self._show_outcome)
        self._show_outcome()

    def plan(self) -> splitting.SplitPlan:
        if self.every_few.isChecked():
            return splitting.EveryFewPages(self.pages_per_file.value())
        return splitting.ChosenRanges(self.ranges.text())

    def problem(self):
        try:
            self.plan().groups(self._page_count)
        except ValueError:
            return tr("ช่วงหน้าไม่ถูกต้อง เอกสารนี้มี {} หน้า ให้พิมพ์แบบนี้ 1-3, 4-6", self._page_count)
        return None

    def _show_outcome(self, *_):
        trouble = self.problem()
        self.outcome.setText(tr("เอกสารนี้มี {} หน้า", self._page_count) if trouble else
                             tr("จะได้ {} ไฟล์ ไฟล์เดิมไม่เปลี่ยน", len(self.plan().groups(self._page_count))))


class Split(Tool):
    title, short, icon = "แยกไฟล์ PDF", "แยกไฟล์", "split"
    kind = FILES
    description = "แบ่งไฟล์เดียวเป็นหลายไฟล์"

    def run(self, window):
        document = window.document
        if document.page_count < 2:
            QMessageBox.information(window, NAME, tr("เอกสารนี้มีหน้าเดียว จึงแยกเป็นหลายไฟล์ไม่ได้"))
            return
        dialog = SplitDialog(window, document.page_count)
        if not confirmed(dialog):
            return
        folder = QFileDialog.getExistingDirectory(window, tr("เลือกโฟลเดอร์ที่จะเก็บไฟล์"), last_folder())
        if not folder:
            return
        plan, stem = dialog.plan(), document.path.stem if document.path else tr("เอกสารใหม่")
        with ProgressWindow(window, tr("กำลังแยกไฟล์…"), len(plan.groups(document.page_count))) as progress:
            files = splitting.split(document, plan, folder, stem, progress)
        if files:
            remember_folder(files[0])
        window.tell_saved(tr("แยกได้ {} ไฟล์{}", len(files), tr(" แล้วหยุดตามที่กดยกเลิก") if progress.stopped else ''), folder)


class ExtractDialog(ToolDialog):
    def __init__(self, parent, page_count, current, marked):
        super().__init__(parent, tr("แยกหน้า"), tr("บันทึกเป็นไฟล์ใหม่…"),
                         tr("ระบุหน้าที่ต้องการ แล้วบันทึกหน้าเหล่านั้นเป็นไฟล์ใหม่ 1 ไฟล์"), "extract")
        self.scope = PageScope(page_count, current, marked, every_page=False)
        self.form.addRow(tr("หน้าที่ต้องการ"), self.scope)
        self.add_note(tr("ไฟล์เดิมไม่เปลี่ยน ยังมีครบทุกหน้า"))

    def problem(self):
        return self.scope.problem()


class ExtractPages(Tool):
    title, icon = "แยกหน้า", "extract"
    kind = PAGES
    description = "เก็บบางหน้าเป็นไฟล์ใหม่ 1 ไฟล์"

    def run(self, window):
        dialog = ExtractDialog(window, window.document.page_count, window.view.current(), window.marked_pages())
        if not confirmed(dialog):
            return
        path = ask_new_file(window, tr("บันทึกหน้าที่แยก"), tr("หน้าที่แยก"))
        if path:
            window.document.extract_pages(dialog.scope.pages(), path)
            window.tell_saved(tr("แยก {} หน้าเป็น {} แล้ว", len(dialog.scope.pages()), Path(path).name), Path(path).parent)


class SetPassword(Tool):
    title, icon = "ตั้งรหัสผ่าน", "lock"
    kind = FILES
    description = "ต้องใส่รหัสก่อนเปิดไฟล์"

    def run(self, window):
        dialog = PasswordDialog(window)
        if not confirmed(dialog):
            return
        path = ask_new_file(window, tr("บันทึกไฟล์ที่มีรหัสผ่าน"), tr("มีรหัสผ่าน"))
        if path:
            save_protected(window.document, dialog.protection(), path)
            window.tell_saved(tr("บันทึก {} พร้อมรหัสผ่านแล้ว", Path(path).name), Path(path).parent)
