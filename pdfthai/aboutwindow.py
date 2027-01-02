"""Windows that only tell something: what is new in this version, and what the program does with files and data."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QPushButton

from . import FORMER_NAME, LABEL, NAME
from .language import tr
from .parts import label
from .theme import px
from .tooldialog import ToolDialog

NEWS = (
    "ฟอนต์ใหม่ 12 แบบ รวม TH Sarabun New และฟอนต์ราชการ",
    "แก้ข้อความไทยได้ถูกต้องขึ้น ในไฟล์ที่เคยทำให้สระอำหรือวรรณยุกต์หาย",
    "วรรณยุกต์ไม่ทับสระอำ ในบรรทัดที่ขึ้นต้นด้วยอักษรอังกฤษ",
    "เมนูด้านซ้ายของหน้าแรกไม่ซ้อนกัน เมื่อหน้าต่างเตี้ย",
    "ดูวิธีสนับสนุนผู้พัฒนาได้ที่ปุ่มรูปหัวใจ และอีเมลติดต่ออยู่ในหน้าการตั้งค่า",
    "ไฟล์ PDF มีไอคอนรูปหมากับแมว เมื่อเลือกโปรแกรมนี้เป็นตัวเปิดไฟล์ PDF",
    "หน้าตาใหม่ทั้งโปรแกรม ตัวหนังสือและปุ่มใหญ่ขึ้น",
    "แต่ละแท็บทำงานเดียว หาเครื่องมือได้ง่ายขึ้น",
    "เครื่องมือใหม่: เพิ่มรูป เพิ่มลิงก์ วาดรูปทรง แปะโน้ต และกรอกแบบฟอร์ม",
    "ลากหน้าเพื่อเรียงใหม่ได้ในหน้าจอใหญ่",
    "ปักไฟล์โปรดไว้ที่หน้าแรกได้",
)

PRIVACY = (
    ("ไฟล์ของคุณ", "โปรแกรมเปิดและแก้ไฟล์ในเครื่องนี้ ไม่ส่งไฟล์หรือเนื้อหาในไฟล์ออกไปไหน"),
    ("สิ่งที่จำไว้ในเครื่อง", "รายการไฟล์ล่าสุดกับหน้าที่อ่านค้างไว้ ไฟล์โปรด ลายเซ็นที่คุณบันทึก และการตั้งค่า ล้างได้ในหน้าการตั้งค่า"),
    ("รหัสผ่าน", "โปรแกรมไม่เก็บรหัสผ่านของไฟล์ไว้ ถ้าลืมรหัส เราช่วยเปิดไฟล์ให้ไม่ได้"),
    ("เมื่อไรที่ใช้อินเทอร์เน็ต", "ตรวจหาและดาวน์โหลดเวอร์ชันใหม่จาก GitHub และดาวน์โหลดภาษาสำหรับอ่านไฟล์สแกนเมื่อคุณเลือกเพิ่ม "
     "GitHub จะเห็นที่อยู่อินเทอร์เน็ต (IP) ของเครื่องเหมือนตอนเปิดเว็บทั่วไป"),
    ("สถิติการใช้งาน", "โปรแกรมไม่เก็บและไม่ส่งสถิติการใช้งาน"),
)


class _Telling(ToolDialog):
    """A window with words and one button to close it."""

    def __init__(self, parent, title, intro, picture):
        super().__init__(parent, title, tr("ปิด"), intro, picture)
        self.stop.hide()

    def _tell(self, words, name="rowText"):
        words = label(words, name, wraps=True)
        words.setMinimumWidth(px(420))
        self.form.addRow(words)


class NewsWindow(_Telling):
    updateWanted = Signal()

    def __init__(self, parent):
        super().__init__(parent, tr("มีอะไรใหม่ใน {}", LABEL), "", "star")
        for news in (tr("เปลี่ยนชื่อจาก {} เป็น {}", FORMER_NAME, NAME), *map(tr, NEWS)):
            self._tell("•  " + news)
        look = QPushButton(tr("ตรวจหาเวอร์ชันใหม่"))
        look.setAutoDefault(False)
        look.clicked.connect(self._look)
        self.form.addRow(look)

    def _look(self):
        self.accept()
        self.updateWanted.emit()


class PrivacyWindow(_Telling):
    def __init__(self, parent):
        super().__init__(parent, tr("นโยบายความเป็นส่วนตัว"), "", "lock")
        for title, words in PRIVACY:
            self._tell(tr(title), "rowTitle")
            self._tell(tr(words))
