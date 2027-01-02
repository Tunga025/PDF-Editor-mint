"""TC-156..171: the fonts, watermark, signature and first screen of 1.2.2. Chrome draws the same words as the reference."""
import io
import os
import shutil
import subprocess
import time
from pathlib import Path

import pymupdf
import pytest
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QLabel, QMessageBox, QPushButton

from kit import case, edit, item, pump
from pdfthai import stamps, tools, watermark
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.savedsignatures import png_bytes
from pdfthai.signature import PictureSignature, SignatureDialog
from pdfthai.stampdialog import StampDialog
from pdfthai.tools import files, pages
from pdfthai.writer import Run
from test_f_tools import SHAPES, differing, fill, save_to, seen, shaped, sound, ten, words  # noqa: F401

LOOK, STAMP, SIGN, START = "ฟอนต์ไทย", "ใส่ลายน้ำ", "ใส่ลายเซ็น", "หน้าตาโปรแกรม"
HARD = "ปู่ปี้ ฟ้าผ่า ฎีกา ญู่ ฐานะ น้ำที่ ผู้ใหญ่ เป๊ะ ป๋า ก็ ศิลป์"
# TH Baijam moves ใ, ไ and โ away from a tone mark. HarfBuzz does as the font says and Chrome does not,
# so Chrome can only be the measure for a line without that pair; test_space_after_a_tone_is_what_the_font_asks_for has the pair.
KERNED_AFTER_TONES = {"TH Baijam"}


def line_for(family):
    return HARD.replace("ผู้ใหญ่", "ผู้ ใหญ่") if family in KERNED_AFTER_TONES else HARD


CHROME = os.environ.get("CHROME", "/opt/pw-browsers/chromium")
FAMILIES = Catalogue().families()
SIZE, ROW, WIDE, SCALE, SHEET = 20, 100, 600, 3, 40


def chrome_rows(faces, folder):
    """The hard words in every face, as Chrome draws them, one picture for each face."""
    return [row for n in range(0, len(faces), SHEET) for row in _chrome_sheet(faces[n:n + SHEET], folder)]


def _chrome_sheet(faces, folder):
    if not shutil.which(CHROME) and not Path(CHROME).exists():
        pytest.skip("ไม่มี Chrome ให้เทียบ")
    css = "".join(f"@font-face{{font-family:f{n};src:url('file://{f.path}')}}" for n, f in enumerate(faces))
    rows = "".join(f"<div style=\"position:absolute;white-space:pre;left:60px;top:{n * ROW}px;line-height:{ROW}px;"
                   f"font:{SIZE}px/{ROW}px f{n}\">{line_for(face.family)}</div>" for n, face in enumerate(faces))
    page = folder / "r.html"
    page.write_text(f"<meta charset=utf-8><style>{css}body{{margin:0;background:#fff}}</style>{rows}", "utf-8")
    binary = CHROME if Path(CHROME).is_file() else shutil.which(CHROME)
    subprocess.run([binary, "--headless", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files",
                    "--virtual-time-budget=4000", f"--force-device-scale-factor={SCALE}", f"--window-size={WIDE},{ROW * len(faces)}",
                    f"--screenshot={folder / 'r.png'}", page.as_uri()], capture_output=True, timeout=90, check=True)
    whole = Image.open(folder / "r.png").convert("L")
    return [whole.crop((0, n * ROW * SCALE, WIDE * SCALE, (n + 1) * ROW * SCALE)) for n in range(len(faces))]


def program_rows(cat, styles, folder, line=lambda family: HARD):
    d = Document(cat)
    out = []
    for n, (family, bold, italic) in enumerate(styles):
        if n:
            d.insert_blank(n)
        d.set_text(n, None, [[Run(line(family), family, SIZE, bold=bold, italic=italic)]], (60, 100))
    d.save(folder / "p.pdf")
    for n in range(len(styles)):
        sheet = seen(folder / "p.pdf", n, SCALE).convert("L")
        out.append(sheet.crop((0, 40 * SCALE, sheet.width, 160 * SCALE)))
    return out


def inked(picture):
    return picture.point(lambda v: 255 if v < 150 else 0)


def unlike(a, b):
    """How many dots of ink one picture has where the other has none within a point, whichever way is worse."""
    a, b = inked(a), inked(b)
    (left, _, _, foot), (left2, _, _, foot2) = a.getbbox(), b.getbbox()
    size = max(a.width, b.width) + 60, 400
    sheets = []
    for part, x, y in ((a, left, foot), (b, left2, foot2)):
        sheet = Image.new("L", size)
        sheet.paste(part, (30 - x, 350 - y))
        sheets.append(sheet)
    a, b = sheets
    return max(ImageChops.subtract(x, y.filter(ImageFilter.MaxFilter(7))).histogram()[255] for x, y in ((a, b), (b, a)))


def compare(cat, styles, folder):
    mine = program_rows(cat, styles, folder, line_for)
    chrome = chrome_rows([cat.face(*s) for s in styles], folder)
    bad = {}
    for style, a, b in zip(styles, mine, chrome):
        stray = unlike(a, b)
        if stray > 25:
            bad[" ".join(str(x) for x in style)] = stray
    return bad


@case(156, LOOK, "พิมพ์คำที่มีสระและวรรณยุกต์ซ้อนกันด้วยฟอนต์ไทยทั้ง 46 แบบ", "รูปและตำแหน่งสระวรรณยุกต์ตรงกับที่ Chrome แสดง")
def test_marks(cat, tmp_path):
    bad = compare(Catalogue(), [(f, False, False) for f in FAMILIES], tmp_path)
    assert not bad, f"ต่างจาก Chrome: {bad}"


@case(157, LOOK, "ทำแบบเดียวกันกับตัวหนา ตัวเอียง และหนาเอียง เฉพาะฟอนต์ที่มีไฟล์แบบนั้นจริง", "ตรงกับที่ Chrome แสดง")
def test_marks_styled(tmp_path):
    cat = Catalogue()
    styles = [(f, g.bold, g.italic) for f in FAMILIES for g in cat.faces[f] if g.bold or g.italic]
    assert len(styles) > 40
    bad = compare(cat, styles, tmp_path)
    assert not bad, f"ต่างจาก Chrome: {bad}"


@case(158, LOOK, "คัดลอกข้อความจาก Chrome หลังพิมพ์ด้วยฟอนต์ไทยทั้ง 46 แบบ", "ได้ข้อความเดิมทุกตัว")
def test_copy(tmp_path):
    cat = Catalogue()
    program_rows(cat, [(f, False, False) for f in FAMILIES], tmp_path)
    bad = [f for n, f in enumerate(FAMILIES) if words(tmp_path / "p.pdf", n).strip() != HARD]
    assert not bad, bad


@case(159, LOOK, "บันทึกแล้วเปิดใหม่ คลิกข้อความที่พิมพ์ด้วยฟอนต์ทั้ง 46 แบบ ทั้งปกติและตัวหนา", "โปรแกรมจำฟอนต์และตัวหนาได้ถูก")
def test_known_again(tmp_path):
    cat = Catalogue()
    styles = [(f, bold, False) for f in FAMILIES for bold in (False, True)]
    program_rows(cat, styles, tmp_path)
    d = Document(cat, tmp_path / "p.pdf")
    bad = []
    for n, (family, bold, _) in enumerate(styles):
        run = d.text_items(n)[0].lines[0][0]
        if (run.family, run.bold) != (family, bold):
            bad.append((family, bold, run.family, run.bold))
    assert not bad, bad


@case(160, LOOK, "เปลี่ยนฟอนต์ของข้อความเดิมจากช่องฟอนต์ โดยพิมพ์ชื่อบางส่วนแล้วกด Enter", "ข้อความเปลี่ยนเป็นฟอนต์นั้น บันทึกแล้วยังอยู่")
def test_change_font(win, make, tmp_path):
    from kit import click
    win.load(make("a.pdf", ["สวัสดีน้ำใจ"]))
    pump()
    win.a_select.trigger()
    it = item(win.document, "สวัสดี")
    click(win, (it.bbox[0] + it.bbox[2]) / 2, (it.bbox[1] + it.bbox[3]) / 2)
    pump()
    box = win.format_bar.family
    box.setFocus()
    box.lineEdit().selectAll()
    QTest.keyClicks(box.lineEdit(), "kani")
    popup = box.completer().popup()
    QTest.keyClick(popup, Qt.Key.Key_Down)
    QTest.keyClick(popup, Qt.Key.Key_Return)
    pump()
    win.view.commit()
    win.document.save(tmp_path / "o.pdf")
    again = Document(win.cat, tmp_path / "o.pdf").text_items(0)
    assert [i.text for i in again] == ["สวัสดีน้ำใจ"] and again[0].lines[0][0].family == "Kanit"


@case(161, LOOK, "เปิดไฟล์ที่ใช้ TH Sarabun New ในเครื่องที่ไม่มีฟอนต์นั้น แล้วแก้ข้อความ", "ใช้ TH Sarabun New ที่มากับโปรแกรม ไม่เป็นกล่องสี่เหลี่ยม")
def test_missing_font(cat, make, tmp_path):
    path = Path(make("a.pdf", ["เอกสารราชการ"]))
    with pymupdf.open(path) as doc:
        for x in range(1, doc.xref_length()):
            for key in ("BaseFont", "FontName"):
                kind, value = doc.xref_get_key(x, key)
                if kind == "name":
                    doc.xref_set_key(x, key, "/ABCDEF+THSarabunNew")
        doc.save(tmp_path / "b.pdf")
    d = Document(cat, tmp_path / "b.pdf")
    it = item(d, "เอกสาร")
    assert it.lines[0][0].family == "TH Sarabun New"
    d.set_text(0, it, [[Run("แก้ที่นี่แล้ว", it.lines[0][0].family, 16)]], it.origin)
    d.save(tmp_path / "c.pdf")
    assert words(tmp_path / "c.pdf").strip() == "แก้ที่นี่แล้ว"


# -- watermark over the whole page ------------------------------------------

def quarters(before, after):
    """How many of the 16 parts of the page the watermark reaches."""
    change = ImageChops.difference(before, after).convert("L").point(lambda v: 255 if v > 12 else 0)
    w, h = change.size
    return sum(bool(change.crop((x * w // 4, y * h // 4, (x + 1) * w // 4, (y + 1) * h // 4)).getbbox())
               for x in range(4) for y in range(4))


@pytest.mark.parametrize("shape", SHAPES)
@case(162, STAMP, "ใส่ลายน้ำแบบซ้ำทั่วหน้า บนหน้าหมุน ครอบตัด แนวนอน และหน้าเล็ก แล้วลบออก", "กระจายทั่วหน้า ลบแล้วหน้าเหมือนเดิมทุกจุด")
def test_repeated(cat, tmp_path, shape):
    path = shaped(tmp_path, **SHAPES[shape])
    before = seen(path)
    picture = io.BytesIO()
    Image.new("RGB", (120, 60), "red").save(picture, "PNG")
    for stamp in (stamps.TextStamp(catalogue=cat, text="สำเนา น้ำใจ", opacity=0.5, layout=stamps.Repeated()),
                  stamps.PictureStamp(picture=picture.getvalue(), opacity=0.5, layout=stamps.Repeated())):
        for behind in (False, True):
            d = Document(cat, path)
            d.add_watermark(stamp, [0], behind)
            d.save(tmp_path / "o.pdf")
            sound(tmp_path / "o.pdf")
            assert quarters(before, seen(tmp_path / "o.pdf")) >= 14
            again = Document(cat, tmp_path / "o.pdf")
            again.remove_watermarks([m for m in watermark.find(again) if m.sure], [0])
            again.save(tmp_path / "off.pdf")
            assert differing(before, seen(tmp_path / "off.pdf")) == 0


@case(163, STAMP, "ใส่ลายน้ำซ้ำทั่วหน้าในเอกสาร 200 หน้าผ่านหน้าต่างโปรแกรม แล้วแก้ข้อความ", "เสร็จใน 15 วินาที ไฟล์ไม่โตเกิน 2 เท่า แก้แล้วลายน้ำยังอยู่")
def test_repeated_many(win, make, monkeypatch, tmp_path):
    win.load(make("a.pdf", *[[f"หน้า {n + 1}"] for n in range(200)]))
    pump()
    size = win.document.path.stat().st_size
    fill(monkeypatch, StampDialog, lambda d: d.words.words.setCurrentText("ห้ามเผยแพร่"))
    start = time.time()
    tools.AddWatermark().start(win)
    assert time.time() - start < 15
    many = words_count(win.document, "ห้ามเผยแพร่")
    assert many > 5, "ค่าเริ่มต้นไม่ได้ซ้ำทั่วหน้า"
    start = time.time()
    edit(win, "หน้า 1", "แก้แล้ว")
    assert time.time() - start < 5, f"แก้หนึ่งบรรทัดใช้เวลา {time.time() - start:.1f} วินาที"
    win.document.save(tmp_path / "o.pdf")
    assert (tmp_path / "o.pdf").stat().st_size < 2 * size
    assert words_count(win.document, "ห้ามเผยแพร่") == many


def words_count(document, text, page=0):
    return document.doc[page].get_text().count(text)


# -- signature from a picture -------------------------------------------------

def photographed(folder, light, shadow=0):
    """A signature on paper of some lightness, darker towards one side."""
    paper = Image.new("RGB", (900, 500))
    pen = ImageDraw.Draw(paper)
    for x in range(900):
        shade = light - shadow * x // 900
        pen.line((x, 0, x, 500), fill=(shade, shade, max(0, shade - 8)))
    pen.line([(200, 300), (300, 180), (380, 320), (480, 200), (560, 310), (700, 220)], fill=(25, 35, 110), width=9, joint="curve")
    paper = paper.filter(ImageFilter.GaussianBlur(1))
    paper.save(folder / "sign.jpg", quality=85)
    return folder / "sign.jpg"


@pytest.mark.parametrize("light,shadow", ((250, 0), (190, 0), (220, 40), (230, 90)))
@case(164, SIGN, "ใช้รูปถ่ายลายเซ็นบนกระดาษขาว กระดาษเทา และรูปที่มีเงาด้านหนึ่ง", "เหลือแต่เส้นหมึก กระดาษหายหมด")
def test_photo(qt, tmp_path, light, shadow):
    source = PictureSignature()
    source.load(str(photographed(tmp_path, light, shadow)))
    ink = Image.open(io.BytesIO(png_bytes(source.picture())))
    solid = ink.getchannel("A").point(lambda v: 255 if v > 60 else 0)
    assert 480 < ink.width < 540 and 120 < ink.height < 180, f"ขอบกระดาษยังติดมา ขนาด {ink.size}"
    share = solid.histogram()[255] / (ink.width * ink.height)
    assert 0.03 < share < 0.15, f"ส่วนที่ทึบ {share:.0%}"


@case(165, SIGN, "เลือกไฟล์รูปลายเซ็นที่เสีย หรือรูปขาวล้วน", "แจ้งเตือน ไม่ให้ไปต่อ")
def test_bad_photo(qt, said, tmp_path):
    (tmp_path / "bad.png").write_bytes(b"not a picture")
    Image.new("RGB", (300, 200), "white").save(tmp_path / "white.png")
    d = SignatureDialog(None)
    d.sources.setCurrentWidget(d.from_picture)
    for name in ("bad.png", "white.png"):
        d.from_picture.load(str(tmp_path / name))
        assert d.problem(), name


# -- extracted pages ----------------------------------------------------------

@case(166, "แยกไฟล์และแยกหน้า", "แยกหน้าสลับลำดับ 5, 1, 3 จากเอกสารที่มีสารบัญและลิงก์", "สารบัญและลิงก์พาไปหน้าที่ถูกต้องในไฟล์ใหม่")
def test_carried(cat, make, tmp_path):
    path = make("a.pdf", *[[f"หน้าที่ {n + 1}"] for n in range(5)])
    with pymupdf.open(path) as doc:
        doc.set_toc([[1, "บท 1", 1], [2, "บท 2", 2], [3, "บท 3", 3], [1, "บท 5", 5]])
        doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "page": 4, "to": pymupdf.Point(0, 0), "from": pymupdf.Rect(60, 90, 200, 110)})
        doc.save(tmp_path / "b.pdf")
    Document(cat, tmp_path / "b.pdf").extract_pages([4, 0, 2], tmp_path / "c.pdf")
    sound(tmp_path / "c.pdf")
    with pymupdf.open(tmp_path / "c.pdf") as doc:
        assert [ln["page"] for ln in doc[1].get_links()] == [0]
        for _, title, page in doc.get_toc():
            assert title.split()[1] == doc[page - 1].get_text().split()[1]
        assert len(doc.get_toc()) == 3


# -- windows ------------------------------------------------------------------

DIALOGS = {"แยกไฟล์": (tools.Split, files.SplitDialog), "แยกหน้า": (tools.ExtractPages, files.ExtractDialog),
           "หมุน": (tools.Rotate, pages.RotateDialog),
           "ลบหน้า": (tools.DeletePages, pages.DeleteDialog), "ใส่ลายน้ำ": (tools.AddWatermark, StampDialog),
           "รหัสผ่าน": (tools.SetPassword, files.PasswordDialog)}


@pytest.mark.parametrize("name", DIALOGS)
@pytest.mark.parametrize("key,result", ((Qt.Key.Key_Return, 1), (Qt.Key.Key_Escape, 0)))
@case(167, "เครื่องมือทุกตัว", "กด Enter และ Esc ในหน้าต่างเครื่องมือทั้ง 7 แบบ", "Enter ทำต่อ Esc ยกเลิก")
def test_keys(ten, monkeypatch, name, key, result):  # noqa: F811
    tool, kind = DIALOGS[name]
    ended = []

    def run(dialog):
        dialog.show()
        if kind is files.PasswordDialog:
            dialog.password.setText("ab")
            dialog.again.setText("ab")
        QTest.keyClick(dialog.focusWidget() or dialog, key)
        ended.append((dialog.isVisible(), dialog.result()))
        dialog.hide()
        return 0
    monkeypatch.setattr(kind, "exec", run)
    tool().start(ten)
    assert ended == [(False, result)]


def visible_parts(window, kind):
    return [w for w in window.findChildren(kind) if w.isVisible()]


@pytest.mark.parametrize("size", ((1366, 700), (1024, 600), (1920, 1000)))
@case(168, START, "หน้าแรกบนจอ 1366x768, 1024x600 และ 1920x1080", "เครื่องมือครบทุกตัว ข้อความไม่ถูกตัด เลื่อนถึงได้ทุกปุ่ม")
def test_first_screen_sizes(win, size):
    win.resize(*size)
    pump(100)
    tiles = [b for b in visible_parts(win, QPushButton) if b.objectName() == "tile"]
    assert len(tiles) == len(tools.FAVORED)
    for tile in tiles:
        for label in tile.findChildren(QLabel):
            if label.text():
                need = label.heightForWidth(label.width()) if label.wordWrap() else label.sizeHint().height()
                assert label.height() >= need - 1, f"{tile.accessibleName()}: ข้อความถูกตัด"
                assert label.wordWrap() or label.width() >= label.sizeHint().width() - 1, f"{tile.accessibleName()}: ชื่อถูกตัด"
    tops = sorted((t.mapTo(win, QPoint(0, 0)).x(), t.mapTo(win, QPoint(0, 0)).y(), t.height()) for t in tiles)
    for (x, y, h), (x2, y2, _) in zip(tops, tops[1:]):
        assert x != x2 or y + h <= y2 + 1, "ปุ่มซ้อนกัน"


@case(169, START, "คลิกปุ่มเครื่องมือทุกปุ่มบนหน้าแรกด้วยเมาส์แล้วยกเลิก", "แต่ละปุ่มเริ่มเครื่องมือของตัวเอง ไม่มีข้อผิดพลาด")
def test_tiles_click(win, monkeypatch, said):
    from PySide6.QtWidgets import QFileDialog
    win.show_home("tools")
    pump()
    asked, started = [], []
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: (asked.append(1), ([], ""))[1])
    monkeypatch.setattr(QDialog, "exec", lambda d: 0)
    for kind in {type(t) for t in tools.TOOLS}:
        old = kind.start
        monkeypatch.setattr(kind, "start", lambda self, window, old=old: (started.append(self.title), old(self, window))[1])
    for title in [t.title for t in tools.TOOLS]:
        tile = next(b for b in visible_parts(win, QPushButton) if b.objectName() == "tile" and b.accessibleName() == title)
        QTest.mouseClick(tile, Qt.MouseButton.LeftButton)
        pump()
        assert started[-1] == title and not win.document
    assert not said and len(asked) >= 8


@case(170, START, "อ่านคำอธิบายของเครื่องมือทุกตัว", "เป็นภาษาไทย บอกว่าทำอะไร ไม่ซ้ำกัน ใช้เลขอารบิก")
def test_descriptions():
    texts = [t.description for t in tools.TOOLS]
    assert len(set(texts)) == len(texts)
    for text in texts:
        assert len(text) >= 15 and any("ก" <= c <= "ฮ" for c in text) and not any("๐" <= c <= "๙" for c in text), text


@case(171, LOOK, "ค้นหาคำว่า ผู้ใหญ่ ในโปรแกรม หลังพิมพ์ด้วยฟอนต์ไทยทั้ง 46 แบบ", "หาเจอทุกฟอนต์")
def test_found(tmp_path):
    cat = Catalogue()
    program_rows(cat, [(f, False, False) for f in FAMILIES], tmp_path)
    d = Document(cat, tmp_path / "p.pdf")
    missed = [f for n, f in enumerate(FAMILIES) if not d.find(n, "ผู้ใหญ่")]
    assert not missed, f"หาไม่เจอ {len(missed)} ฟอนต์: {missed}"
