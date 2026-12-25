"""TC-246..256: every letter that can be seen can be clicked and changed, or the program says why not."""
import io

import pymupdf
import pytest
from fontTools.ttLib import TTFont
from kit import case, click, pump
from PySide6.QtWidgets import QLabel
from test_f_tools import words

from pdfthai import app as ui

GROUP = "แก้ไขได้ทุกตัวอักษร"
SARABUN = str(ui.BUNDLED / "Sarabun-Regular.ttf")
SPOT = (100, 100, 340, 130)


def told(w):
    """What the window tells the person at this moment."""
    labels = [x.text() for x in w.findChildren(QLabel) if x.isVisible()]
    return " ".join([w.statusBar().currentMessage(), w.view.toolTip(), *labels])


def change(w, x, y, new):
    """Click, double-click, type over everything and finish, the way a person does."""
    w.a_select.trigger()
    click(w, x, y)
    pump()
    assert w.view.selection, "คลิกตัวอักษรที่มองเห็นแล้ว ไม่มีอะไรถูกเลือก"
    click(w, x, y, twice=True)
    pump()
    assert w.view.editor, "ดับเบิลคลิกแล้วไม่เปิดกล่องแก้ไข"
    cursor = w.view.editor.textCursor()
    cursor.select(cursor.SelectionType.Document)
    w.view.editor.setTextCursor(cursor)
    w.view.editor.insert_plain(new)
    w.done.click()
    pump()


def changed(w, tmp_path, old, new):
    w.document.save(tmp_path / "new.pdf")
    found = words(tmp_path / "new.pdf", 0)
    assert new in found and old not in found, found


def kept_or_printed(w, tmp_path):
    """The new text may stay in the field or become part of the page; the old one must be gone from both."""
    w.document.save(tmp_path / "new.pdf")
    values = " ".join(str(f.field_value) for f in pymupdf.open(tmp_path / "new.pdf")[0].widgets())
    found = values + " " + str(words(tmp_path / "new.pdf", 0))
    assert "NEWTEXT" in found and "OLDTEXT" not in found, found


def field(kind, value):
    def draw(page):
        page.insert_text((60, 60), "Form")
        box = pymupdf.Widget()
        box.field_type, box.field_name, box.rect = kind, "name", pymupdf.Rect(SPOT)
        if kind == pymupdf.PDF_WIDGET_TYPE_COMBOBOX:
            box.choice_values = ["OLDTEXT", "NEWTEXT"]
        box.field_value, box.text_fontsize = value, 16
        page.add_widget(box)
    return draw


@case(246, GROUP, "คลิกข้อความที่กรอกไว้ในช่องของแบบฟอร์ม แล้วพิมพ์ใหม่", "ข้อความในช่องเปลี่ยนตามที่พิมพ์")
def test_field(win, raw, tmp_path):
    win.load(raw("f.pdf", field(pymupdf.PDF_WIDGET_TYPE_TEXT, "OLDTEXT")))
    change(win, 120, 115, "NEWTEXT")
    kept_or_printed(win, tmp_path)


@case(247, GROUP, "คลิกข้อความในช่องตัวเลือก (รายการแบบเลื่อนลง) ของแบบฟอร์ม", "เปลี่ยนค่าได้")
def test_choice(win, raw, tmp_path):
    win.load(raw("f.pdf", field(pymupdf.PDF_WIDGET_TYPE_COMBOBOX, "OLDTEXT")))
    change(win, 120, 115, "NEWTEXT")
    kept_or_printed(win, tmp_path)


@case(248, GROUP, "คลิกข้อความที่โปรแกรมอื่นพิมพ์เพิ่มไว้เป็นกล่องข้อความ (FreeText)", "แก้ข้อความได้ และข้อความเดิมหายไป")
def test_typed_note(win, raw, tmp_path):
    def draw(page):
        page.add_freetext_annot(pymupdf.Rect(SPOT), "OLDTEXT", fontsize=16)
    win.load(raw("n.pdf", draw))
    change(win, 125, 112, "NEWTEXT")
    changed(win, tmp_path, "OLDTEXT", "NEWTEXT")


def in_group(page):
    inner = pymupdf.open()
    inner.new_page(width=240, height=40).insert_text((5, 25), "OLDTEXT", fontsize=16)
    page.show_pdf_page(pymupdf.Rect(100, 100, 340, 140), inner, 0)


def turned(page):
    page.insert_text((110, 125), "OLDTEXT", fontsize=16)
    page.set_rotation(90)


def one_letter(page):
    page.insert_text((118, 120), "O", fontsize=8)


@pytest.mark.parametrize("draw,old", [(in_group, "OLDTEXT"), (turned, "OLDTEXT"), (one_letter, "O")])
@case(249, GROUP, "คลิกข้อความในกลุ่ม ในหน้าที่หมุน และตัวอักษรเดี่ยวขนาดเล็ก", "แก้ได้ทุกแบบ")
def test_ordinary(win, raw, tmp_path, draw, old):
    win.load(raw("g.pdf", draw))
    box = win.document.text_items(0)[0].bbox
    change(win, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, "NEWTEXT")
    changed(win, tmp_path, old, "NEWTEXT")


def unreadable(page):
    """Thai text whose file doesn't say which letter each shape is, as many older programs write it."""
    page.insert_font(fontname="F0", fontfile=SARABUN)
    page.insert_text((105, 122), "ราคารวม", fontname="F0", fontsize=16)
    d = page.parent
    for number in range(1, d.xref_length()):
        if d.xref_get_key(number, "ToUnicode")[0] != "null":
            d.xref_set_key(number, "ToUnicode", "null")
        if d.xref_get_key(number, "FontFile2")[0] == "xref":
            stream = int(d.xref_get_key(number, "FontFile2")[1].split()[0])
            font = TTFont(io.BytesIO(d.xref_stream(stream)))
            del font["cmap"], font["post"]
            out = io.BytesIO()
            font.save(out)
            d.update_stream(stream, out.getvalue())


@case(250, GROUP, "เลือกข้อความไทยในไฟล์ที่ไม่ได้บอกว่ารูปไหนคือตัวอักษรอะไร", "กล่องแก้ไขแสดงคำเดิมที่อ่านออก หรือบอกว่าอ่านไม่ได้และต้องพิมพ์ใหม่")
def test_unreadable(win, raw):
    win.load(raw("u.pdf", unreadable))
    win.a_select.trigger()
    click(win, 120, 118)
    pump()
    assert win.view.selection, "คลิกแล้วไม่มีอะไรถูกเลือก"
    text = win.view.selection[1].text
    assert "ราคา" in text or "อ่าน" in told(win), f"กล่องแก้ไขแสดง {text!r} และโปรแกรมไม่บอกอะไร: {told(win)}"


def outlined(page):
    page.insert_text((60, 60), "Heading", fontsize=14)
    # A big "L" and "I" drawn as shapes, as design programs do when they turn text into outlines.
    for box in ((105, 104, 109, 124), (109, 120, 118, 124), (124, 104, 128, 124)):
        page.draw_rect(pymupdf.Rect(box), color=None, fill=(0, 0, 0))


def scanned(page):
    paper = pymupdf.open()
    paper.new_page(width=240, height=30).insert_text((5, 20), "OLDTEXT", fontsize=16)
    page.insert_text((60, 60), "Heading", fontsize=14)
    page.insert_image(pymupdf.Rect(SPOT), pixmap=paper[0].get_pixmap(dpi=200))


@pytest.mark.parametrize("draw", [outlined, scanned])
@case(251, GROUP, "คลิกตัวหนังสือที่เป็นรูปวาดหรือภาพสแกน ในหน้าที่มีข้อความจริงอยู่ด้วย",
      "โปรแกรมบอกเหตุผลที่เลือกไม่ได้ และบอกวิธีแก้")
def test_picture_of_text(win, raw, draw):
    win.load(raw("p.pdf", draw))
    win.a_select.trigger()
    pump()
    before = told(win)
    click(win, 107, 115)
    pump()
    assert win.view.selection or told(win) != before, "คลิกแล้วเงียบ ไม่มีคำอธิบาย"


def cut_off(page):
    """A long text in a narrow cell: the rest of it runs on, cut off, under the next cell's number."""
    page.insert_text((40, 118), "A long description that is cut off by the cell", fontsize=10)
    stream = page.get_contents()[0]
    d = page.parent
    d.update_stream(stream, b"q 40 700 60 40 re W n\n" + d.xref_stream(stream) + b"\nQ")
    page.insert_text((112, 121), "57", fontsize=10)


@case(252, GROUP, "คลิกตัวเลขในตาราง ที่มีข้อความยาวของช่องข้างๆ ซ่อนอยู่ข้างใต้", "เลือกตัวเลขที่มองเห็น ไม่ใช่ข้อความที่ถูกตัดซ่อนไว้")
def test_cut_off(win, raw):
    win.load(raw("c.pdf", cut_off))
    win.a_select.trigger()
    for y in (114, 115, 116, 117, 118, 119, 120):
        click(win, 117, y)
        pump()
        assert win.view.selection and win.view.selection[1].text.strip() == "57", \
            f"คลิกที่ 57 (y={y}) แต่ได้ {win.view.selection and win.view.selection[1].text!r}"


@case(253, GROUP, "กดแก้ไขข้อความในไฟล์ที่เจ้าของห้ามแก้ หลังเปิดไฟล์ไปแล้ว 10 วินาที", "ยังเห็นเหตุผลว่าทำไมแก้ไม่ได้")
def test_reason_stays(win, raw):
    win.load(raw("k.pdf", in_group, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="",
                 permissions=int(pymupdf.PDF_PERM_PRINT)))
    win.statusBar().clearMessage()
    pump()
    assert not win.a_select.isEnabled()
    reasons = told(win) + win.a_select.toolTip()
    assert "ไม่อนุญาต" in reasons, "ปุ่มแก้ไขข้อความเป็นสีเทา โดยไม่มีคำอธิบาย"


def own_font(page, description, letters):
    """Fill the page with letters in a font that is described by hand."""
    d = page.parent
    page.insert_text((60, 60), "x")
    d.update_object(page.get_fonts()[0][0], description)
    d.update_stream(page.get_contents()[0], b"BT /helv 20 Tf " + letters + b" ET")


def flat_font(page):
    """A font drawn by the file itself (Type 3) that states no height, as some printer drivers and TeX write it."""
    d = page.parent
    shape = d.get_new_xref()
    d.update_object(shape, "<<>>")
    d.update_stream(shape, b"600 0 0 0 500 700 d1 0 0 500 700 re f")
    own_font(page, "<</Type/Font/Subtype/Type3/FontBBox[0 0 0 0]/FontMatrix[.001 0 0 .001 0 0]/FirstChar 65/LastChar 65"
                   f"/Widths[600]/Encoding<</Differences[65/A]>>/CharProcs<</A {shape} 0 R>>>>", b"105 720 Td (AAA) Tj")


@case(254, GROUP, "คลิกกลางตัวอักษรของฟอนต์ที่ไฟล์ไม่ได้บอกความสูง (Type 3)", "เลือกและแก้ไขได้เหมือนข้อความอื่น")
def test_flat_font(win, raw, tmp_path):
    win.load(raw("t.pdf", flat_font))
    change(win, 110, 842 - 727, "NEWTEXT")
    changed(win, tmp_path, "AAA", "NEWTEXT")


def no_widths(page):
    """A font whose list of letter widths holds only zeros, with each letter put in its place."""
    letters = b" ".join(b"1 0 0 1 %d 720 Tm (%c) Tj" % (105 + 16 * n, c) for n, c in enumerate(b"OLD"))
    own_font(page, "<</Type/Font/Subtype/TrueType/BaseFont/Arial/FirstChar 65/LastChar 90/Encoding/WinAnsiEncoding"
                   f"/Widths[{'0 ' * 26}]>>", letters)


@case(255, GROUP, "คลิกตัวอักษรของฟอนต์ที่ไฟล์บอกความกว้างเป็น 0", "เลือกได้ทุกตัวที่มองเห็น")
def test_no_widths(win, raw):
    win.load(raw("w.pdf", no_widths))
    win.a_select.trigger()
    missed = []
    for n, letter in enumerate("OLD"):
        click(win, 105 + 16 * n + (3 if letter == "L" else 7), 842 - 721)
        pump()
        if not win.view.selection:
            missed.append(letter)
    assert not missed, f"คลิกแล้วเลือกไม่ได้: {missed}"


def thai_look(d, annotation, text):
    """Draw text in Sarabun as the look of a field or note, as Acrobat or Foxit stores it."""
    with pymupdf.open() as paper:
        inner = paper.new_page(width=240, height=30)
        inner.insert_font(fontname="F0", fontfile=SARABUN)
        inner.insert_text((4, 21), text, fontname="F0", fontsize=16)
        spare = d.new_page()
        form = spare.show_pdf_page(pymupdf.Rect(0, 0, 240, 30), paper, 0)
    inside = next(x[0] for x in spare.get_xobjects() if d.xref_get_key(x[0], "Resources/Font")[0] != "null" or x[0] != form)
    d.xref_set_key(annotation, "AP", f"<</N {inside} 0 R>>")
    d.delete_page(spare.number)


def thai_form(page):
    """A form that was filled in, with a remark typed on top in another program."""
    d = page.parent
    page.insert_font(fontname="F0", fontfile=SARABUN)
    page.insert_text((60, 60), "ชื่อผู้ป่วย", fontname="F0", fontsize=16)
    box = pymupdf.Widget()
    box.field_type, box.field_name, box.rect = pymupdf.PDF_WIDGET_TYPE_TEXT, "name", pymupdf.Rect(SPOT)
    box.field_value, box.text_fontsize = "น้ำทิพย์ ผู้รับจ้าง", 16
    page.add_widget(box)
    note = page.add_freetext_annot(pymupdf.Rect(100, 200, 340, 230), "ได้รับเงินแล้ว", fontsize=16)
    looks = [(next(page.widgets()).xref, "น้ำทิพย์ ผู้รับจ้าง"), (note.xref, "ได้รับเงินแล้ว")]
    for xref, text in looks:
        thai_look(d, xref, text)


@case(256, GROUP, "ค้นหาคำไทยที่กรอกในแบบฟอร์มและที่พิมพ์ทับไว้ แล้วคลิกตรงคำที่ค้นเจอ", "ทุกคำที่ค้นหาเจอ คลิกเลือกเพื่อแก้ไขได้")
def test_found_is_clickable(win, raw):
    win.load(raw("t.pdf", thai_form))
    win.a_select.trigger()
    missed = []
    for word in ("ชื่อผู้ป่วย", "น้ำทิพย์", "ได้รับเงิน"):
        found = win.document.find(0, word)
        assert found, f"ค้นหา {word} ไม่เจอ"
        box = win.document.page_text(0).rects(*found[0][-2:])[0]
        win.view.select(None)
        click(win, (box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        pump()
        if not win.view.selection:
            missed.append(word)
    assert not missed, f"ค้นหาเจอ แต่คลิกแก้ไขไม่ได้: {missed}"
