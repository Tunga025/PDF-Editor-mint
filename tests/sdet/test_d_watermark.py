"""TC-101..120: watermark removal, and variations on the 13 problems fixed in 1.2.0."""
import random
import shutil
import subprocess
import time

import pymupdf
import pytest
from PySide6.QtCore import Qt

from kit import *
from pdfthai import watermark
from pdfthai.document import Document, merge
from pdfthai.writer import Run

G = "ลบลายน้ำ"
CHROME = "/opt/pw-browsers/chromium"


def body(p, n=0, font="helv"):
    for i in range(28):
        p.insert_text((60, 90 + 25 * i), f"Line {i} of page {n} runs across the whole page width here", fontsize=14, fontname=font)


def plain(tmp_path, pages=2, name="plain.pdf"):
    d = pymupdf.open()
    for n in range(pages):
        body(d.new_page(width=595, height=842), n)
    d.save(tmp_path / name)
    return tmp_path / name


def stamp_page(tmp_path, image=False, text="CONFIDENTIAL"):
    d = pymupdf.open()
    p = d.new_page(width=595, height=842)
    if image:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 80, 80), True)
        pix.set_rect(pix.irect, (200, 30, 30, 70))
        p.insert_image((150, 270, 450, 570), pixmap=pix)
    else:
        p.insert_text((130, 600), text, fontsize=60, color=(1, 0, 0), fill_opacity=0.3, morph=(pymupdf.Point(130, 600), pymupdf.Matrix(45)))
    d.save(tmp_path / "stamp.pdf")
    return tmp_path / "stamp.pdf"


def look(d, p=0):
    return d.doc[p].get_pixmap(dpi=60).samples


def differ(a, b):
    return sum(abs(x - y) > 24 for x, y in zip(a, b)) / len(a)


def clean_off(d):
    marks = [m for m in watermark.find(d) if m.sure]
    assert marks, f"ไม่พบลายน้ำ (พบแบบไม่แน่ใจ {[m.label for m in watermark.find(d)]})"
    d.remove_watermarks(marks, range(d.page_count))


@case(101, G, "ลายน้ำแบบ Acrobat (Form XObject ใน Artifact มีคำว่า Watermark)", "ลบหมด หน้าตาเหมือนไฟล์ก่อนใส่ลายน้ำทุกพิกเซล")
def test_101(cat, tmp_path):
    src, mark = pymupdf.open(plain(tmp_path)), pymupdf.open(stamp_page(tmp_path))
    for p in src:
        p.show_pdf_page(p.rect, mark, 0)
        x = p.get_contents()[-1]
        src.update_stream(x, b"/Artifact <</Subtype /Watermark /Type /Pagination>>BDC\n" + src.xref_stream(x) + b"\nEMC")
    src.save(tmp_path / "a.pdf")
    d, ref = Document(cat, tmp_path / "a.pdf"), Document(cat, tmp_path / "plain.pdf")
    assert look(d) != look(ref)
    clean_off(d)
    assert [look(d, n) for n in range(2)] == [look(ref, n) for n in range(2)]


def overlay(tmp_path, **kw):
    subprocess.run(["qpdf", plain(tmp_path), "--overlay", stamp_page(tmp_path, **kw), "--repeat=1", "--", tmp_path / "o.pdf"], check=True)


@case(102, G, "ลายน้ำที่เว็บแปะทับทุกหน้า (qpdf overlay) เป็นข้อความเฉียง", "ลบหมด เนื้อหาเหมือนเดิม")
def test_102(cat, tmp_path):
    overlay(tmp_path)
    d, ref = Document(cat, tmp_path / "o.pdf"), Document(cat, tmp_path / "plain.pdf")
    clean_off(d)
    assert [look(d, n) for n in range(2)] == [look(ref, n) for n in range(2)]


@case(103, G, "ลายน้ำเป็นรูปโปร่งใสแปะทับทุกหน้า (qpdf overlay)", "ลบหมด เนื้อหาเหมือนเดิม")
def test_103(cat, tmp_path):
    overlay(tmp_path, image=True)
    d, ref = Document(cat, tmp_path / "o.pdf"), Document(cat, tmp_path / "plain.pdf")
    clean_off(d)
    assert [look(d, n) for n in range(2)] == [look(ref, n) for n in range(2)]


HTML = """<meta charset=utf-8><style>@page{size:A4}body{font:16px 'Noto Sans Thai',sans-serif}
.w{position:fixed;top:45%%;left:10%%;font-size:80px;transform:rotate(-40deg);color:rgba(200,0,0,.2)}
.p{break-after:page}td,th{border:1px solid #888;padding:6px}</style>%s%s"""
TEXT = "<div class=p><h1>รายงานการประชุม</h1>" + "<p>เนื้อหาของเอกสารฉบับนี้ยาวพอสมควร และมีหลายบรรทัด Meeting notes for the team.</p>" * 14 + "</div>"


def chrome(tmp_path, html, name):
    (tmp_path / f"{name}.html").write_text(html, "utf-8")
    subprocess.run([CHROME, "--headless", "--no-sandbox", "--no-pdf-header-footer", f"--print-to-pdf={tmp_path / name}.pdf",
                    f"file://{tmp_path / name}.html"], capture_output=True, timeout=60)
    return tmp_path / f"{name}.pdf"


@pytest.fixture
def browser():
    if not shutil.which(CHROME):
        pytest.skip("ต้องมี Chromium")


@case(104, G, "ลายน้ำไทย ‘สำเนา’ จากหน้าเว็บที่พิมพ์ด้วย Chrome", "ลบหมด เนื้อหาเหมือนไฟล์ที่ไม่มีลายน้ำ")
def test_104(cat, tmp_path, browser):
    a = chrome(tmp_path, HTML % ("<div class=w>สำเนา COPY</div>", TEXT * 2), "with")
    b = chrome(tmp_path, HTML % ("", TEXT * 2), "without")
    d, ref = Document(cat, a), Document(cat, b)
    clean_off(d)
    assert differ(look(d), look(ref)) < 0.001, "ยังมีร่องรอยลายน้ำหรือเนื้อหาเสีย"


@case(105, G, "ลบลายน้ำผ่านหน้าจอ: เมนู ดูตัวอย่าง ลบทุกหน้า แล้ว Ctrl+Z", "ลบและเอาคืนได้ตรงทุกพิกเซล")
def test_105(win, tmp_path, monkeypatch):
    from pdfthai import app as ui
    overlay(tmp_path)
    win.load(str(tmp_path / "o.pdf"))
    before = look(win.document)
    seen = []
    def answer(dlg):
        seen.append((len(dlg.chosen()), dlg.pages()))
        return ui.QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui.WatermarkDialog, "exec", answer)
    win.a_mark.trigger()
    assert seen == [(1, [0, 1])] and look(win.document) != before
    win.a_undo.trigger()
    assert look(win.document) == before


@case(106, G, "กดลบลายน้ำในไฟล์ที่ไม่มีลายน้ำ และในไฟล์สแกน", "แจ้งเป็นภาษาไทย ไม่เปลี่ยนไฟล์")
def test_106(win, said, tmp_path, raw):
    win.load(str(plain(tmp_path)))
    win.a_mark.trigger()
    assert said and "ไม่พบลายน้ำ" in said[-1] and not win.document.dirty
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 595, 842))
    pix.clear_with(200)
    win.load(raw("scan.pdf", lambda p: p.insert_image(p.rect, pixmap=pix)))
    win.a_mark.trigger()
    assert "สแกน" in said[-1] and not win.document.dirty


def wrong(d):
    return [m.label for m in watermark.find(d) if m.sure]


@case(107, G, "รายงานปกติ: หัวเรื่องสีจาง หัวตารางเอียง ข้อความแนวตั้ง โลโก้ซ้ำทุกหน้า", "ไม่ติ๊กเลือกเนื้อหาเหล่านี้เป็นลายน้ำ")
def test_107(cat, raw):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 40), True)
    pix.set_rect(pix.irect, (20, 90, 200, 255))
    def draw(p):
        p.insert_text((60, 60), "Annual Report 2026", fontsize=32, color=(.65, .65, .65))
        p.insert_image((480, 20, 560, 70), pixmap=pix)
        body(p)
        p.insert_text((585, 500), "Appendix A", fontsize=20, rotate=90, color=(.7, .7, .7))
        for i in range(4):
            p.insert_text((100 + 80 * i, 830), f"Quarter {i}", fontsize=11, morph=(pymupdf.Point(100 + 80 * i, 830), pymupdf.Matrix(45)))
    got = wrong(Document(cat, raw("r.pdf", *[draw] * 4)))
    assert not got, f"เข้าใจผิดว่าเป็นลายน้ำ: {got}"


@case(108, G, "แผ่นพับ/สไลด์: รูปกลางหน้าซ้ำทุกหน้าและมีข้อความทับ กราฟพื้นที่สีจาง", "ไม่ติ๊กเลือกรูปหรือกราฟโดยอัตโนมัติ")
def test_108(cat, raw):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 40))
    pix.set_rect(pix.irect, (30, 120, 90))
    def draw(p):
        p.insert_image((100, 250, 495, 520), pixmap=pix)
        p.insert_text((130, 400), "Welcome to our service", fontsize=22, color=(1, 1, 1))
        p.insert_text((60, 700), "Contact us today for details", fontsize=14)
    a = wrong(Document(cat, raw("b.pdf", *[draw] * 3)))
    def chart(p):
        pts = [pymupdf.Point(80 + 30 * i, 500 - 40 * (i % 5) - 10 * i) for i in range(15)]
        s = p.new_shape()
        s.draw_polyline([pymupdf.Point(80, 560), *pts, pymupdf.Point(500, 560), pymupdf.Point(80, 560)])
        s.finish(fill=(.7, .8, .95), color=None)
        s.commit()
        for i in range(5):
            p.insert_text((90 + 80 * i, 540), f"{i * 12}%", fontsize=12)
        p.insert_text((60, 700), "Sales by month", fontsize=14)
    b = wrong(Document(cat, raw("c.pdf", chart)))
    assert not a and not b, f"ติ๊กเลือกไว้ให้ลบ: รูปประกอบ {a} กราฟ {b}"


@case(109, G, "พื้นหลังสไลด์หรือกราฟสีจางที่ซ้ำแบบเดียวกันทุกหน้า", "ไม่ติ๊กเลือกโดยอัตโนมัติ")
def test_109(cat, raw):
    def draw(p):
        s = p.new_shape()
        for x, y in ((150, 300), (300, 450), (450, 600)):
            s.draw_circle((x, y), 110)
        s.finish(fill=(.85, .9, 1), color=None)
        s.commit()
        body(p)
    got = wrong(Document(cat, raw("bg.pdf", *[draw] * 4)))
    assert not got, f"ติ๊กเลือกลายพื้นหลังไว้ให้ลบ: {got}"


@case(110, G, "ลบเฉพาะหน้าที่กำลังดู แล้วบันทึก ตรวจด้วย qpdf", "หน้าอื่นยังมีลายน้ำ ไฟล์สมบูรณ์ ข้อความอ่านได้ครบ")
def test_110(cat, tmp_path):
    overlay(tmp_path)
    d = Document(cat, tmp_path / "o.pdf")
    two = look(d, 1)
    d.remove_watermarks(watermark.find(d), [0])
    assert look(d, 1) == two
    d = reopen(d, tmp_path)
    assert subprocess.run(["qpdf", "--check", tmp_path / "again.pdf"], capture_output=True).returncode == 0
    assert "CONFIDENTIAL" not in d.doc[0].get_text().replace("\n", "") and len([t for t in texts(d) if t.startswith("Line")]) == 28


@case(111, G, "ลบลายน้ำแล้ว ลิงก์ ฟอร์ม และคอมเมนต์ยังอยู่", "ครบทุกอย่าง")
def test_111(cat, tmp_path):
    overlay(tmp_path)
    doc = pymupdf.open(tmp_path / "o.pdf")
    p = doc[0]
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.field_value = "n", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(60, 800, 200, 820), "Malee"
    p.add_widget(w)
    p.add_highlight_annot((60, 80, 200, 95))
    p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(60, 100, 200, 120), "uri": "https://example.com/"})
    doc.save(tmp_path / "f.pdf")
    d = Document(cat, tmp_path / "f.pdf")
    clean_off(d)
    p = reopen(d, tmp_path).doc[0]
    assert [x.field_value for x in p.widgets()] == ["Malee"] and len(p.get_links()) == 1 and len(list(p.annots())) == 1


@case(112, G, "ค้นหาลายน้ำในไฟล์ 200 หน้า แล้วลบทุกหน้า", "เสร็จใน 30 วินาที")
def test_112(cat, tmp_path):
    src = plain(tmp_path, 200)
    subprocess.run(["qpdf", src, "--overlay", stamp_page(tmp_path), "--repeat=1", "--", tmp_path / "o.pdf"], check=True)
    d = Document(cat, tmp_path / "o.pdf")
    t = time.time()
    clean_off(d)
    spent = time.time() - t
    assert spent < 30, f"ใช้ {spent:.0f} วินาที"


G = "ตรวจการแก้ 13 ข้อด้วยเคสแบบอื่น"


@case(113, G, "แก้และลบบรรทัดที่มีลายน้ำแนวนอนสีจางทับ (ทิศเดียวกับข้อความ)", "ลายน้ำอยู่ครบ")
def test_113(cat, raw):
    def draw(p):
        p.insert_text((80, 435), "SAMPLE", fontsize=90, color=(.85, .85, .85))
        body(p)
    d = Document(cat, raw("h.pdf", draw))
    for i in (12, 13):
        retype(d, item(d, f"Line {i} "), [Run("changed", "Liberation Sans", 14)])
    d.delete_text(0, item(d, "Line 11 "))
    assert "SAMPLE" in texts(d) and "changed" in texts(d) and not any("Line 11 " in t for t in texts(d))


@case(114, G, "ลบพื้นที่ทับช่องฟอร์ม แล้วค้นค่าเดิมในไฟล์ที่บันทึก", "ไม่เหลือค่าเดิมในไฟล์ และช่องอื่นยังอยู่")
def test_114(cat, raw, tmp_path):
    def draw(p):
        for i, v in enumerate(("SECRET-7788", "keep-me")):
            w = pymupdf.Widget()
            w.field_name, w.field_type, w.rect, w.field_value = f"f{i}", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(100, 100 + 100 * i, 250, 120 + 100 * i), v
            p.add_widget(w)
    d = Document(cat, raw("f.pdf", draw))
    d.erase_area(0, (80, 90, 300, 130))
    d = reopen(d, tmp_path)
    assert [w.field_value for w in d.doc[0].widgets()] == ["keep-me"]
    doc = d.doc
    blob = b"".join(doc.xref_object(x).encode() + (doc.xref_stream(x) or b"" if doc.xref_is_stream(x) else b"") for x in range(1, doc.xref_length()))
    assert b"SECRET-7788" not in blob and b"SECRET-7788".hex().encode() not in blob.lower()


SAY = ["ที่นี่มีน้ำ", "เก๊าะ เปี๊ยะ เยื่อ แม้ โต๊ะ", "ปี่ ฝี้ ฟื้น ป้า ฝั่ง", "น้ำ ค่ำ ก๊ำ จ๋ำ", "ฝุ่น ผู้ใหญ่ ปั้น", "AVATAR office ปี 2569 ราคา ฿1,500"]


@case(115, G, "คัดลอกข้อความจาก Chrome/Edge ครบ 5 ฟอนต์ ทั้งธรรมดา หนา และเอียง", "ตรงทุกตัวอักษร")
def test_115(cat, tmp_path):
    import pypdfium2
    bad = []
    for fam in ("Sarabun", "Kanit", "Prompt", "Mitr", "Krub"):
        for style in ({}, {"bold": True}, {"italic": True}):
            d = Document(cat)
            for i, t in enumerate(SAY):
                d.set_text(0, None, [[Run(t, fam, **style)]], (60, 100 + 50 * i))
            d.save(tmp_path / "s.pdf")
            out = pypdfium2.PdfDocument(str(tmp_path / "s.pdf"))[0].get_textpage().get_text_bounded().replace("\r", "").split("\n")
            bad += [f"{fam}{[*style]}: {t}" for t in SAY if t not in out]
    assert not bad, f"เพี้ยน {len(bad)} จาก 90: {bad[:6]}"


@case(116, G, "ลากข้อความไปหน้าที่หมุน 90 องศา และลากออกนอกกระดาษ", "ข้อความยังอยู่ในกระดาษเสมอ")
def test_116(win, make):
    p = make("d.pdf", ["ข้อความเดินทาง", "อยู่กับที่"], ["หน้าสอง"])
    doc = pymupdf.open(p)
    doc[1].set_rotation(90)
    doc.save(p + "2.pdf")
    win.load(p + "2.pdf")
    win.a_select.trigger()
    win.view.set_zoom(0.35)
    pump()
    b = item(win.document, "เดินทาง").bbox
    drag(win, spot(win, 80, (b[1] + b[3]) / 2), spot(win, 300, 400, page=1))
    def placed(t):
        out = [(n, i.bbox) for n in range(2) for i in win.document.text_items(n) if t in i.text]
        assert len(out) == 1, out
        n, r = out[0]
        w, h, _ = win.document.geometry(n)
        assert 0 <= (r[0] + r[2]) / 2 <= w and 0 <= (r[1] + r[3]) / 2 <= h, f"หน้า {n + 1} พิกัด {r}"
        return n
    placed("เดินทาง")
    b = item(win.document, "อยู่กับที่").bbox
    drag(win, spot(win, 70, (b[1] + b[3]) / 2), spot(win, 70, (b[1] + b[3]) / 2) - QPoint(200, 0))
    placed("อยู่กับที่")


@case(117, G, "ช่วงหน้าแปลก ๆ: ,, / ช่องว่างกับจุลภาค / 1,, / -", "เตือนเมื่อไม่มีเลขหน้า และไม่ข้ามไฟล์เงียบ ๆ")
def test_117(make, tmp_path):
    from pdfthai.document import parse_ranges
    for bad in (",,", " , ", "-", ";"):
        with pytest.raises(ValueError):
            parse_ranges(bad, 5)
    assert parse_ranges("   ", 3) == [0, 1, 2]


@case(118, G, "เปิดไฟล์สลับไปมาแบบสุ่ม 60 ครั้ง ต่างจำนวนหน้าและตำแหน่ง", "ไม่ขึ้นข้อผิดพลาด")
def test_118(win, make):
    files = [make(f"{k}.pdf", *[[f"{i}"] for i in range(k)]) for k in (1, 2, 4, 9, 14)]
    rnd = random.Random(7)
    for _ in range(60):
        win.load(rnd.choice(files))
        win.page_box.setValue(rnd.randint(1, win.document.page_count))
        rnd.choice((win.a_read, win.a_select, win.a_text)).trigger()
        QApplication.processEvents()
        assert win.pages.count() == win.document.page_count


@case(119, G, "ค้นหาไทยโดยพิมพ์เว้นวรรคเกินมา และอังกฤษปนไทย", "ไทยยังพบแม้พิมพ์เว้นวรรคเกิน อังกฤษต้องเว้นวรรคตรงคำ")
def test_119(cat):
    d = Document(cat)
    for i, t in enumerate(("ประชุมใหญ่ ประจำปี", "Zoom meeting ห้อง B2", "database")):
        d.set_text(0, None, [[Run(t)]], (60, 100 + 50 * i))
    n = lambda q: len(d.find(0, q))
    assert [n(q) for q in ("ประชุม ใหญ่", "ประ ชุม", "ห้อง  b2", "zoom  MEETING", "data base")] == [1, 1, 1, 1, 0]


@case(120, G, "ตัวเอียงของทุกฟอนต์ไทย หนาและธรรมดา บันทึกซ้ำ 3 รอบพร้อมแก้คำ", "ยังเอียงและหนาเหมือนเดิม")
def test_120(cat, tmp_path):
    lost = []
    for fam in ("Sarabun", "Kanit", "Prompt", "Mitr", "Krub"):
        for bold in (False, True):
            d = Document(cat)
            d.set_text(0, None, [[Run("รอบ 0", fam, bold=bold, italic=True)]], (60, 100))
            for i in range(1, 4):
                d = reopen(d, tmp_path, f"{fam}{bold}{i}.pdf")
                it = item(d, "รอบ")
                r = it.lines[0][0]
                retype(d, it, [Run(f"รอบ {i}", r.family, r.size, r.color, r.bold, r.italic)])
            r = item(d, "รอบ").lines[0][0]
            if (r.family, r.bold, r.italic, r.size) != (fam, bold, True, 16):
                lost.append((fam, bold, r))
    assert not lost, lost
