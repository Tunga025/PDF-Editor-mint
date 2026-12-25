"""TC-130..154: the tools of 1.2.1, checked with other PDF engines (PDFium and qpdf) where a file comes out."""
import io
import subprocess
import time

import pymupdf
import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageDraw
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog

from kit import case, click, drag, edit, pump
from pdfthai import compression, splitting, stamps, tools, watermark
from pdfthai.document import Document
from pdfthai.protection import Protection, save_protected
from pdfthai.signature import SignatureDialog
from pdfthai.stampdialog import StampDialog
from pdfthai.tools import files, pages
from pdfthai.writer import Run

SPLIT, SMALL, LOCK, SIGN = "แยกไฟล์และแยกหน้า", "บีบอัดไฟล์", "ใส่รหัสผ่าน", "ใส่ลายเซ็น"
STAMP, TURN, ALL = "ใส่ลายน้ำ", "หมุนและลบหน้า", "เครื่องมือทุกตัว"
THAI = "ผู้ใหญ่น้ำใจดี ก้ำกึ่ง"


def seen(path, page=0, scale=1, password=None):
    """The page as Chrome and Edge show it, as a PIL picture."""
    pdf = pdfium.PdfDocument(str(path), password=password)
    picture = pdf[page].render(scale=scale).to_pil().convert("RGB")
    pdf.close()
    return picture


def words(path, page=0, password=None):
    pdf = pdfium.PdfDocument(str(path), password=password)
    text = pdf[page].get_textpage().get_text_range()
    pdf.close()
    return text


def count_pages(path):
    pdf = pdfium.PdfDocument(str(path))
    n = len(pdf)
    pdf.close()
    return n


def sound(path, password=None):
    extra = [f"--password={password}"] if password else []
    done = subprocess.run(["qpdf", "--check", *extra, str(path)], capture_output=True, text=True)
    assert done.returncode == 0, f"qpdf แจ้งว่าไฟล์ไม่ถูกต้อง: {done.stderr[-200:]}"


def differing(a, b, level=60):
    assert a.size == b.size
    return sum(max(abs(x - y) for x, y in zip(p, q)) > level for p, q in zip(a.getdata(), b.getdata()))


def box_of(picture, test):
    spots = [(i % picture.width, i // picture.width) for i, p in enumerate(picture.getdata()) if test(p)]
    assert spots, "ไม่เห็นรูปบนหน้า"
    xs, ys = zip(*spots)
    return min(xs), min(ys), max(xs), max(ys)


def inky(p):
    return p[2] > p[0] + 40


def fill(monkeypatch, dialog_class, work=lambda d: None, press=True):
    """Fill in a tool's window and press its main button, or its cancel button."""
    log = []

    def run(dialog):
        dialog.show()
        work(dialog)
        if press:
            dialog.go.click()
        else:
            dialog.reject()
        log.append(dialog.result() == QDialog.DialogCode.Accepted)
        dialog.hide()
        return dialog.result()
    monkeypatch.setattr(dialog_class, "exec", run)
    return log


def save_to(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(path) if path else "", ""))


@pytest.fixture
def ten(win, make):
    path = make("สิบหน้า.pdf", *[[f"หน้าที่ {n + 1}", THAI] for n in range(10)])
    win.load(path)
    pump()
    return win


# -- split and extract -------------------------------------------------------

@case(130, SPLIT, "แยกเอกสาร 10 หน้าทุก 3 หน้าผ่านหน้าต่างโปรแกรม", "ได้ 4 ไฟล์ ทุกหน้าอยู่ครบตามลำดับ ภาพเหมือนเดิม")
def test_split(ten, tmp_path, monkeypatch, said):
    out = tmp_path / "ผล"
    out.mkdir()
    fill(monkeypatch, files.SplitDialog, lambda d: d.pages_per_file.setValue(3))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(out))
    tools.Split().start(ten)
    found = sorted(out.iterdir())
    assert [count_pages(f) for f in found] == [3, 3, 3, 1]
    texts = [words(f, n) for f in found for n in range(count_pages(f))]
    assert all(f"หน้าที่ {n + 1}" in t for n, t in enumerate(texts))
    assert differing(seen(ten.document.path, 4), seen(found[1], 1)) == 0
    for f in found:
        sound(f)


@case(131, SPLIT, "แยกซ้ำลงโฟลเดอร์เดิม", "ไฟล์ชุดแรกไม่ถูกเขียนทับ")
def test_split_twice(ten, tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    first = splitting.split(ten.document, splitting.EveryFewPages(5), out, "ก")
    before = [f.read_bytes() for f in first]
    second = splitting.split(ten.document, splitting.EveryFewPages(5), out, "ก")
    assert not set(first) & set(second) and [f.read_bytes() for f in first] == before


@case(132, SPLIT, "ใส่ช่วงหน้าผิด เช่น 0, 11, 5-2x, เว้นว่าง", "แจ้งเป็นภาษาไทย ไม่สร้างไฟล์")
def test_split_nonsense(ten, monkeypatch, said, tmp_path):
    before = set(tmp_path.rglob("*"))
    for text in ("0", "11", "5-2x", " ", ",", "๑๑"):
        said.clear()
        log = fill(monkeypatch, files.SplitDialog, lambda d: (d.by_ranges.setChecked(True), d.ranges.setText(text)))
        tools.Split().start(ten)
        assert said and not log[0], f"ยอมรับช่วงหน้า {text!r}"
    assert set(tmp_path.rglob("*")) == before


@case(133, SPLIT, "แยกหน้าหลังแก้ข้อความแต่ยังไม่บันทึก", "ไฟล์ใหม่มีข้อความที่แก้แล้ว ไฟล์เดิมไม่เปลี่ยน")
def test_extract_unsaved(ten, monkeypatch, tmp_path):
    old = ten.document.path.read_bytes()
    edit(ten, "หน้าที่ 1", "แก้แล้วจ้า")
    fill(monkeypatch, files.ExtractDialog, lambda d: (d.scope.some.setChecked(True), d.scope.ranges.setText("1, 3")))
    save_to(monkeypatch, tmp_path / "ใหม่.pdf")
    tools.ExtractPages().start(ten)
    assert "แก้แล้วจ้า" in words(tmp_path / "ใหม่.pdf", 0) and "หน้าที่ 3" in words(tmp_path / "ใหม่.pdf", 1)
    assert ten.document.path.read_bytes() == old


@case(134, SPLIT, "แยกหน้าที่มีลิงก์ไปหน้าอื่นซึ่งอยู่ในไฟล์ใหม่ด้วย", "ลิงก์ยังกดไปหน้านั้นได้")
def test_extract_links(cat, raw, tmp_path):
    def first(page):
        page.insert_text((60, 100), "Contents")
    path = raw("a.pdf", first, first, first)
    with pymupdf.open(path) as doc:
        doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "page": 2, "to": pymupdf.Point(0, 0),
                            "from": pymupdf.Rect(60, 90, 200, 110)})
        doc[0].insert_link({"kind": pymupdf.LINK_URI, "uri": "https://example.com", "from": pymupdf.Rect(60, 200, 200, 220)})
        doc.save(tmp_path / "b.pdf")
    Document(cat, tmp_path / "b.pdf").extract_pages([0, 2], tmp_path / "c.pdf")
    with pymupdf.open(tmp_path / "c.pdf") as doc:
        links = doc[0].get_links()
    assert any(ln.get("uri") for ln in links), "ลิงก์เว็บหายไป"
    assert any(ln.get("page") == 1 for ln in links), "ลิงก์ไปหน้าที่อยู่ในไฟล์ใหม่ด้วยหายไป"


# -- compress ----------------------------------------------------------------

def scan(kind):
    sheet = Image.new("RGB", (1654, 2339), "white")
    pen = ImageDraw.Draw(sheet)
    for y in range(150, 2200, 60):
        pen.text((150, y), "Scanned line 0123456789 " * 3, fill="black", font_size=30)
    if kind == "bw":
        return sheet.convert("1"), "PNG"
    if kind == "cmyk":
        return sheet.convert("CMYK"), "JPEG"
    if kind == "clear":
        clear = sheet.convert("RGBA")
        clear.putalpha(Image.linear_gradient("L").resize(clear.size))
        return clear, "PNG"
    return sheet, "PNG"


@case(135, SMALL, "บีบอัดไฟล์สแกนสี ขาวดำ CMYK และรูปโปร่งใส ทั้ง 3 ระดับ", "เปิดได้ ภาพยังดูเหมือนเดิม ไม่ใหญ่ขึ้น")
def test_compress_pictures(cat, tmp_path):
    for kind in ("color", "bw", "cmyk", "clear"):
        picture, form = scan(kind)
        data = io.BytesIO()
        picture.save(data, form)
        with pymupdf.open() as doc:
            doc.new_page(width=595, height=842).insert_image((0, 0, 595, 842), stream=data.getvalue())
            doc.save(tmp_path / "in.pdf")
        d = Document(cat, tmp_path / "in.pdf")
        before = seen(tmp_path / "in.pdf")
        for level in compression.LEVELS:
            compression.write(compression.compressed(d, level), tmp_path / "out.pdf")
            sound(tmp_path / "out.pdf")
            changed = differing(before, seen(tmp_path / "out.pdf"), 110)
            assert changed < 0.002 * before.width * before.height, f"{kind} ระดับ {level.title} ภาพเพี้ยน {changed} จุด"
            assert (tmp_path / "out.pdf").stat().st_size <= (tmp_path / "in.pdf").stat().st_size + 500


@case(136, SMALL, "บีบอัดเอกสารที่มีข้อความไทย ลิงก์ สารบัญ และฟอร์ม", "ทุกอย่างอยู่ครบ คัดลอกข้อความได้เหมือนเดิม")
def test_compress_keeps(cat, make, tmp_path):
    path = make("a.pdf", [THAI], ["หน้าสอง"])
    with pymupdf.open(path) as doc:
        doc.set_toc([[1, "บทแรก", 1], [1, "บทสอง", 2]])
        doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "page": 1, "to": pymupdf.Point(0, 0), "from": pymupdf.Rect(60, 90, 200, 110)})
        w = pymupdf.Widget()
        w.field_name, w.field_type, w.rect, w.field_value = "n", 7, pymupdf.Rect(60, 200, 300, 220), "Filled"
        doc[0].add_widget(w)
        doc.save(tmp_path / "b.pdf")
    text = words(tmp_path / "b.pdf")
    for level in compression.LEVELS:
        compression.write(compression.compressed(Document(cat, tmp_path / "b.pdf"), level), tmp_path / "c.pdf")
        assert words(tmp_path / "c.pdf") == text
        with pymupdf.open(tmp_path / "c.pdf") as doc:
            assert len(doc.get_toc()) == 2 and doc[0].get_links() and next(doc[0].widgets()).field_value == "Filled"


@case(137, SMALL, "กดยกเลิกตอนเลือกที่บันทึกไฟล์บีบอัด", "ไม่สร้างไฟล์ เอกสารที่เปิดอยู่ไม่เปลี่ยน")
def test_compress_cancel(ten, monkeypatch, tmp_path):
    before = {p: p.read_bytes() for p in tmp_path.rglob("*.pdf")}
    fill(monkeypatch, files.CompressDialog, lambda d: d.choose(0))
    save_to(monkeypatch, None)
    tools.Compress().start(ten)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.pdf")} == before and not ten.document.dirty


# -- password ----------------------------------------------------------------

@case(138, LOCK, "ตั้งรหัสผ่านอังกฤษ ไทย มีเว้นวรรค และยาว 40 ตัว", "Chrome และ qpdf เปิดได้ด้วยรหัสนั้น รหัสผิดหรือไม่ใส่เปิดไม่ได้")
def test_password(cat, make, tmp_path):
    d = Document(cat, make("a.pdf", [THAI]))
    text = words(d.path)
    for password in ("Abc123!", "รหัสผ่านน้ำใจ", "มี เว้นวรรค ๑๒", "ก" * 40):
        out = tmp_path / "lock.pdf"
        save_protected(d, Protection(password), out)
        assert words(out, 0, password) == text
        sound(out, password)
        for wrong in (None, "ผิด", password[:-1]):
            with pytest.raises(pdfium.PdfiumError):
                pdfium.PdfDocument(str(out), password=wrong)


@case(139, LOCK, "เปิดไฟล์ที่ใส่รหัสด้วยโปรแกรมนี้เอง โดยใส่รหัสผิดก่อนแล้วค่อยใส่ถูก", "ถามรหัสใหม่ แล้วเปิดได้")
def test_password_reopen(win, cat, make, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    save_protected(Document(cat, make("a.pdf", [THAI])), Protection("ถูกต้อง"), tmp_path / "l.pdf")
    answers = [("ผิด", True), ("ถูกต้อง", True)]
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: answers.pop(0))
    win.load(str(tmp_path / "l.pdf"))
    pump()
    assert not answers and "ผู้ใหญ่" in win.document.text_items(0)[0].text


@case(140, LOCK, "ห้ามพิมพ์ ห้ามคัดลอก ห้ามแก้ไข", "เปิดด้วยรหัสแล้ว โปรแกรมไม่ให้ทำสิ่งที่ห้าม")
def test_limits(cat, make, tmp_path):
    save_protected(Document(cat, make("a.pdf", [THAI])), Protection("x1", False, False, False), tmp_path / "l.pdf")
    d = Document(cat, tmp_path / "l.pdf", "x1")
    assert not d.can_edit and not d.can_copy and not d.can_print
    shown = subprocess.run(["qpdf", "--show-encryption", "--password=x1", str(tmp_path / "l.pdf")], capture_output=True, text=True).stdout
    assert "extract for any purpose: not allowed" in shown and "print high resolution: not allowed" in shown


@case(141, LOCK, "พิมพ์รหัสสองช่องไม่ตรงกัน หรือเว้นว่าง", "แจ้งเตือน ไม่สร้างไฟล์")
def test_password_mismatch(ten, monkeypatch, said, tmp_path):
    save_to(monkeypatch, tmp_path / "x.pdf")
    for a, b in (("abc", "abd"), ("", "")):
        said.clear()
        fill(monkeypatch, files.PasswordDialog, lambda d: (d.password.setText(a), d.again.setText(b)))
        tools.SetPassword().start(ten)
        assert said and not (tmp_path / "x.pdf").exists()


# -- signature ---------------------------------------------------------------

def sign(window, monkeypatch, name="น้ำใจ ผู้ใหญ่", style=1):
    fill(monkeypatch, SignatureDialog, lambda d: (d.sources.setCurrentIndex(1), d.typed.style_box.setCurrentIndex(style),
                                                  d.typed.name.setText(name)))
    tools.Sign().start(window)
    pump()
    assert window.view.placement


@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
@case(142, SIGN, "เซ็นชื่อแล้วลากไปวางบนหน้าปกติและหน้าหมุน 90 180 270 องศา", "Chrome เห็นลายเซ็นตั้งตรง ตรงจุดเดียวกับที่วางบนจอ")
def test_sign(win, make, monkeypatch, rotation, tmp_path):
    win.load(make("a.pdf", ["x"]))
    win.document.rotate_pages([0], rotation)
    win.view.show_document(win.document)
    pump()
    sign(win, monkeypatch)
    view = win.view
    middle = view.mapFromScene(view.placement.mapToScene(view.placement.size_rect().center()))
    drag(win, middle, middle + QPoint(80, 60))
    page = view.pages[0]
    corner = page.mapRectToScene(QRectF(0, 0, page.w, page.h)).topLeft()
    spot = view.placement.mapToScene(view.placement.size_rect()).boundingRect().translated(-corner)
    QTest.keyClick(view.viewport(), Qt.Key.Key_Return)
    win.document.save(tmp_path / "s.pdf")
    found = box_of(seen(tmp_path / "s.pdf"), inky)
    wanted = spot.left(), spot.top(), spot.right(), spot.bottom()
    assert all(abs(a - b) < 6 for a, b in zip(found, wanted)), f"วางที่ {wanted} แต่ Chrome เห็นที่ {found}"


@case(143, SIGN, "เลือกตำแหน่งบนหน้า 1 แล้วคลิกหน้า 2 เพื่อย้ายไปเซ็นหน้านั้น", "ลายเซ็นอยู่หน้า 2 หน้าเดียว")
def test_sign_other_page(ten, monkeypatch):
    ten.view.set_zoom(0.4)
    pump()
    sign(ten, monkeypatch)
    click(ten, 200, 300, page=1)
    pump()
    ten.placement_bar.place.click()
    pictures = [len(ten.document.signatures(n)) for n in range(3)]
    assert pictures == [0, 1, 0], pictures


@case(144, SIGN, "กดบันทึกทั้งที่ลายเซ็นยังลอยอยู่", "ลายเซ็นอยู่ในไฟล์ที่บันทึก ไม่หายเงียบ ๆ")
def test_sign_then_save(ten, monkeypatch):
    sign(ten, monkeypatch)
    ten.save()
    with pymupdf.open(ten.document.path) as doc:
        assert [note.type[1] for note in doc[0].annots()] == ["Stamp"]


@case(145, SIGN, "พิมพ์ชื่อไทยที่มีสระและวรรณยุกต์ทั้ง 4 แบบ รวมแบบลายมือ", "เห็นตัวอักษรครบ ไม่เป็นกล่องสี่เหลี่ยม ไม่ถูกตัดขอบ")
def test_sign_thai(qt):
    d = SignatureDialog(None)
    d.sources.setCurrentIndex(1)
    for style in range(4):
        d.typed.style_box.setCurrentIndex(style)
        d.typed.name.setText("ก")
        low = d.picture().height()
        d.typed.name.setText("ก้")
        assert d.picture().height() > 1.15 * low, f"แบบที่ {style + 1} ไม่เห็นวรรณยุกต์"


# -- watermark ---------------------------------------------------------------

SHAPES = {"ปกติ": {}, "หมุน": {"rot": 90}, "ครอบตัด": {"crop": (100, 100, 500, 700)}, "ครอบตัดและหมุน": {"rot": 270, "crop": (100, 100, 500, 700)},
          "จุดเริ่มไม่อยู่ที่ศูนย์": {"media": (-50, -50, 545, 792)}, "แนวนอนยาว": {"size": (1400, 300)}, "เล็ก": {"size": (300, 250)}}


def shaped(tmp_path, rot=0, crop=None, media=None, size=(595, 842)):
    with pymupdf.open() as doc:
        page = doc.new_page(width=size[0], height=size[1])
        page.insert_text((160, 200), "Hello page", fontsize=20)
        if media:
            page.set_mediabox(pymupdf.Rect(*media))
        if crop:
            page.set_cropbox(pymupdf.Rect(*crop))
        page.set_rotation(rot)
        doc.save(tmp_path / "in.pdf")
    return tmp_path / "in.pdf"


@pytest.mark.parametrize("shape", SHAPES)
@case(146, STAMP, "ใส่ลายน้ำไทยบนหน้าหมุน ครอบตัด แนวนอน และหน้าเล็ก ทั้งทับและอยู่หลัง แล้วลบออก", "อยู่กลางหน้าใน Chrome ลบแล้วหน้าเหมือนเดิมทุกจุด")
def test_stamp(cat, tmp_path, shape):
    path = shaped(tmp_path, **SHAPES[shape])
    before = seen(path)
    for behind in (False, True):
        d = Document(cat, path)
        d.add_watermark(stamps.TextStamp(catalogue=cat, text="สำเนา น้ำใจ", angle=0.0, opacity=0.5), [0], behind)
        d.save(tmp_path / "out.pdf")
        sound(tmp_path / "out.pdf")
        after = seen(tmp_path / "out.pdf")
        x0, y0, x1, y1 = box_of(Image.eval(ImageDiff(before, after), lambda v: 255 if v > 30 else 0), any)
        assert abs((x0 + x1) / 2 / after.width - 0.5) < 0.06 and abs((y0 + y1) / 2 / after.height - 0.5) < 0.12  # marks above Thai letters shift it a little
        again = Document(cat, tmp_path / "out.pdf")
        again.remove_watermarks([m for m in watermark.find(again) if m.sure], [0])
        again.save(tmp_path / "off.pdf")
        assert differing(before, seen(tmp_path / "off.pdf")) == 0


def ImageDiff(a, b):
    from PIL import ImageChops
    return ImageChops.difference(a, b)


@case(147, STAMP, "ใส่ลายน้ำแล้วคัดลอกข้อความในหน้า และแก้บรรทัดเดิม", "ข้อความเดิมคัดลอกได้ครบ แก้แล้วลายน้ำไม่หาย")
def test_stamp_then_edit(ten, tmp_path):
    ten.document.add_watermark(stamps.TextStamp(catalogue=ten.cat, text="ลับ", opacity=0.4), [0])
    ten.view.show_document(ten.document)
    pump()
    edit(ten, "หน้าที่ 1", "เปลี่ยนแล้ว")
    ten.document.save(tmp_path / "o.pdf")
    text = words(tmp_path / "o.pdf")
    assert "เปลี่ยนแล้ว" in text and THAI in text and "ลับ" in text


@case(148, STAMP, "ใส่ลายน้ำ 200 หน้าผ่านหน้าต่างโปรแกรม", "เสร็จใน 15 วินาที ไฟล์ไม่โตเกิน 2 เท่า กดเอาคืนครั้งเดียวหายหมด")
def test_stamp_many(win, make, monkeypatch, tmp_path):
    win.load(make("a.pdf", *[[f"หน้า {n + 1}"] for n in range(200)]))
    pump()
    size = win.document.path.stat().st_size
    fill(monkeypatch, StampDialog, lambda d: d.words.words.setCurrentText("ห้ามเผยแพร่"))
    start = time.time()
    tools.AddWatermark().start(win)
    assert time.time() - start < 15
    win.document.save(tmp_path / "o.pdf")
    assert (tmp_path / "o.pdf").stat().st_size < 2 * size and "ห้ามเผยแพร่" in words(tmp_path / "o.pdf", 199)
    win.undo()
    assert "ห้ามเผยแพร่" not in win.document.doc[199].get_text()


@case(149, STAMP, "พิมพ์อีโมจิหรืออักษรที่ไม่มีฟอนต์เป็นลายน้ำ", "แจ้งเตือนก่อนใส่หรือหลังใส่ ไม่วางกล่องสี่เหลี่ยมเงียบ ๆ")
def test_stamp_missing_letters(ten, monkeypatch, said):
    ten.statusBar().clearMessage()
    fill(monkeypatch, StampDialog, lambda d: d.words.words.setCurrentText("ลับ \U0001f512"))
    tools.AddWatermark().start(ten)
    told = " ".join(said) + ten.statusBar().currentMessage()
    assert "ฟอนต์" in told or not ten.document.dirty, "ลายน้ำมีกล่องสี่เหลี่ยมแทนอักษรที่ไม่มีฟอนต์ โดยไม่แจ้ง"


# -- rotate and delete -------------------------------------------------------

@case(150, TURN, "หมุนหน้า 2-3 ตามเข็ม แล้วหมุนกลับทวนเข็ม", "หมุนเฉพาะหน้าที่เลือก กลับมาเหมือนเดิม")
def test_rotate(ten, monkeypatch, tmp_path):
    before = seen(ten.document.path, 1)
    for turn, angle in ((0, 90), (1, 0)):
        fill(monkeypatch, pages.RotateDialog, lambda d: (d.turn.setCurrentIndex(turn), d.scope.some.setChecked(True),
                                                         d.scope.ranges.setText("2-3")))
        tools.Rotate().start(ten)
        assert [ten.document.doc[n].rotation for n in range(4)] == [0, angle, angle, 0]
    ten.document.save(tmp_path / "o.pdf")
    assert differing(before, seen(tmp_path / "o.pdf", 1)) == 0


@case(151, TURN, "ลบหน้า 2, 4-5 จากเอกสารที่มีสารบัญ", "เหลือหน้าถูกต้อง สารบัญไม่พาไปผิดหน้า เอาคืนได้")
def test_delete(win, make, monkeypatch, tmp_path):
    path = make("a.pdf", *[[f"หน้าที่ {n + 1}"] for n in range(6)])
    with pymupdf.open(path) as doc:
        doc.set_toc([[1, f"บท {n + 1}", n + 1] for n in range(6)])
        doc.save(tmp_path / "b.pdf")
    win.load(str(tmp_path / "b.pdf"))
    pump()
    fill(monkeypatch, pages.DeleteDialog, lambda d: (d.scope.some.setChecked(True), d.scope.ranges.setText("2, 4-5")))
    tools.DeletePages().start(win)
    d = win.document
    assert [d.text_items(n)[0].text for n in range(d.page_count)] == ["หน้าที่ 1", "หน้าที่ 3", "หน้าที่ 6"]
    for _, title, page in d.contents():
        assert title.split()[1] == d.text_items(page)[0].text.split()[1], f"สารบัญ {title} พาไปผิดหน้า"
    win.undo()
    assert win.document.page_count == 6


@case(152, TURN, "สั่งลบทุกหน้า", "แจ้งว่าลบทุกหน้าไม่ได้ เอกสารไม่เปลี่ยน")
def test_delete_all(ten, monkeypatch, said):
    fill(monkeypatch, pages.DeleteDialog, lambda d: (d.scope.some.setChecked(True), d.scope.ranges.setText("1-10")))
    tools.DeletePages().start(ten)
    assert any("อย่างน้อย 1 หน้า" in s for s in said) and ten.document.page_count == 10


# -- every tool --------------------------------------------------------------

@case(153, ALL, "กดเครื่องมือทุกตัวจากหน้าแรกแล้วยกเลิกตอนเลือกไฟล์", "กลับมาหน้าแรก ไม่มีข้อผิดพลาด")
def test_first_screen(win, monkeypatch, said):
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: ("", ""))
    for tool in tools.TOOLS:
        if tool.needs_document:
            tool.start(win)
            assert not win.document and not said, tool.title


@case(154, ALL, "เปิดหน้าต่างเครื่องมือทุกตัวแล้วกดยกเลิก", "เอกสารไม่เปลี่ยน ไม่มีไฟล์ใหม่")
def test_cancel_all(ten, monkeypatch, tmp_path):
    before = set(tmp_path.rglob("*"))
    for kind in (files.SplitDialog, files.ExtractDialog, files.CompressDialog, files.PasswordDialog, SignatureDialog,
                 pages.RotateDialog, pages.DeleteDialog, StampDialog):
        fill(monkeypatch, kind, press=False)
    for tool in (tools.Split, tools.ExtractPages, tools.Compress, tools.SetPassword, tools.Sign, tools.Rotate,
                 tools.DeletePages, tools.AddWatermark, tools.RemoveWatermark):
        tool().start(ten)
    assert not ten.document.dirty and set(tmp_path.rglob("*")) == before and not ten.view.placement
