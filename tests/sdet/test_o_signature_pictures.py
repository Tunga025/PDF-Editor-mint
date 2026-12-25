"""TC-301..312: signatures from photos and scans, and signatures that the program remembers (1.2.9)."""
import io
import math
import random
import time

import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from PySide6.QtWidgets import QDialog, QMessageBox

from kit import case, pump

pytest.importorskip("pdfthai.savedsignatures", reason="ต้องใช้โปรแกรมเวอร์ชัน 1.2.9 ขึ้นไป")
from pdfthai import savedsignatures, tools
from pdfthai.signature import PictureSignature, SignatureDialog, png_bytes

PHOTO, KEPT = "ลายเซ็นจากรูป", "ลายเซ็นที่จำไว้"
SIZE = 1200, 800
PAPER, INK = (238, 236, 230), (38, 52, 140)


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    """Never the real folder of the person who runs the tests."""
    monkeypatch.setattr(savedsignatures, "folder", lambda: tmp_path / "kept" / "signatures")


def shape(size=SIZE, pen=8):
    """Where the ink of a made-up signature is: (mask, its box)."""
    mask = Image.new("L", size, 0)
    w, h = size
    wave = [(w * (.25 + .5 * t / 200), h * (.5 + .16 * math.sin(t / 9) * (1 - t / 330))) for t in range(201)]
    draw = ImageDraw.Draw(mask)
    draw.line(wave, fill=255, width=pen, joint="curve")
    draw.line([(w * .3, h * .7), (w * .76, h * .66)], fill=255, width=pen)
    return mask


def photo(paper=PAPER, ink=INK, table=None, before=None, light=None, noise=6):
    picture = Image.new("RGB", SIZE, table or paper)
    draw = ImageDraw.Draw(picture)
    if table:
        draw.polygon([(110, 80), (1090, 60), (1110, 730), (90, 750)], fill=paper)
    if before:
        before(draw)
    picture.paste(ink, mask=shape())
    picture = picture.filter(ImageFilter.GaussianBlur(1))
    if light:
        picture = ImageChops.multiply(picture, light().convert("RGB"))
    grain = Image.effect_noise(SIZE, noise).convert("RGB")
    return ImageChops.add(picture, grain, 1, -128)


def half_shadow():
    light = Image.new("L", SIZE, 255)
    ImageDraw.Draw(light).polygon([(700, 0), (1200, 0), (1200, 800), (450, 800)], fill=140)
    return light.filter(ImageFilter.GaussianBlur(20))


def graph(draw):
    for at in range(0, 1200, 60):
        draw.line((at, 0, at, 800), fill=(170, 195, 220), width=2)
        draw.line((0, at, 1200, at), fill=(170, 195, 220), width=2)


def loaded(path):
    source = PictureSignature()
    source.load(str(path))
    return source


def pil(image):
    return Image.open(io.BytesIO(png_bytes(image))).convert("RGBA")


def like_the_ink(picture):
    """How much of the ink is there, and how much else, both as parts of the ink."""
    mask = shape()
    mask = mask.crop(mask.getbbox())
    alpha = picture.getchannel("A").resize(mask.size)
    ink = sum(mask.point(lambda v: v > 128).getdata())
    there = sum(a > 110 and m > 128 for a, m in zip(alpha.getdata(), mask.getdata()))
    wide = mask.filter(ImageFilter.MaxFilter(15))
    other = sum(a > 60 and m == 0 for a, m in zip(alpha.getdata(), wide.getdata()))
    return there / ink, other / ink


LOOKS = {"เงามือ": dict(light=half_shadow), "โต๊ะไม้": dict(table=(150, 105, 70)), "โต๊ะสีอ่อน": dict(table=(205, 203, 200)),
         "กระดาษเหลือง": dict(paper=(245, 225, 130)), "กระดาษฟ้า": dict(paper=(190, 215, 240)), "กระดาษกราฟ": dict(before=graph),
         "หมึกแดง": dict(ink=(190, 40, 45)), "หมึกเขียว": dict(ink=(30, 120, 70))}


@pytest.mark.parametrize("look", LOOKS)
@case(301, PHOTO, "รูปถ่ายที่มีเงามือ เห็นโต๊ะ กระดาษสี กระดาษกราฟ และหมึกหลายสี", "เหลือลายเซ็นครบ พื้นหลังหายหมด")
def test_photos(qt, tmp_path, look):
    photo(**LOOKS[look]).save(tmp_path / "a.jpg", quality=88)
    picture = loaded(tmp_path / "a.jpg").picture()
    assert picture, "ไม่พบลายเซ็นในรูป"
    there, other = like_the_ink(pil(picture))
    assert there > 0.8 and other < 0.05, f"หมึกอยู่ {there:.0%} มีสิ่งอื่นติดมา {other:.0%}"


@case(302, PHOTO, "สแกนขาวดำที่มีจุดรบกวนเต็มหน้า", "เตรียมรูปเสร็จใน 8 วินาที โปรแกรมไม่ค้าง")
def test_specks(qt, tmp_path):
    photo().resize((800, 533)).convert("1").save(tmp_path / "a.png")
    start = time.monotonic()
    loaded(tmp_path / "a.png")
    took = time.monotonic() - start
    assert took < 8, f"โปรแกรมค้าง {took:.0f} วินาที"


@case(303, PHOTO, "รูปแนวตั้งจากมือถือ 12 ล้านจุดที่บันทึกทิศทางไว้", "ลายเซ็นตั้งตรง เสร็จใน 8 วินาที")
def test_phone(qt, tmp_path):
    turned = photo().resize((4000, 2667)).transpose(Image.Transpose.ROTATE_90)
    tag = Image.Exif()
    tag[0x112] = 6
    turned.save(tmp_path / "a.jpg", exif=tag, quality=90)
    start = time.monotonic()
    picture = loaded(tmp_path / "a.jpg").picture()
    assert time.monotonic() - start < 8
    assert like_the_ink(pil(picture))[0] > 0.8


@pytest.mark.parametrize("kind", ("webp", "bmp", "cmyk.jpg", "gray.png", "โปร่งใส.png"))
@case(304, PHOTO, "รูปแบบ WebP, BMP, JPG แบบ CMYK, ขาวเทา และ PNG โปร่งใส", "เปิดได้ เหลือลายเซ็นครบ")
def test_kinds(qt, tmp_path, kind):
    picture = photo()
    if kind.startswith("cmyk"):
        picture = picture.convert("CMYK")
    elif kind.startswith("gray"):
        picture = picture.convert("L")
    elif kind.startswith("โปร่งใส"):
        picture = Image.new("RGBA", SIZE, (0, 0, 0, 0))
        picture.paste((*INK, 255), mask=shape())
    path = tmp_path / f"ลายเซ็น.{kind}"
    picture.save(path)
    there, other = like_the_ink(pil(loaded(path).picture()))
    assert there > 0.8 and other < 0.05, f"หมึกอยู่ {there:.0%} มีสิ่งอื่นติดมา {other:.0%}"


@case(305, PHOTO, "เลือกรูปที่ใช้ได้ แล้วเลือกรูปกระดาษเปล่า", "ไม่แสดงรูปเดิมค้างไว้ และไปต่อไม่ได้")
def test_empty_after_good(qt, said, tmp_path):
    photo().save(tmp_path / "a.png")
    Image.new("RGB", SIZE, "white").save(tmp_path / "b.png")
    dialog = SignatureDialog(None)
    dialog.sources.setCurrentWidget(dialog.from_picture)
    dialog.from_picture.load(str(tmp_path / "a.png"))
    dialog.from_picture.load(str(tmp_path / "b.png"))
    assert dialog.problem(), "ไปต่อได้ทั้งที่ไม่มีลายเซ็น"
    assert dialog.from_picture._sample.pixmap().isNull(), "ยังแสดงลายเซ็นจากรูปก่อนหน้า"


def sign(window, monkeypatch, fill):
    """Run the tool as a person does: fill in the window and go on. Gives the dialog that was shown."""
    shown = []

    def run(dialog):
        shown.append(dialog)
        fill(dialog)
        dialog.accept()
        return dialog.result()

    monkeypatch.setattr(SignatureDialog, "exec", run)
    tools.Sign().start(window)
    pump()
    return shown[0]


def from_photo(path):
    def fill(dialog):
        dialog.sources.setCurrentWidget(dialog.from_picture)
        dialog.from_picture.load(str(path))
    return fill


def in_chrome(path):
    """The first page in grey as PDFium, which Chrome and Edge use, shows it."""
    page = pdfium.PdfDocument(str(path))[0]
    return page.render(scale=100 / 72, may_draw_forms=True).to_pil().convert("L").tobytes()


@case(306, PHOTO, "วางลายเซ็นจากรูปทับข้อความ บันทึก แล้วเปิดด้วย Chrome", "เห็นข้อความใต้ลายเซ็น ไม่มีกรอบขาวบัง")
def test_see_through(win, make, monkeypatch, tmp_path):
    photo().save(tmp_path / "a.jpg", quality=88)
    win.load(make("a.pdf", *[["ข้อความ " * 9] * 17], step=40))
    before = in_chrome(win.document.path)
    sign(win, monkeypatch, from_photo(tmp_path / "a.jpg"))
    win.view.commit()
    win.document.save(tmp_path / "s.pdf")
    after = in_chrome(tmp_path / "s.pdf")
    assert len(before) == len(after)
    dark = sum(v < 100 for v in before)
    gone = sum(b < 100 and a > 190 for b, a in zip(before, after))
    new = sum(b > 200 and a < 150 for b, a in zip(before, after))
    assert new > 100, "ไม่เห็นลายเซ็น"
    assert gone < 0.01 * dark, f"ข้อความถูกบัง {gone} จาก {dark} จุด"


@case(307, KEPT, "ใส่ลายเซ็นจากรูป ปิดแล้วเปิดหน้าต่างลายเซ็นใหม่", "ลายเซ็นเดิมถูกเลือกไว้ให้แล้ว วางได้ทันทีและเหมือนเดิม")
def test_offered(win, make, monkeypatch, tmp_path):
    photo().save(tmp_path / "a.jpg")
    win.load(make("a.pdf", ["x"]))
    first = sign(win, monkeypatch, from_photo(tmp_path / "a.jpg")).picture()
    win.view.commit()
    (tmp_path / "a.jpg").unlink()
    again = sign(win, monkeypatch, lambda dialog: None)
    assert again.current() is again.remembered
    assert again.picture().size() == first.size() and win.view.placement
    win.view.commit()
    assert len(win.document.signatures(0)) == 2 and len(savedsignatures.every_one()) == 1


@case(308, KEPT, "เอาเครื่องหมายจำลายเซ็นออก", "ไม่มีลายเซ็นเหลือในเครื่อง")
def test_not_kept(win, make, monkeypatch):
    win.load(make("a.pdf", ["x"]))
    sign(win, monkeypatch, lambda d: (d.sources.setCurrentIndex(1), d.typed.name.setText("น้ำใจ"), d.remember.setChecked(False)))
    assert win.view.placement and savedsignatures.every_one() == []


@case(309, KEPT, "เปิดหน้าต่างลายเซ็นแล้วกดยกเลิก", "ไม่จำลายเซ็นที่ไม่ได้ใช้")
def test_cancelled(qt):
    dialog = SignatureDialog(None)
    dialog.sources.setCurrentIndex(1)
    dialog.typed.name.setText("น้ำใจ")
    dialog.reject()
    assert dialog.result() == QDialog.DialogCode.Rejected and savedsignatures.every_one() == []


def keep(count):
    for n in range(count):
        image = SignatureDialog(None)
        image.sources.setCurrentIndex(1)
        image.typed.name.setText(f"ชื่อที่ {n + 1}")
        savedsignatures.remember(image.picture())
        time.sleep(0.01)


@case(310, KEPT, "จำไว้ 3 ลายเซ็น เลือกอันเก่าสุด แล้วเปิดใหม่", "ได้อันที่เลือก และอันที่ใช้ล่าสุดขึ้นก่อน")
def test_choose_old(win, make, monkeypatch):
    keep(3)
    win.load(make("a.pdf", ["x"]))
    oldest = savedsignatures.every_one()[-1]
    used = sign(win, monkeypatch, lambda d: d.remembered.list.setCurrentRow(2))
    assert png_bytes(used.picture()) == png_bytes(oldest.image)
    assert savedsignatures.every_one()[0].path == oldest.path and len(savedsignatures.every_one()) == 3


@case(311, KEPT, "ลบลายเซ็นที่จำไว้ทีละอันจนหมด", "ถามก่อนลบ ไฟล์หายจากเครื่อง และลายเซ็นในเอกสารยังอยู่")
def test_forget(win, make, monkeypatch):
    keep(2)
    win.load(make("a.pdf", ["x"]))
    sign(win, monkeypatch, lambda dialog: None)
    win.view.commit()
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[2]) or QMessageBox.StandardButton.Yes)
    dialog = SignatureDialog(None)
    dialog.remembered._remove()
    dialog.remembered._remove()
    assert len(asked) == 2 and not list(savedsignatures.folder().glob("*.png"))
    assert dialog.problem() and len(win.document.signatures(0)) == 1
    assert SignatureDialog(None).sources.count() == 3


@case(312, KEPT, "มีไฟล์เสียและไฟล์อื่นปนในที่เก็บลายเซ็น และจำไว้ 40 อัน", "เปิดหน้าต่างได้ใน 2 วินาที แสดงเฉพาะลายเซ็นที่ใช้ได้")
def test_damaged_store(qt):
    keep(40)
    folder = savedsignatures.folder()
    (folder / "bad.png").write_bytes(random.Random(1).randbytes(500))
    (folder / "note.txt").write_text("x")
    start = time.monotonic()
    dialog = SignatureDialog(None)
    assert time.monotonic() - start < 2 and dialog.remembered.list.count() == 40
