"""Tools that make new files: merge, split, extract, compress, protect."""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QFileDialog, QLabel, QLineEdit, QMessageBox,
                               QRadioButton, QSpinBox, QVBoxLayout)

from .. import compression, splitting
from ..language import tr
from ..messages import NAME, ProgressWindow
from ..pagescope import PageScope
from ..protection import LONGEST_PASSWORD, Protection, save_protected
from ..settings import last_folder, remember_folder
from ..tooldialog import ToolDialog
from .base import FILES, PAGES, Tool, ask_new_file, confirmed


class NewDocument(Tool):
    title, icon = "เริ่มจากหน้าเปล่า", "blank"
    kind = PAGES
    description = "สร้างเอกสารเปล่าขึ้นมาใหม่\nแล้วพิมพ์ข้อความเอง"
    needs_document = False

    def run(self, window):
        window.new()


class Merge(Tool):
    title, icon = "รวมไฟล์", "merge"
    kind = FILES
    description = "นำ PDF หรือรูปหลายไฟล์\nมาต่อเป็นไฟล์เดียว"
    needs_document = False

    def run(self, window):
        window.merge()


class SplitDialog(ToolDialog):
    def __init__(self, parent, page_count):
        super().__init__(parent, tr("แยกไฟล์"), tr("เลือกโฟลเดอร์…"),
                         tr("แบ่งเอกสารนี้เป็นหลายไฟล์\n"
                            "เลือกวิธีแบ่ง แล้วเลือกโฟลเดอร์ที่จะเก็บ"))
        self._page_count = page_count
        self.every_few = QRadioButton(tr("แยกทุก"))
        self.by_ranges = QRadioButton(tr("แยกตามช่วงหน้า"))
        self.every_few.setChecked(True)
        self.pages_per_file = QSpinBox()
        self.pages_per_file.setRange(1, max(1, page_count - 1))
        self.pages_per_file.setSuffix(tr(" หน้า"))
        self.ranges = QLineEdit()
        self.ranges.setPlaceholderText(tr("เช่น 1-3, 4-6 ได้ 2 ไฟล์"))
        for box in (self.pages_per_file, self.ranges):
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
    title, icon = "แยกไฟล์", "split"
    kind = FILES
    description = "แบ่งไฟล์เดียวเป็นหลายไฟล์\nเช่น ไฟล์ละ 1 หน้า"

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
                         tr("ระบุหน้าที่ต้องการ แล้วบันทึกหน้าเหล่านั้นเป็นไฟล์ใหม่ 1 ไฟล์"))
        self.scope = PageScope(page_count, current, marked, every_page=False)
        self.form.addRow(tr("หน้าที่ต้องการ"), self.scope)
        self.add_note(tr("ไฟล์เดิมไม่เปลี่ยน ยังมีครบทุกหน้า"))

    def problem(self):
        return self.scope.problem()


class ExtractPages(Tool):
    title, icon = "แยกหน้า", "extract"
    kind = PAGES
    description = "เลือกเฉพาะหน้าที่ต้องการ\nเก็บเป็นไฟล์ใหม่ 1 ไฟล์"

    def run(self, window):
        dialog = ExtractDialog(window, window.document.page_count, window.view.current(), window.pages.selected())
        if not confirmed(dialog):
            return
        path = ask_new_file(window, tr("บันทึกหน้าที่แยก"), tr("หน้าที่แยก"))
        if path:
            window.document.extract_pages(dialog.scope.pages(), path)
            window.tell_saved(tr("แยก {} หน้าเป็น {} แล้ว", len(dialog.scope.pages()), Path(path).name), Path(path).parent)


class CompressDialog(ToolDialog):
    def __init__(self, parent, size):
        super().__init__(parent, tr("บีบอัดไฟล์"), tr("บีบอัดไฟล์"),
                         tr("ทำให้ไฟล์เล็กลง ยิ่งเล็กมาก รูปในไฟล์ยิ่งคมชัดน้อยลง"))
        self._choices = QButtonGroup(self)
        for number, level in enumerate(compression.LEVELS):
            button, hint = QRadioButton(tr(level.title)), QLabel(tr(level.hint))
            hint.setObjectName("quiet")
            hint.setContentsMargins(26, 0, 0, 0)
            self._choices.addButton(button, number)
            pair = QVBoxLayout()
            pair.setSpacing(0)
            pair.addWidget(button)
            pair.addWidget(hint)
            self.form.addRow(pair)
        self._choices.button(1).setChecked(True)
        self.add_note(tr("ขนาดตอนนี้ {}\n"
                         "โปรแกรมจะบันทึกเป็นไฟล์ใหม่ ไฟล์เดิมไม่เปลี่ยน", compression.readable_size(size)))

    def choose(self, number):
        self._choices.button(number).setChecked(True)

    def level(self) -> compression.CompressionLevel:
        return compression.LEVELS[self._choices.checkedId()]

    def problem(self):
        return None


class Compress(Tool):
    title, icon = "บีบอัดไฟล์", "compress"
    kind = FILES
    description = "ทำให้ขนาดไฟล์เล็กลง\nส่งต่อได้ง่ายขึ้น"

    def run(self, window):
        before = compression.current_size(window.document)
        dialog = CompressDialog(window, before)
        if not confirmed(dialog):
            return
        data = self._work(window, dialog.level())
        if len(data) >= before:
            QMessageBox.information(window, NAME, tr("ไฟล์นี้เล็กอยู่แล้ว บีบอัดแบบนี้ไม่ทำให้เล็กลง จึงไม่ได้สร้างไฟล์ใหม่"))
            return
        path = ask_new_file(window, tr("บันทึกไฟล์ที่บีบอัด"), tr("บีบอัด"))
        if path:
            compression.write(data, path)
            sizes = tr("{} เหลือ {}", compression.readable_size(before), compression.readable_size(len(data)))
            window.tell_saved(tr("บีบอัดแล้ว จาก {} (ลดลง {}%)", sizes, round(100 - 100 * len(data) / before)), Path(path).parent)

    @staticmethod
    def _work(window, level):
        window.say(tr("กำลังบีบอัด ไฟล์ใหญ่อาจใช้เวลาสักครู่…"))
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        QApplication.processEvents()
        try:
            return compression.compressed(window.document, level)
        finally:
            QApplication.restoreOverrideCursor()
            window.say("")


class PasswordDialog(ToolDialog):
    def __init__(self, parent):
        super().__init__(parent, tr("ใส่รหัสผ่าน"), tr("บันทึกเป็นไฟล์ใหม่…"),
                         tr("สร้างไฟล์ใหม่ที่ล็อกไว้ ทุกครั้งที่เปิด ต้องพิมพ์รหัสผ่านนี้"))
        self.password, self.again = self._secret_box(), self._secret_box()
        self.show_typed = QCheckBox(tr("แสดงรหัสผ่าน"))
        self.show_typed.toggled.connect(self._show_or_hide)
        self.may_print, self.may_copy, self.may_edit = QCheckBox(tr("พิมพ์")), QCheckBox(tr("คัดลอกข้อความ")), QCheckBox(tr("แก้ไข"))
        self.form.addRow(tr("รหัสผ่าน"), self.password)
        self.form.addRow(tr("พิมพ์อีกครั้ง"), self.again)
        self.form.addRow("", self.show_typed)
        self.form.addRow(tr("ผู้ที่เปิดไฟล์ทำได้"), self.may_print)
        for box in (self.may_copy, self.may_edit):
            self.form.addRow("", box)
        for box in (self.may_print, self.may_copy, self.may_edit):
            box.setChecked(True)
        self.add_note(tr("จดรหัสผ่านไว้ ถ้าลืม จะเปิดไฟล์ใหม่นี้ไม่ได้อีก\n"
                         "ไฟล์เดิมยังเปิดได้ตามปกติ"))

    @staticmethod
    def _secret_box():
        box = QLineEdit()
        box.setEchoMode(QLineEdit.EchoMode.Password)
        box.setMaxLength(LONGEST_PASSWORD)
        box.setMinimumHeight(32)
        return box

    def _show_or_hide(self, shown):
        for box in (self.password, self.again):
            box.setEchoMode(QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password)

    def protection(self) -> Protection:
        return Protection(self.password.text(), self.may_print.isChecked(), self.may_copy.isChecked(),
                          self.may_edit.isChecked())

    def problem(self):
        if self.password.text() != self.again.text():
            return tr("รหัสผ่านสองช่องไม่ตรงกัน")
        return self.protection().problem()


class SetPassword(Tool):
    title, icon = "ใส่รหัสผ่าน", "lock"
    kind = FILES
    description = "ล็อกไฟล์ไว้ คนที่จะเปิด\nต้องพิมพ์รหัสผ่านก่อน"

    def run(self, window):
        dialog = PasswordDialog(window)
        if not confirmed(dialog):
            return
        path = ask_new_file(window, tr("บันทึกไฟล์ที่มีรหัสผ่าน"), tr("มีรหัสผ่าน"))
        if path:
            save_protected(window.document, dialog.protection(), path)
            window.tell_saved(tr("บันทึก {} พร้อมรหัสผ่านแล้ว", Path(path).name), Path(path).parent)
