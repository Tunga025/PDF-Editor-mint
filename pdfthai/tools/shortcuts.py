"""Tools that only take the person to the right tab: the window has a button for each of them."""
from .base import FILES, PAGES, WORDS, Tool


class Shortcut(Tool):
    """Presses the button of the window with the same action."""

    def __init__(self, action, title, description, icon, kind=WORDS, changes_document=True):
        self._action = action
        self.title, self.description, self.icon, self.kind = title, description, icon, kind
        self.changes_document = changes_document

    def run(self, window):
        getattr(window, self._action).trigger()


PRINT = Shortcut("a_print", "พิมพ์", "สั่งพิมพ์ออกเครื่องพิมพ์", "print", FILES, changes_document=False)

SHORTCUTS = (
    Shortcut("a_text", "เพิ่มข้อความ", "พิมพ์ข้อความใหม่ลงบนหน้า", "text"),
    Shortcut("a_fill", "กรอกข้อมูล", "กรอกแบบฟอร์มและใส่วันที่", "field"),
    Shortcut("a_image", "เพิ่มรูป", "วางรูปจากเครื่องลงบนหน้า", "image"),
    Shortcut("a_link", "เพิ่มลิงก์", "คลิกแล้วเปิดเว็บหรือไปหน้าอื่น", "link"),
    Shortcut("a_shape", "วาดรูปทรง", "กรอบ วงรี เส้น และลูกศร", "shapes"),
    Shortcut("a_highlight", "ไฮไลต์", "ขีดสีทับข้อความสำคัญ", "highlight"),
    Shortcut("a_note", "โน้ต", "แปะข้อความเตือนไว้บนหน้า", "note"),
    Shortcut("a_arrange", "เรียงหน้าใหม่", "ลากหน้าเพื่อเปลี่ยนลำดับ", "pages", PAGES),
    Shortcut("a_insert", "แทรกไฟล์", "เอาหน้าจากไฟล์อื่นมาใส่", "insert", PAGES),
)
