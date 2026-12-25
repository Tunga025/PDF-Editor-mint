import sys
import subprocess

import pymupdf
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from kit import *
from pdfthai.document import Document
from pdfthai.writer import Run, measure

G = "แก้ข้อความไทย"


@pytest.fixture
def two(win, make):
    win.load(make("a.pdf", ["ที่นี่มีน้ำ", "บรรทัดสอง", "บรรทัดสาม"], ["หน้าสอง"]))
    win.a_select.trigger()
    return win


@case(33, G, "ดับเบิลคลิกแก้ 1 บรรทัด", "บรรทัดนั้นเปลี่ยน บรรทัดอื่นเหมือนเดิม")
def test_033(two):
    edit(two, "ที่นี่มีน้ำ", "ผู้ใหญ่บ้านปั้นน้ำเป็นตัว")
    assert sorted(texts(two.document)) == sorted(["ผู้ใหญ่บ้านปั้นน้ำเป็นตัว", "บรรทัดสอง", "บรรทัดสาม"])


@case(34, G, "เลือกข้อความแล้วกด Delete จากนั้น Ctrl+Z", "ลบแล้วเอาคืนได้ตรงเดิมทุกพิกเซล")
def test_034(two):
    before = pixels(two.document)
    b = item(two.document, "บรรทัดสอง").bbox
    click(two, b[0] + 5, (b[1] + b[3]) / 2)
    QTest.keyClick(two.view, Qt.Key.Key_Delete)
    assert "บรรทัดสอง" not in texts(two.document)
    two.a_undo.trigger()
    assert pixels(two.document) == before


@case(35, G, "เพิ่มข้อความใหม่ 2 บรรทัด ฟอนต์ Prompt 24 ตัวหนา สีแดง", "ได้ตามที่ตั้งครบทุกอย่างหลังบันทึกและเปิดใหม่")
def test_035(two, tmp_path):
    two.a_text.trigger()
    two._style(family="Prompt", size=24.0, bold=True, color=(1.0, 0.0, 0.0))
    click(two, 100, 400)
    two.view.editor.insert_plain("สวัสดีปีใหม่\nขอบคุณครับ")
    two.done.click()
    d = reopen(two.document, tmp_path)
    for t in ("สวัสดีปีใหม่", "ขอบคุณครับ"):
        r = item(d, t).lines[0][0]
        assert (r.family, r.size, r.bold, r.color) == ("Prompt", 24, True, (1, 0, 0))


HARD = ["ปี่ ฝี้ ฟื้น ป้า ฝั่ง ฬ่", "ญาติ ฐาน กตัญญู ฎีกา ฏุ ฤๅษี ฦ", "น้ำ ค่ำ ก๊ำ จ๋ำ", "เก๊าะ เปี๊ยะ เยื่อ แม้ โต๊ะ",
        "สงฺฆํ นโม พุทฺธ", "๑๒๓ ฿500 ฯลฯ ต่าง ๆ", "์", "กฺ์ ก็"]


@case(36, G, "คำไทยยาก: วรรณยุกต์ซ้อน พินทุ เลขไทย ฯลฯ", "หลังบันทึก คัดลอกได้ตรงทั้งในโปรแกรมและใน Chrome/Edge (PDFium)")
def test_036(cat, tmp_path):
    d = Document(cat)
    words = [w for w in HARD if len(w) > 1]
    for i, t in enumerate(words):
        d.set_text(0, None, [[Run(t)]], (60, 100 + 50 * i))
    got = texts(reopen(d, tmp_path))
    assert got == words, f"ต่างที่ {[(a, b) for a, b in zip(words, got) if a != b]}"
    # The same check passes for a PDF that Chrome itself writes with the same font.
    import pypdfium2
    pdf = pypdfium2.PdfDocument(str(tmp_path / "again.pdf"))
    out = pdf[0].get_textpage().get_text_bounded().replace("\r", "").split("\n")
    lost = [w for w in words if w not in out]
    assert not lost, f"คัดลอกจาก Chrome/Edge แล้วเพี้ยน: ต้องได้ {lost} แต่ได้ {[o for o in out if o not in words]}"


@case(37, G, "วรรณยุกต์และสระไม่ทับกัน ในฟอนต์ไทยทั้ง 5 แบบ", "สระบน สระล่าง และวรรณยุกต์ไม่ชนกัน")
def test_037(cat):
    from pdfthai.writer import shape
    bad = []
    for fam in ("Sarabun", "Kanit", "Prompt", "Mitr", "Krub"):
        from fontTools.ttLib import TTFont
        from fontTools.pens.boundsPen import BoundsPen
        for word in ("ที่", "ปั้", "กี้", "ซื่", "ฝุ่", "ผู้"):
            parts, _ = shape(cat, [Run(word, fam, 100)])
            boxes = []
            for part in parts:
                font = TTFont(part.face.path)
                gs, order, upem = font.getGlyphSet(), font.getGlyphOrder(), font["head"].unitsPerEm
                for g in part.glyphs:
                    pen = BoundsPen(gs)
                    gs[order[g.gid]].draw(pen)
                    if pen.bounds and g.text and 0x0E30 < ord(g.text[0]) < 0x0E4F and g.text != "\u0e32":
                        k = 100 / upem
                        boxes.append((pen.bounds[0] * k + g.x, pen.bounds[1] * k + g.y, pen.bounds[2] * k + g.x, pen.bounds[3] * k + g.y))
            for i, a in enumerate(boxes):
                for b in boxes[i + 1:]:
                    w = min(a[2], b[2]) - max(a[0], b[0])
                    h = min(a[3], b[3]) - max(a[1], b[1])
                    if w > 3 and h > 3:
                        bad.append(f"{fam}:{word}")
    assert not bad, f"ทับกัน: {sorted(set(bad))}"


@case(38, G, "เปลี่ยนขนาดและสีของข้อความเดิม โดยไม่เปิดกล่องแก้", "เปลี่ยนทันที ตำแหน่งไม่ขยับ")
def test_038(two):
    it = item(two.document, "บรรทัดสอง")
    click(two, it.bbox[0] + 5, (it.bbox[1] + it.bbox[3]) / 2)
    two._style(size=28.0)
    two._style(color=(0.0, 0.0, 1.0))
    new = item(two.document, "บรรทัดสอง")
    assert (new.lines[0][0].size, new.lines[0][0].color) == (28, (0, 0, 1))
    assert new.origin == pytest.approx(it.origin, abs=0.2)


@case(39, G, "ทำตัวหนาเฉพาะบางคำในบรรทัด", "หนาเฉพาะคำที่เลือก")
def test_039(two):
    b = item(two.document, "บรรทัดสอง").bbox
    click(two, b[0] + 5, (b[1] + b[3]) / 2)
    two.view.edit_selection()
    cur = two.view.editor.textCursor()
    cur.setPosition(0)
    cur.setPosition(6, cur.MoveMode.KeepAnchor)
    two.view.editor.setTextCursor(cur)
    two._style(bold=True)
    two.view.commit()
    assert [(r.text, r.bold) for r in item(two.document, "บรรทัดสอง").lines[0]] == [("บรรทัด", True), ("สอง", False)]


@case(40, G, "ตั้งตัวเอียงให้ฟอนต์ Kanit / Prompt / Mitr / Krub แล้วกลับมาแก้คำในบรรทัดนั้น", "ข้อความยังเอียงหลังแก้ซ้ำ")
def test_040(cat, tmp_path):
    lost = []
    for i, fam in enumerate(("Kanit", "Prompt", "Mitr", "Krub")):
        d = Document(cat)
        d.set_text(0, None, [[Run("ตัวเอียง", fam, italic=True)]], (60, 100))
        d = reopen(d, tmp_path, f"{fam}.pdf")
        if not item(d, "ตัวเอียง").lines[0][0].italic:
            lost.append(fam)
    assert not lost, f"เปิดไฟล์ใหม่แล้วโปรแกรมไม่รู้ว่าเป็นตัวเอียง เมื่อแก้จะกลายเป็นตัวตรง: {lost}"


@case(41, G, "ลากย้ายข้อความในหน้าเดียวกัน", "ไปตำแหน่งใหม่ เนื้อหาและรูปแบบเดิม")
def test_041(two):
    it = item(two.document, "บรรทัดสอง")
    y = (it.bbox[1] + it.bbox[3]) / 2
    drag(two, spot(two, 70, y), spot(two, 170, y + 150))
    new = item(two.document, "บรรทัดสอง")
    assert new.origin == pytest.approx((it.origin[0] + 100, it.origin[1] + 150), abs=2)
    assert new.lines == it.lines


@case(42, G, "ลากข้อความจากหน้า 1 ไปวางที่หน้า 2", "ข้อความไปอยู่หน้า 2 หรืออยู่ที่เดิม ต้องไม่หายจากสายตา")
def test_042(two):
    two.view.set_zoom(0.4)
    pump()
    it = item(two.document, "บรรทัดสอง")
    drag(two, spot(two, 75, (it.bbox[1] + it.bbox[3]) / 2), spot(two, 200, 300, page=1))
    here = [i for i in two.document.text_items(0) if i.text == "บรรทัดสอง" and i.bbox[1] < 842]
    there = [i for i in two.document.text_items(1) if i.text == "บรรทัดสอง"]
    where = [tuple(round(v) for v in i.origin) for i in two.document.text_items(0) if i.text == "บรรทัดสอง"]
    assert here or there, f"ข้อความหลุดออกนอกหน้ากระดาษที่พิกัด {where} (หน้าสูง 842) มองไม่เห็นและพิมพ์ไม่ออก"


@case(43, G, "แก้ทั้งย่อหน้าให้ยาวขึ้น", "ตัดบรรทัดใหม่ตามคำไทย ไม่ล้นความกว้างเดิม ไม่มีคำหาย")
def test_043(win):
    win.load(str(DATA / "libreoffice.pdf"))
    win.a_select.trigger()
    win.unit.setCurrentIndex(1)
    body = next(i for i in win.document.text_items(0, True) if len(i.lines) == 3)
    old = "".join(r.text for r in body.paragraphs[0])
    win.view.select((0, body))
    win.view.edit_selection()
    win.view.editor.insert_plain(" จึงเรียนมาเพื่อโปรดทราบและขอความร่วมมือจากทุกท่านให้มาถึงก่อนเวลาเริ่มประชุม")
    win.view.commit()
    new = next(i for i in win.document.text_items(0, True) if i.text.startswith("เรียน"))
    text = "".join(r.text for r in new.paragraphs[0])
    assert text.replace(" ", "") == (old + "จึงเรียนมาเพื่อโปรดทราบและขอความร่วมมือจากทุกท่านให้มาถึงก่อนเวลาเริ่มประชุม").replace(" ", "")
    assert new.bbox[2] <= body.bbox[2] + 3


@case(44, G, "เลิกทำ 10 ขั้น แล้วทำซ้ำ 10 ขั้น", "กลับไปต้นและมาท้ายได้ตรง")
def test_044(two):
    for i in range(10):
        two.document.set_text(0, None, [[Run(f"ขั้น {i}")]], (60, 300 + 30 * i))
    end = texts(two.document)
    for _ in range(10):
        two.undo()
    assert len(texts(two.document)) == 3 and not two.document.dirty
    for _ in range(10):
        two.redo()
    assert texts(two.document) == end


@case(45, G, "กด Tab เพื่อเว้นช่องในกล่องข้อความ", "ได้ช่องว่าง ไม่มีสี่เหลี่ยมหรืออักขระแปลก")
def test_045(two):
    two.a_text.trigger()
    click(two, 60, 400)
    two.view.editor.insert_plain("ก")
    QTest.keyClick(two.view.viewport(), Qt.Key.Key_Tab)
    if two.view.editor:
        two.view.editor.insert_plain("ข")
        two.view.commit()
    one, both = Document(two.cat), Document(two.cat)
    got = [i for i in two.document.text_items(0) if i.text.startswith("ก")]
    ink = dark(two.document, (50, 380, 300, 410))
    one.set_text(0, None, [[Run("กข")]], (60, 400))
    plain = dark(one, (50, 380, 300, 410))
    assert ink <= plain * 1.1, f"มีรอยหมึกเกินมา {ink} เทียบกับ {plain} พิกเซล (ช่องแท็บถูกวาดเป็นสี่เหลี่ยม) อ่านกลับได้ {[g.text for g in got]}"


@case(46, G, "พิมพ์อีโมจิ 😀 และอักษรจีน 中", "แสดงได้ หรือแจ้งเตือนว่าฟอนต์ไม่รองรับ")
def test_046(two, said):
    two.a_text.trigger()
    click(two, 60, 400)
    two.view.editor.insert_plain("ยิ้ม 😀 中")
    two.view.commit()
    ref = Document(two.cat)
    ref.set_text(0, None, [[Run("ยิ้ม")]], (60, 400))
    from pdfthai.writer import shape
    empty = [g.text for part in shape(two.cat, [Run("ยิ้ม 😀 中")])[0] for g in part.glyphs if g.gid == 0]
    told = said or "ฟอนต์" in two.statusBar().currentMessage() or "ฟอนต์" in two.note.text()
    assert not empty or told, f"{empty} กลายเป็นกล่องสี่เหลี่ยม และโปรแกรมแจ้งแค่ {two.statusBar().currentMessage()!r}"


@case(47, G, "กด Esc ระหว่างแก้", "ยกเลิก ไฟล์ไม่เปลี่ยน")
def test_047(two):
    b = item(two.document, "บรรทัดสอง").bbox
    click(two, b[0] + 5, (b[1] + b[3]) / 2)
    click(two, b[0] + 5, (b[1] + b[3]) / 2, twice=True)
    two.view.editor.insert_plain("xxx")
    QTest.keyClick(two.view.viewport(), Qt.Key.Key_Escape)
    assert not two.view.editor and not two.document.dirty


@case(48, G, "เปิดกล่องแก้แล้วกดเสร็จโดยไม่เปลี่ยนอะไร", "ไฟล์ไม่ถูกนับว่าแก้ไข")
def test_048(two):
    b = item(two.document, "บรรทัดสอง").bbox
    click(two, b[0] + 5, (b[1] + b[3]) / 2)
    click(two, b[0] + 5, (b[1] + b[3]) / 2, twice=True)
    assert two.view.editor
    two.done.click()
    assert not two.document.dirty and "*" not in two.windowTitle()


G = "แก้ข้อความอังกฤษ"
LAT = "Office affidavit “quoted” – naïve café €25 © AVATAR waffle"


@case(49, G, "เพิ่มข้อความอังกฤษที่มี fi ffi เครื่องหมายคำพูดโค้ง และตัวอักษรมีเครื่องหมาย", "อ่านกลับ ค้นหา และ pdftotext ได้ตรง")
def test_049(cat, tmp_path):
    d = Document(cat)
    for i, fam in enumerate(("Liberation Sans", "Liberation Serif", "Sarabun")):
        d.set_text(0, None, [[Run(LAT, fam, 12)]], (40, 100 + 40 * i))
    d = reopen(d, tmp_path)
    assert texts(d) == [LAT] * 3
    out = subprocess.run(["pdftotext", tmp_path / "again.pdf", "-"], capture_output=True, text=True).stdout
    assert out.count(LAT) == 3, out


def base14(page):
    for i, f in enumerate(("helv", "hebo", "heit", "tiro", "tibo", "tiit", "cour")):
        page.insert_text((60, 80 + 40 * i), f"Invoice number {i} for office", fontname=f, fontsize=14)


@case(50, G, "แก้ข้อความในไฟล์ที่ใช้ Helvetica / Times / Courier แบบไม่ฝังฟอนต์", "ฟอนต์ หนา เอียง และขนาดยังเหมือนเดิม")
def test_050(cat, raw):
    d = Document(cat, raw("b.pdf", base14))
    # Linux has fonts of the same measurements; a Mac has the very fonts the file names.
    sans, serif, mono = ("Helvetica", "Times", "Courier") if sys.platform == "darwin" else ("Sans", "Serif", "Mono")
    want = [(sans, 0, 0), (sans, 1, 0), (sans, 0, 1), (serif, 0, 0), (serif, 1, 0), (serif, 0, 1), (mono, 0, 0)]
    for i, (fam, b, it) in enumerate(want):
        x = item(d, f"number {i}")
        r = x.lines[0][0]
        assert fam in r.family and (r.bold, r.italic, r.size) == (bool(b), bool(it), 14), f"บรรทัด {i}: {r}"
        retype(d, x, [Run(f"Changed line {i} fully", r.family, r.size, r.color, r.bold, r.italic)])
    assert len([t for t in texts(d) if t.startswith("Changed")]) == 7


@case(51, G, "แก้บรรทัดในไฟล์อังกฤษจาก LibreOffice ผ่านหน้าจอ", "เปลี่ยนเฉพาะบรรทัดนั้น ส่วนอื่นของหน้าไม่ขยับ")
def test_051(win):
    win.load(str(DATA / "english-libreoffice.pdf"))
    it = item(win.document, "Quarterly")
    below = (0, it.bbox[3] + 4, 595, 842)
    before = pixels(win.document, clip=below)
    edit(win, "Quarterly", "Annual Office Report 2027")
    assert "Annual Office Report 2027" in texts(win.document)
    assert pixels(win.document, clip=below) == before


@case(52, G, "แก้ย่อหน้าอังกฤษที่มีคำหนาและคำเอียงอยู่ข้างใน", "คำหนาและคำเอียงยังคงอยู่")
def test_052(cat):
    d = Document(cat, DATA / "english-chrome.pdf")
    body = next(i for i in d.text_items(0, True) if i.text.startswith("The efficient"))
    runs = [*body.paragraphs[0], Run(" Added sentence.", body.lines[0][0].family, body.lines[0][0].size)]
    d.set_text(0, body, [runs], body.origin, body.direction, body.width, body.leading, body.indent)
    new = next(i for i in d.text_items(0, True) if i.text.startswith("The efficient")).paragraphs[0]
    assert [r.text.strip() for r in new if r.bold] == ["really good"]
    assert [r.text.strip() for r in new if r.italic] == ["very useful"]


@case(53, G, "แก้บรรทัดในย่อหน้าที่จัดชิดขอบ 2 ด้าน", "บรรทัดยังชิดขอบขวาเท่าเดิม")
def test_053(cat):
    d = Document(cat, DATA / "english-chrome.pdf")
    ln = next(i for i in d.text_items(0) if i.justified > 400)
    first = ln.lines[0]
    d.set_text(0, ln, [[*first[:-1], Run(first[-1].text.replace("a", "o", 1), first[-1].family, first[-1].size, first[-1].color, first[-1].bold, first[-1].italic)]], ln.origin)
    new = next(i for i in d.text_items(0) if i.origin == pytest.approx(ln.origin, abs=0.1))
    assert new.bbox[2] == pytest.approx(ln.bbox[2], abs=1.5)


@case(54, G, "บรรทัดที่ผสมไทย อังกฤษ และตัวเลข", "แก้ได้ ลำดับไม่สลับ")
def test_054(win, make):
    win.load(make("m.pdf", ["ประชุม Zoom เวลา 10:30 น. ห้อง B2"]))
    new = "ประชุม Microsoft Teams เวลา 13:45 น. (Room 5A) น้ำดื่มฟรี"
    edit(win, "ประชุม", new)
    assert texts(win.document) == [new]


@case(55, G, "พิมพ์ข้อความอังกฤษยาวเกินขอบกระดาษ", "ตัดบรรทัดที่ช่องว่าง ไม่ตัดกลางคำ ไม่ล้นหน้า")
def test_055(win, make):
    win.load(make("n.pdf", ["ก"]))
    win.a_text.trigger()
    click(win, 300, 300)
    text = "This is a considerably longer English sentence that cannot possibly fit on one line"
    win.view.editor.insert_plain(text)
    win.view.commit()
    lines = [i for i in win.document.text_items(0) if i.text != "ก"]
    assert " ".join(i.text for i in lines) == text and all(i.bbox[2] <= 595 for i in lines)


@case(56, G, "แก้ไฟล์ที่ใช้ฟอนต์ซึ่งไม่มีในเครื่อง", "แจ้งชื่อฟอนต์ที่ขาดและฟอนต์ที่ใช้แทน ความกว้างใกล้เดิม")
def test_056(win, tmp_path):
    from fontTools.ttLib import TTFont
    f = TTFont(str(win.cat.face("Liberation Serif").path))
    for n in f["name"].names:
        if n.nameID in (1, 3, 4, 6, 16):
            n.string = "Garamondia"
    f.save(tmp_path / "g.ttf")
    doc = pymupdf.open()
    doc.new_page().insert_text((60, 100), "Elegant garden letter", fontname="F9", fontfile=str(tmp_path / "g.ttf"), fontsize=18)
    doc.save(tmp_path / "g.pdf")
    win.load(str(tmp_path / "g.pdf"))
    it = item(win.document, "Elegant")
    win.a_select.trigger()
    click(win, it.bbox[0] + 5, (it.bbox[1] + it.bbox[3]) / 2)
    assert "Garamondia" in win.note.text(), win.note.text()
    assert measure(win.cat, it.lines[0]) == pytest.approx(it.bbox[2] - it.bbox[0], rel=0.08)


G = "ส่วนอื่นของหน้าต้องไม่เสีย"


@case(57, G, "แก้บรรทัดกลางในข้อความที่บรรทัดชิดกันมาก", "บรรทัดบนและล่างไม่หายแม้แต่ตัวเดียว")
def test_057(cat, make):
    d = Document(cat, make("t.pdf", [f"ปี่ฝุ่นผู้ใหญ่ {i}" for i in range(5)], step=17))
    retype(d, item(d, "ใหญ่ 2"), [Run("แก้")])
    assert sorted(texts(d)) == sorted(["ปี่ฝุ่นผู้ใหญ่ 0", "ปี่ฝุ่นผู้ใหญ่ 1", "แก้", "ปี่ฝุ่นผู้ใหญ่ 3", "ปี่ฝุ่นผู้ใหญ่ 4"])


@case(58, G, "แก้ข้อความที่วางบนพื้นสีและมีเส้นตาราง", "พื้นสีและเส้นยังอยู่ครบ")
def test_058(cat, raw):
    def draw(p):
        p.draw_rect((50, 80, 400, 110), color=(0, 0, 1), fill=(1, 0.95, 0.6), width=2)
        p.insert_text((60, 100), "Total amount", fontsize=14)
    d = Document(cat, raw("c.pdf", draw))
    retype(d, item(d, "Total"), [Run("Sum", "Liberation Sans", 14)])
    w, h, stride, data = d.render(0, 1)
    at = lambda x, y: tuple(data[y * stride + x * 3:y * stride + x * 3 + 3])
    assert at(300, 95) == at(150, 90) and at(300, 95)[2] < 200, "พื้นสีหาย"
    assert at(50, 95)[2] > 200 and at(50, 95)[0] < 60, "เส้นกรอบหาย"


@case(59, G, "แก้ข้อความที่มีไฮไลต์ คอมเมนต์ และลิงก์อยู่", "ไฮไลต์ คอมเมนต์ และลิงก์ยังอยู่")
def test_059(cat, raw):
    def draw(p):
        p.insert_text((60, 100), "Highlighted words", fontsize=14)
        p.insert_text((60, 200), "Other", fontsize=14)
        p.add_highlight_annot((58, 86, 180, 104))
        p.add_text_annot((300, 90), "หมายเหตุ")
        p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(58, 86, 180, 104), "uri": "https://example.com/"})
    d = Document(cat, raw("h.pdf", draw))
    retype(d, item(d, "Highlighted"), [Run("New words", "Liberation Sans", 14)])
    kinds = sorted(a.type[1] for a in d.doc[0].annots())
    assert kinds == ["Highlight", "Text"] and [x["uri"] for x in d.doc[0].get_links()] == ["https://example.com/"]


@case(60, G, "แก้ข้อความในไฟล์ที่มีช่องกรอกฟอร์ม", "ช่องกรอกและค่าที่กรอกยังอยู่")
def test_060(cat, raw, tmp_path):
    def draw(p):
        p.insert_text((60, 100), "Name:", fontsize=14)
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect, w.field_value = "name", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(120, 85, 300, 105), "Somchai"
        p.add_widget(w)
    d = Document(cat, raw("f.pdf", draw))
    retype(d, item(d, "Name"), [Run("ชื่อ:")])
    d = reopen(d, tmp_path)
    assert [(w.field_name, w.field_value) for w in d.doc[0].widgets()] == [("name", "Somchai")]


@case(61, G, "แก้บรรทัดที่มีลายน้ำเฉียงพาดทับ (เช่น สำเนา, DRAFT)", "ลายน้ำยังอยู่ครบทุกตัวอักษร")
def test_061(cat, raw):
    def draw(p):
        p.insert_text((120, 560), "CONFIDENTIAL", fontsize=70, color=(0.85, 0.85, 0.85), morph=(pymupdf.Point(120, 560), pymupdf.Matrix(45)))
        for i in range(30):
            p.insert_text((60, 90 + 24 * i), f"Line {i} of a contract that runs across the whole page width here", fontsize=14)
    d = Document(cat, raw("w.pdf", draw))
    def mark():
        return "".join(c["c"] for b in d.doc[0].get_text("rawdict")["blocks"] for ln in b.get("lines", ())
                       for s in ln["spans"] if s["size"] > 40 for c in s["chars"])
    before = mark()
    assert "".join(before.split()) == "CONFIDENTIAL"
    for i in (12, 14, 16):
        retype(d, item(d, f"Line {i} "), [Run(f"Line {i} changed", "Liberation Sans", 14)])
    assert mark() == before, f"ลายน้ำเหลือ {mark()!r} จาก {before!r}"


@case(62, G, "แก้ข้อความในไฟล์สแกนที่มีชั้นข้อความ OCR ซ่อนอยู่", "ไม่เกิดข้อความใหม่ซ้อนทับบนภาพเดิม หรือมีคำเตือน")
def test_062(win, raw):
    def draw(p):
        t = pymupdf.open()
        q = t.new_page(width=595, height=842)
        q.insert_text((60, 100), "Scanned heading", fontsize=20)
        p.insert_image(p.rect, pixmap=q.get_pixmap(dpi=100))
        p.insert_text((60, 100), "Scanned heading", fontsize=20, render_mode=3)
    win.load(raw("ocr.pdf", draw))
    before = dark(win.document, (50, 80, 400, 110))
    edit(win, "Scanned", "Different words")
    after = dark(win.document, (50, 80, 400, 110))
    note = win.note.text() + win.statusBar().currentMessage()
    assert after < before * 1.4 or "สแกน" in note, f"ภาพเดิมยังอยู่และข้อความใหม่พิมพ์ทับ (หมึก {before} เป็น {after} พิกเซล) โปรแกรมแจ้งแค่ {note!r}"


@case(63, G, "แก้หัวกระดาษที่ใช้ร่วมกันหลายหน้า (Form XObject)", "เปลี่ยนเฉพาะหน้าที่แก้ หน้าอื่นไม่หาย")
def test_063(cat, tmp_path):
    head = pymupdf.open()
    head.new_page(width=595, height=80).insert_text((60, 50), "Company letterhead", fontsize=16)
    doc = pymupdf.open()
    for _ in range(3):
        doc.new_page().show_pdf_page(pymupdf.Rect(0, 0, 595, 80), head, 0)
    doc.save(tmp_path / "x.pdf", garbage=4)
    d = Document(cat, tmp_path / "x.pdf")
    retype(d, item(d, "letterhead"), [Run("New head", "Liberation Sans", 16)])
    assert [texts(d, p) for p in range(3)] == [["New head"], ["Company letterhead"], ["Company letterhead"]]


@case(64, G, "แก้ข้อความแนวตั้ง 90 องศา และเอียง 30 องศา", "มุมและตำแหน่งเดิม")
def test_064(cat, raw):
    def draw(p):
        p.insert_text((100, 400), "Vertical text", fontsize=16, rotate=90)
        p.insert_text((200, 400), "Slanted text", fontsize=16, morph=(pymupdf.Point(200, 400), pymupdf.Matrix(30)))
    d = Document(cat, raw("v.pdf", draw))
    for word in ("Vertical", "Slanted"):
        it = item(d, word)
        retype(d, it, [Run(word + " new", "Liberation Sans", 16)])
        new = item(d, word)
        assert new.text == word + " new" and new.origin == pytest.approx(it.origin, abs=0.3)
        assert new.direction == pytest.approx(it.direction, abs=0.01)


@case(65, G, "แก้ไฟล์ที่ถูกครอบขอบ (CropBox) และขอบกระดาษไม่เริ่มที่ 0", "ข้อความใหม่อยู่ตำแหน่งเดิม")
def test_065(cat, raw):
    p = raw("c.pdf", lambda p: p.insert_text((200, 300), "Cropped page", fontsize=16))
    doc = pymupdf.open(p)
    doc[0].set_mediabox(pymupdf.Rect(-50, -40, 595, 842))
    doc[0].set_cropbox(pymupdf.Rect(80, 90, 500, 700))
    doc.save(p + "2.pdf")
    d = Document(cat, p + "2.pdf")
    it = item(d, "Cropped")
    retype(d, it, [Run("Cropped edit", "Liberation Sans", 16)])
    assert item(d, "Cropped edit").origin == pytest.approx(it.origin, abs=0.2)


@case(66, G, "แก้แล้วบันทึกไฟล์ที่มีชื่อเรื่อง ผู้เขียน สารบัญ และไฟล์แนบ", "ข้อมูลเหล่านี้ยังอยู่ครบ")
def test_066(cat, make, tmp_path):
    p = make("m.pdf", ["หนึ่ง"], ["สอง"])
    doc = pymupdf.open(p)
    doc.set_metadata({"title": "รายงานประจำปี", "author": "สมชาย"})
    doc.set_toc([[1, "บทที่ 1", 1], [1, "บทที่ 2", 2]])
    doc.embfile_add("data.txt", "ข้อมูล".encode())
    doc.save(p + "2.pdf")
    d = Document(cat, p + "2.pdf")
    retype(d, item(d, "หนึ่ง"), [Run("แก้แล้ว")])
    d = reopen(d, tmp_path).doc
    assert (d.metadata["title"], d.metadata["author"]) == ("รายงานประจำปี", "สมชาย")
    assert len(d.get_toc()) == 2 and d.embfile_names() == ["data.txt"]


G = "ลบพื้นที่"


@case(67, G, "ลากกรอบลบข้อความ", "ข้อความถูกลบออกจากไฟล์จริง ค้นหาไม่พบ และ Ctrl+Z ได้")
def test_067(two, tmp_path):
    two.a_erase.trigger()
    b = item(two.document, "บรรทัดสอง").bbox
    drag(two, spot(two, b[0] - 5, b[1] - 1), spot(two, b[2] + 5, b[3] + 1))
    two.document.save(tmp_path / "e.pdf")
    out = subprocess.run(["pdftotext", tmp_path / "e.pdf", "-"], capture_output=True, text=True).stdout
    assert "บรรทัดสอง" not in out and "บรรทัดสาม" in out
    two.undo()
    assert "บรรทัดสอง" in texts(two.document)


@case(68, G, "ลบพื้นที่บนภาพสแกน", "ข้อมูลภาพตรงนั้นหายจริง ดึงภาพออกมาดูไม่ได้")
def test_068(cat, raw):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 595, 842))
    pix.set_rect(pix.irect, (10, 10, 10))
    d = Document(cat, raw("s.pdf", lambda p: p.insert_image(p.rect, pixmap=pix)))
    d.erase_area(0, (100, 100, 300, 200))
    img = pymupdf.Pixmap(d.doc, d.doc[0].get_images()[0][0])
    x, y = int(200 * img.width / 595), int(150 * img.height / 842)
    assert min(img.pixel(x, y)[:3]) > 200, f"ภาพข้างใต้ยังอยู่ พิกเซล {img.pixel(x, y)}"


@case(69, G, "ลบพื้นที่บนหน้าที่หมุน 90 องศา", "ลบตรงที่ลากกรอบ ไม่ใช่ที่อื่น")
def test_069(two):
    two.pages.setCurrentRow(0)
    two.a_rotate.trigger()
    two.a_erase.trigger()
    two.view.go_to(0)
    b = item(two.document, "บรรทัดสอง").bbox
    drag(two, spot(two, b[0] - 5, b[1] - 1), spot(two, b[2] + 5, b[3] + 1))
    assert sorted(texts(two.document)) == sorted(["ที่นี่มีน้ำ", "บรรทัดสาม"])


@case(70, G, "ลบพื้นที่ที่มีคอมเมนต์หรือช่องฟอร์มที่กรอกข้อมูลไว้", "ทุกอย่างในกรอบหายตามที่ปุ่มบอก")
def test_070(cat, raw):
    def draw(p):
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect, w.field_value = "id", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(100, 100, 250, 120), "1-2345-67890"
        p.add_widget(w)
        p.add_freetext_annot((100, 140, 250, 160), "SECRET NOTE", fontsize=12)
    d = Document(cat, raw("f.pdf", draw))
    d.erase_area(0, (80, 80, 300, 180))
    left = [f"ช่องฟอร์ม {w.field_value}" for w in d.doc[0].widgets()] + [f"คอมเมนต์ {a.info['content']}" for a in d.doc[0].annots()]
    assert not left, f"ยังเหลือในไฟล์: {left}"
