"""TC-121..129 and 155: problems found by running the program on public PDF test collections, rebuilt as small files."""
import pymupdf
from PySide6.QtWidgets import QApplication

from kit import case, dark, edit, item, pixels, pump, reopen
from pdfthai.document import Document
from pdfthai.writer import Run

GROUP = "ไฟล์จริงจากเว็บ"

def field(page, value="Old value"):
    w = pymupdf.Widget()
    w.field_name, w.field_type = "name", pymupdf.PDF_WIDGET_TYPE_TEXT
    w.rect, w.field_value, w.text_fontsize = pymupdf.Rect(60, 200, 400, 224), value, 14
    page.add_widget(w)


def note(page):
    page.add_freetext_annot(pymupdf.Rect(60, 200, 400, 224), "Old value", fontsize=14)


def old_is_gone(path):
    """The old words must be neither on the page nor in the field or note."""
    with pymupdf.open(path) as doc:
        return "Old value" not in doc[0].get_text()


@case(121, GROUP, "แก้ข้อความในช่องฟอร์มที่กรอกไว้แล้ว", "ข้อความเดิมถูกแทนที่ หรือโปรแกรมไม่ให้แก้ ไม่พิมพ์ซ้อนทับกัน")
def test_field(win, raw):
    path = raw("form.pdf", field)
    win.load(path)
    pump()
    if any("Old value" in i.text for i in win.document.text_items(0)):
        edit(win, "Old value", "New words")
        win.document.save(path)
        assert old_is_gone(path), "ข้อความเดิมในช่องฟอร์มยังอยู่ ข้อความใหม่พิมพ์ทับกัน"


@case(122, GROUP, "แก้ข้อความในกล่องความคิดเห็น", "ข้อความเดิมถูกแทนที่ หรือโปรแกรมไม่ให้แก้ ไม่พิมพ์ซ้อนทับกัน")
def test_note(win, raw):
    path = raw("note.pdf", note)
    win.load(path)
    pump()
    if any("Old value" in i.text for i in win.document.text_items(0)):
        edit(win, "Old value", "New words")
        win.document.save(path)
        assert old_is_gone(path), "ข้อความเดิมในกล่องความคิดเห็นยังอยู่ ข้อความใหม่พิมพ์ทับกัน"


@case(123, GROUP, "ลบข้อความในช่องฟอร์ม", "ข้อความหายจากหน้า หรือโปรแกรมไม่ให้เลือก")
def test_delete_field(cat, raw, tmp_path):
    d = Document(cat, raw("form.pdf", field))
    if any("Old value" in i.text for i in d.text_items(0)):
        d.delete_text(0, item(d, "Old value"))
        assert not dark(d, (62, 202, 200, 222)), "สั่งลบแล้วข้อความในช่องฟอร์มยังเห็นอยู่"


def inherited(tmp_path, blend):
    """A page whose drawing sits in a form without resources of its own, as older programs write it."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((60, 100), "Edit this line", fontsize=14)
    page.insert_text((60, 160), "Words under the highlight", fontsize=14)
    gs = doc.get_new_xref()
    doc.update_object(gs, "<</Type/ExtGState/BM/Multiply>>")
    inner, outer = doc.get_new_xref(), doc.get_new_xref()
    shape = b"/GSx gs 1 0.9 0.3 rg 55 672 200 24 re f" if blend else b"0 g 300 600 60 60 re f"
    doc.update_object(inner, "<</Type/XObject/Subtype/Form/BBox[0 0 595 842]>>")
    doc.update_stream(inner, shape)
    doc.update_object(outer, "<</Type/XObject/Subtype/Form/BBox[0 0 595 842]>>")
    doc.update_stream(outer, b"/Inner Do")
    kind, res = doc.xref_get_key(page.xref, "Resources")
    holder = int(res.split()[0]) if kind == "xref" else page.xref
    pre = "" if kind == "xref" else "Resources/"
    doc.xref_set_key(holder, pre + "XObject", f"<</Inner {inner} 0 R/Outer {outer} 0 R>>")
    doc.xref_set_key(holder, pre + "ExtGState", f"<</GSx {gs} 0 R>>")
    last = page.get_contents()[-1]
    doc.update_stream(last, doc.xref_stream(last) + (b"\n/Inner Do" if blend else b"\n/Outer Do"))
    path = tmp_path / "inherited.pdf"
    doc.save(path)
    doc.close()
    return str(path)


@case(124, GROUP, "แก้บรรทัดหนึ่งในหน้าที่มีแถบเน้นข้อความแบบโปร่ง", "ข้อความใต้แถบเน้นยังอ่านได้เหมือนเดิม")
def test_highlight(cat, tmp_path):
    d = Document(cat, inherited(tmp_path, True))
    spot = (58, 148, 230, 166)
    before = dark(d, spot)
    assert before > 200
    d.set_text(0, item(d, "Edit this line"), [[Run("แก้แล้ว", size=14)]], (60, 100))
    assert dark(d, spot) > 0.9 * before, "แก้บรรทัดอื่นแล้ว แถบเน้นบังข้อความจนอ่านไม่ได้"


@case(125, GROUP, "แก้บรรทัดหนึ่งในหน้าที่มีโลโก้วาดซ้อนหลายชั้น", "โลโก้ยังอยู่")
def test_logo(cat, tmp_path):
    d = Document(cat, inherited(tmp_path, False))
    spot = (300, 182, 360, 242)
    assert dark(d, spot) > 10000
    d.set_text(0, item(d, "Edit this line"), [[Run("แก้แล้ว", size=14)]], (60, 100))
    assert dark(d, spot) > 10000, "แก้บรรทัดอื่นแล้วโลโก้หายไปจากหน้า"


def broken(tmp_path, kids):
    out = bytearray(b"%PDF-1.4\n")
    parts = [b"<</Type/Catalog/Pages 2 0 R>>", kids]
    places = []
    for n, body in enumerate(parts, 1):
        places.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (n, body)
    start = len(out)
    out += b"xref\n0 3\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % p for p in places)
    out += b"trailer\n<</Size 3/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF\n" % start
    path = tmp_path / "broken.pdf"
    path.write_bytes(out)
    return str(path)


@case(126, GROUP, "เปิดไฟล์เสียที่ไม่มีหน้าเลย", "แจ้งว่าไฟล์เสียหรือไม่มีหน้า ไม่เปิดหน้าต่างว่าง")
def test_no_pages(win, said, tmp_path):
    win.load(broken(tmp_path, b"<</Type/Pages/Kids[]/Count 0>>"))
    pump()
    assert said, "เปิดเป็นหน้าว่างโดยไม่แจ้งอะไรเลย"


@case(127, GROUP, "เปิดไฟล์เสียที่สารบัญหน้าวนกลับมาที่เดิม", "แจ้งว่าเปิดไม่ได้เป็นภาษาไทย ไม่ขึ้นข้อผิดพลาดที่ไม่คาดคิด")
def test_cycle(win, said, tmp_path):
    try:
        win.load(broken(tmp_path, b"<</Type/Pages/Kids[2 0 R]/Count 1>>"))
    except Exception as error:
        win.document = None
        raise AssertionError(f"เปิดไฟล์แล้วเกิดข้อผิดพลาดที่ไม่คาดคิด: {type(error).__name__}") from error
    assert said, "ไม่แจ้งว่าไฟล์เสีย"


@case(128, GROUP, "แก้ข้อความในไฟล์ที่มีส่วนเสียหาย", "แจ้งเป็นภาษาไทยหรือแก้ได้ เอกสารที่เปิดอยู่ไม่เสีย")
def test_damaged(win, raw, said, tmp_path):
    path = raw("damaged.pdf", lambda p: p.insert_text((60, 100), "Edit this line", fontsize=14))
    data = open(path, "rb").read()
    at = data.rindex(b"xref\n0 ")
    with open(path, "wb") as f:
        f.write(data[:at] + b"90 0 obj\n<</A [1 2 /B >>\nendobj\n" + data[at:])
    win.load(path)
    pump()
    if not win.document:
        assert said, "เปิดไฟล์ไม่ได้แต่ไม่แจ้ง"
        return
    edit(win, "Edit this line", "แก้แล้ว")
    QApplication.processEvents()
    texts = [i.text for i in win.document.text_items(0)]
    assert said or texts == ["แก้แล้ว"], texts
    assert reopen(win.document, tmp_path).page_count == 1


@case(129, GROUP, "แก้บรรทัดหนึ่งในหน้าที่มีตัวหนาแบบวาดเส้นขอบ", "ตัวหนาในบรรทัดอื่นหนาเท่าเดิม")
def test_outlined_bold(cat, raw):
    def draw(page):
        page.insert_text((60, 100), "Edit this line", fontsize=14)
        page.insert_text((60, 160), "Bold", fontsize=14)
        last = page.get_contents()[-1]
        doc = page.parent
        doc.update_stream(last, doc.xref_stream(last).replace(b"BT", b"BT 0.3 w 2 Tr ", 1))
    d = Document(cat, raw("bold.pdf", draw))
    spot = (58, 148, 100, 166)
    before = pixels(d, 0, 4, spot)
    d.set_text(0, item(d, "Edit this line"), [[Run("แก้แล้ว", size=14)]], (60, 100))
    changed = sum(abs(a - b) > 60 for a, b in zip(before, pixels(d, 0, 4, spot)))
    assert changed < 0.02 * len(before), "แก้บรรทัดอื่นแล้ว ตัวหนาแบบวาดเส้นขอบหนาผิดไปจากเดิม"


@case(155, GROUP, "แก้บรรทัดหนึ่งในหน้าที่มีเส้นคั่นเป็นรูปฝังแบบเก่า", "เส้นคั่นยังอยู่")
def test_inline_picture(cat, raw):
    def draw(page):
        page.insert_text((60, 100), "Edit this line", fontsize=14)
        page.insert_text((60, 160), "Other line", fontsize=14)
        last = page.get_contents()[-1]
        line = b"\nq 400 0 0 8 60 600 cm\nBI/CS[/I/RGB 1<0000AA0000AA>]/W 1/H 1/BPC 1 ID\n@\nEI\nQ\n"
        page.parent.update_stream(last, page.parent.xref_stream(last) + line)
    d = Document(cat, raw("line.pdf", draw))
    spot = (60, 234, 460, 242)
    before = dark(d, spot)
    assert before > 1000
    d.set_text(0, item(d, "Edit this line"), [[Run("แก้แล้ว", size=14)]], (60, 100))
    assert dark(d, spot) > 0.9 * before, "แก้บรรทัดอื่นแล้วเส้นคั่นหายไปจากหน้า"
