"""The tabs of the window: each is for one kind of work, with its buttons and what the mouse does first."""
from .language import tr
from .parts import label
from .ribbon import BigButton, Group

EDIT, PAGES, FILL, SIGN, PASSWORD, WATERMARK, HIGHLIGHT, NOTES, VIEW = (
    "edit", "pages", "fill", "sign", "password", "watermark", "highlight", "notes", "view")

TITLES = {EDIT: "แก้ไขข้อความ", PAGES: "จัดการหน้า", FILL: "กรอกข้อมูล", SIGN: "เซ็นชื่อ", PASSWORD: "รหัสผ่าน",
          WATERMARK: "ลายน้ำ", HIGHLIGHT: "ไฮไลต์", NOTES: "โน้ต", VIEW: "มุมมอง"}


def _group(name, *actions) -> Group:
    return Group(tr(name), *(BigButton(action) for action in actions))


def _edit(w):
    shape = BigButton(w.a_shape, w.shape_menu)
    return [_group("ข้อความ", w.a_select, w.a_text), w.format_bar.font_group, w.format_bar.paragraph_group,
            Group(tr("เพิ่มลงในหน้า"), BigButton(w.a_image), BigButton(w.a_link), BigButton(w.a_stamp), shape),
            w.format_bar.choice_group]


def _pages(w):
    return [_group("เลือก", w.a_every_page), _group("หน้าที่เลือก", w.a_rotate, w.a_drop, w.a_blank),
            _group("ไฟล์", w.a_split, w.a_merge, w.a_insert)]


def _fill(w):
    return [_group("กรอก", w.a_fill, w.a_type), _group("ใส่ลงในหน้า", w.a_check, w.a_cross, w.a_date)]


def _sign(w):
    return [_group("ลายเซ็น", w.a_place, w.a_signature_picture), _group("ทำลายเซ็นใหม่", w.a_draw_signature, w.a_type_signature)]


def _password(w):
    how = label(tr("เอารหัสออก: เปิดไฟล์ที่มีรหัส ใส่รหัสให้ถูก แล้วกด บันทึก\nไฟล์ที่บันทึกจะไม่มีรหัสอีก"), "cardText")
    return [_group("รหัสผ่าน", w.a_password), Group("", how)]


def _watermark(w):
    return [_group("ลายน้ำ", w.a_stamp, w.a_mark)]


def _highlight(w):
    return w.highlight_bar.groups


def _notes(w):
    return [_group("โน้ต", w.a_note), _group("โน้ตที่เลือก", w.a_change_note, w.a_remove_note)]


def _view(w):
    return [_group("ขนาด", w.a_in, w.a_out, w.a_fit, w.a_fit_page), _group("อ่าน", w.a_full, w.a_print)]


_GROUPS = {EDIT: _edit, PAGES: _pages, FILL: _fill, SIGN: _sign, PASSWORD: _password, WATERMARK: _watermark,
           HIGHLIGHT: _highlight, NOTES: _notes, VIEW: _view}


def fill_ribbon(ribbon, window):
    """Give every tab its page of buttons."""
    for key, groups in _GROUPS.items():
        ribbon.add_page(key, groups(window))
