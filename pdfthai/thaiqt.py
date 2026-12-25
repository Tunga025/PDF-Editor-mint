"""Thai wording for the buttons and menus that Qt itself provides (Qt ships no Thai)."""
from PySide6.QtCore import QTranslator

from .language import THAI, current_language

_TEXT = {
    "OK": "ตกลง", "&OK": "ตกลง", "Cancel": "ยกเลิก", "&Cancel": "ยกเลิก", "Close": "ปิด", "&Close": "ปิด",
    "Save": "บันทึก", "&Save": "บันทึก", "Discard": "ไม่บันทึก", "Open": "เปิด",
    "&Yes": "ใช่", "&No": "ไม่ใช่", "Yes": "ใช่", "No": "ไม่ใช่",
    "Show Details...": "ดูรายละเอียด…", "Hide Details...": "ซ่อนรายละเอียด…",
    "&Undo": "เลิกทำ", "&Redo": "ทำซ้ำ", "Cu&t": "ตัด", "&Copy": "คัดลอก", "&Paste": "วาง",
    "About %1": "เกี่ยวกับ %1", "Preferences…": "การตั้งค่า…", "Services": "บริการ", "Hide %1": "ซ่อน %1",
    "Hide Others": "ซ่อนโปรแกรมอื่น", "Show All": "แสดงทั้งหมด", "Quit %1": "ออกจาก %1",
    "Delete": "ลบ", "Select All": "เลือกทั้งหมด", "&Select All": "เลือกทั้งหมด",
    "Copy &Link Location": "คัดลอกที่อยู่ลิงก์", "&Step up": "เพิ่มค่า", "Step &down": "ลดค่า",
    "Hu&e:": "เฉดสี:", "&Sat:": "ความอิ่มสี:", "&Val:": "ความสว่าง:", "&Red:": "แดง:", "&Green:": "เขียว:",
    "Bl&ue:": "น้ำเงิน:", "A&lpha channel:": "ความทึบ:", "&HTML:": "รหัสสี:", "&Basic colors": "สีพื้นฐาน",
    "&Custom colors": "สีที่กำหนดเอง", "&Add to Custom Colors": "เพิ่มในสีที่กำหนดเอง",
    "&Pick Screen Color": "ดูดสีจากหน้าจอ",
    "Cursor at %1, %2\nPress ESC to cancel": "ตำแหน่ง %1, %2\nกด Esc เพื่อยกเลิก",
}


class ThaiTranslator(QTranslator):
    def isEmpty(self):
        return False

    def translate(self, context, source, disambiguation=None, n=-1):
        return _TEXT.get(source) if current_language() == THAI else None
