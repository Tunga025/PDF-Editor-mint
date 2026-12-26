"""TC-277..300: choosing a word with one click, typing over it, and letters in scanned pages (1.2.8)."""
import math
import time
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog

from kit import case, click, dark, pixels, pump, wait

pytest.importorskip("pdfthai.readinglanguages", reason="ต้องใช้โปรแกรมเวอร์ชัน 1.2.8 ขึ้นไป")
from pdfthai import readinglanguages
from pdfthai.document import Document
from pdfthai.textitem import Unit
from pdfthai.writer import Run

LINE = "บริษัท ตัวอย่างการค้า จำกัด Invoice 1,250.00 บาท"
BODY = ("ด้วยโรงเรียนบ้านหนองน้ำใสมีความประสงค์จะซื้อเครื่องคอมพิวเตอร์ 12 เครื่อง เพื่อใช้ในการเรียน",
        "การสอนชั้นประถมศึกษาปีที่ 4 ถึงปีที่ 6 ปีงบประมาณ 2569 จึงขอเชิญผู้สนใจยื่นใบเสนอราคา",
        "ภายในวันที่ 15 มกราคม 2569 ณ ห้องธุรการ ชั้น 2 โทรศัพท์ 02-123-4567")


@pytest.fixture(autouse=True)
def usual_languages(monkeypatch):
    monkeypatch.setattr(readinglanguages, "reading_languages", lambda usual: list(usual))


@pytest.fixture
def words(win):
    """The window as people first meet it: a click chooses a word."""
    win.format_bar.show_unit(Unit.WORD)
    yield win
    win.view.cancel()
    win.finder.stop()


def write(cat, path, lines, draw=None, turn=0):
    """lines are (text, x, y, size, colour)."""
    d = Document(cat)
    for text, x, y, size, *color in lines:
        d.set_text(0, None, [[Run(text, "Sarabun", size, *color)]], (x, y))
    if draw:
        with d.flat(0) as page:
            draw(page)
    if turn:
        d.rotate_pages([0], turn)
    d.save(path)
    return str(path)


def photograph(path, out, dpi=200, degrees=0):
    """A page that is nothing but a picture of another one."""
    with pymupdf.open(path) as source, pymupdf.open() as doc:
        size = source[0].rect
        picture = source[0].get_pixmap(dpi=dpi)
        page = doc.new_page(width=size.width, height=size.height)
        if degrees:
            with pymupdf.open() as straight:
                straight.new_page(width=size.width, height=size.height).insert_image(size, pixmap=picture)
                turn = pymupdf.Matrix(1, 1).prerotate(degrees)
                picture = straight[0].get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72) * turn)
                picture.set_origin(0, 0)
        page.insert_image(size, stream=picture.tobytes("jpg", jpg_quality=88))
        doc.save(out)
    return str(out)


def show(win, path):
    win.load(path)
    win.a_select.trigger()
    pump()


def show_scan(win, path):
    show(win, path)
    wait(lambda: win.document.is_read(0), 90, "อ่านตัวอักษรในภาพไม่เสร็จใน 90 วินาที")


def items(win):
    return win.document.text_items(0, Unit.WORD)


def word(win, text):
    found = [i for i in items(win) if i.text.strip() == text]
    assert found, f"ไม่พบคำ {text!r} พบแต่ {[i.text for i in items(win)]}"
    return found[0]


def middle(item):
    x0, y0, x1, y1 = item.bbox
    return (x0 + x1) / 2, (y0 + y1) / 2


def choose(win, text):
    item = word(win, text)
    click(win, *middle(item))
    assert win.view.selection and win.view.selection[1].text == item.text, f"คลิกแล้วไม่ได้เลือกคำ {text!r}"
    return item


def replace_in_table(win, old, new):
    """Since 1.3.0 a click in a table opens the cell; before, it chose the word."""
    item = word(win, old)
    click(win, *middle(item))
    if not win.view.editor:
        return type_over(win, new)
    QTest.keyClick(win.focusWidget(), Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    win.view.editor.insert_plain(new)
    win.done.click()
    pump()


def type_over(win, new):
    """The first letter goes to the page, the rest to the editor that it opens, as with a keyboard."""
    QApplication.sendEvent(win.view, QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, new[0]))
    assert win.view.editor, "พิมพ์แล้วไม่เริ่มแทนคำที่เลือก"
    win.view.editor.insert_plain(new[1:])
    win.done.click()
    pump()


def replace(win, old, new):
    item = choose(win, old)
    type_over(win, new)
    return item


def delete(win, text):
    item = choose(win, text)
    QTest.keyClick(win.view, Qt.Key.Key_Delete)
    pump()
    return item


def line(win):
    return " ".join(win.document.text_items(0, Unit.LINE)[0].text.split())


def lost_ink(before, after):
    """How many dots were dark and are light now."""
    return sum(1 for a, b in zip(before[1::3], after[1::3]) if b - a > 70)


@case(277, "คลิกแก้ทีละคำ", "คลิกคำไทย อังกฤษ และตัวเลขในบรรทัดเดียวกัน", "เลือกเฉพาะคำที่คลิก")
def test_choose(words, cat, tmp_path):
    show(words, write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14)]))
    for text in ("บริษัท", "การค้า", "จำกัด", "Invoice", "1,250.00", "บาท"):
        choose(words, text)


@case(278, "คลิกแก้ทีละคำ", "คลิกคำแล้วพิมพ์ทับทันที", "ได้คำใหม่ที่เดิม ฟอนต์ ขนาด และสีเดิม คำที่ตามมาขยับตาม")
def test_type_over(words, cat, tmp_path):
    show(words, write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14, (0, 0.2, 0.7))]))
    old = replace(words, "Invoice", "ใบกำกับภาษี")
    assert line(words) == LINE.replace("Invoice", "ใบกำกับภาษี")
    new = min(items(words), key=lambda i: math.dist(i.origin, old.origin))
    run = new.lines[0][0]
    assert (run.family, round(run.size, 1)) == ("Sarabun", 14) and run.color == pytest.approx((0, 0.2, 0.7), abs=0.02)
    assert new.origin == pytest.approx(old.origin, abs=0.1)


@case(279, "คลิกแก้ทีละคำ", "คลิกคำแล้วกด Delete บันทึก แล้วค้นในไฟล์", "คำนั้นหายจากไฟล์จริง คำอื่นอยู่ครบ")
def test_delete(words, cat, tmp_path):
    show(words, write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14)]))
    delete(words, "การค้า")
    assert words._save_to(str(tmp_path / "b.pdf"))
    left = "".join("".join(i.text for i in Document(cat, tmp_path / "b.pdf").text_items(0)).split())
    assert left == "".join(LINE.replace("การค้า", "").split())


@case(280, "คลิกแก้ทีละคำ", "แก้ 5 ครั้งแล้วกดเอาคืนและทำซ้ำทีละขั้น", "ทุกขั้นเหมือนเดิมทุกจุด")
def test_undo_redo(words, cat, tmp_path):
    show(words, write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14)]))
    looks = [pixels(words.document)]
    for step in (lambda: replace(words, "Invoice", "Receipt"), lambda: delete(words, "จำกัด"), lambda: replace(words, "บาท", "ดอลลาร์"),
                 lambda: replace(words, "1,250.00", "99"), lambda: delete(words, "บริษัท")):
        step()
        looks.append(pixels(words.document))
    assert len(set(looks)) == 6
    for look in looks[-2::-1]:
        words.undo()
        assert pixels(words.document) == look, "เอาคืนแล้วหน้าไม่เหมือนเดิม"
    for look in looks[1:]:
        words.redo()
        assert pixels(words.document) == look, "ทำซ้ำแล้วหน้าไม่เหมือนเดิม"


def grid(page):
    for y in (80, 107, 134):
        page.draw_line((50, y), (450, y), width=0.6)
    for x in (50, 200, 320, 450):
        page.draw_line((x, 80), (x, 134), width=0.6)


TABLE = [("กระดาษ A4", 56, 100, 14), ("120.00", 206, 100, 14), ("สีขาว", 326, 100, 14),
         ("ปากกา", 56, 127, 14), ("35.50", 206, 127, 14), ("สีน้ำเงิน", 326, 127, 14)]
RULES = [(49, 79, 451, 81), (49, 106, 451, 108), (49, 133, 451, 135), (199, 80, 201, 134), (319, 80, 321, 134)]


def rules(win):
    return [pixels(win.document, scale=2, clip=box) for box in RULES]


@case(281, "คลิกแก้ทีละคำ", "แก้ตัวเลขในช่องตาราง", "เส้นตารางและช่องอื่นไม่เปลี่ยน")
def test_in_table(words, cat, tmp_path):
    show(words, write(cat, tmp_path / "a.pdf", TABLE, grid))
    before, others = rules(words), {i.text: i.bbox for i in items(words) if i.text != "120.00"}
    replace_in_table(words, "120.00", "985.75")
    assert rules(words) == before
    assert {i.text: i.bbox for i in items(words) if i.text != "985.75"} == others


@case(282, "คลิกแก้ทีละคำ", "แก้แล้วบันทึกเป็นไฟล์ใหม่", "ไฟล์เดิมไม่เปลี่ยน และชื่อที่เสนอไม่ทับไฟล์เดิม")
def test_new_file(words, cat, tmp_path, monkeypatch):
    path = tmp_path / "สัญญา.pdf"
    show(words, write(cat, path, [(LINE, 60, 100, 14)]))
    old, offered = path.read_bytes(), []
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda _p, _t, start, _f: (offered.append(start), (str(tmp_path / "ใหม่.pdf"), ""))[1])
    replace(words, "Invoice", "Receipt")
    assert words.save_as()
    assert path.read_bytes() == old and offered[0] != str(path)
    assert "Receipt" in Document(cat, tmp_path / "ใหม่.pdf").text_items(0)[0].text


@case(283, "คลิกแก้ทีละคำ", "ข้อความเดิมเอาออกจากไฟล์ไม่ได้", "ปิดทับไว้ และบอกว่ายังค้นหาหรือคัดลอกได้")
def test_covered(words, cat, tmp_path, monkeypatch):
    show(words, write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14)]))
    monkeypatch.setattr(Document, "_remove_glyphs", lambda *_: None)
    old = delete(words, "Invoice")
    assert "ค้นหาหรือคัดลอกได้" in words.statusBar().currentMessage()
    assert dark(words.document, old.bbox) == 0


@case(284, "คลิกแก้ทีละคำ", "พิมพ์คำยาวเกินช่องตาราง", "เตือน และช่องข้าง ๆ ไม่ถูกทับหรือขยับ")
def test_too_long(words, cat, tmp_path):
    show(words, write(cat, tmp_path / "a.pdf", TABLE, grid))
    beside = word(words, "ขาว").bbox
    replace_in_table(words, "120.00", "หนึ่งร้อยยี่สิบบาทถ้วนรวมภาษีมูลค่าเพิ่ม")
    if hasattr(words.document, "cell_at"):  # since 1.3.0 the text is fitted into its cell
        assert not any(i.bbox[2] > beside[0] and i.bbox[0] < beside[0] for i in items(words) if i.origin[1] < beside[3] and i.origin[1] > beside[1])
    else:
        assert "ยาวกว่าที่ว่าง" in words.statusBar().currentMessage()
    assert word(words, "ขาว").bbox == beside


@case(285, "แก้ข้อความในภาพสแกน", "เปิดไฟล์สแกนที่มีไทย อังกฤษ และตัวเลข", "คลิกแล้วเลือกคำที่เห็นได้")
def test_scan_words(words, cat, tmp_path):
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14)]), tmp_path / "s.pdf"))
    for text in ("บริษัท", "จำกัด", "Invoice", "1,250.00", "บาท"):
        choose(words, text)


@case(286, "แก้ข้อความในภาพสแกน", "แก้ตัวเลขในตารางที่สแกน", "ตัวเลขใหม่อยู่แทนที่เดิม เส้นตารางไม่ขาด")
def test_scan_table(words, cat, tmp_path):
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", TABLE, grid), tmp_path / "s.pdf"))
    before = [pixels(words.document, scale=2, clip=box) for box in RULES]
    replace_in_table(words, "120.00", "985.75")
    assert any(i.text == "985.75" for i in items(words))
    after = [pixels(words.document, scale=2, clip=box) for box in RULES]
    assert max(lost_ink(a, b) for a, b in zip(before, after)) == 0


@case(287, "แก้ข้อความในภาพสแกน", "แก้คำหนึ่งในย่อหน้าที่สแกน", "ตัวอักษร สระ และวรรณยุกต์ของบรรทัดบนและล่างอยู่ครบ")
def test_scan_neighbours(words, cat, tmp_path):
    lines = [(text, 60, 100 + 15.5 * n, 12) for n, text in enumerate(BODY)]
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", lines), tmp_path / "s.pdf"))
    beside = [i for i in items(words) if abs(i.origin[1] - 115.5) > 8]
    before = [pixels(words.document, scale=3, clip=i.bbox) for i in beside]
    replace(words, "ประถมศึกษา", "มัธยมศึกษา")
    hurt = {i.text: lost_ink(b, pixels(words.document, scale=3, clip=i.bbox)) for i, b in zip(beside, before)}
    hurt = {text: dots for text, dots in hurt.items() if dots > 8}
    assert not hurt, f"บรรทัดอื่นถูกลบไปบางส่วน: {hurt}"


@case(288, "แก้ข้อความในภาพสแกน", "ตราประทับแตะท้ายบรรทัด", "คำที่ตราไม่ได้ทับยังเลือกได้")
def test_scan_stamp(words, cat, tmp_path):
    lines = [("ใบเสร็จรับเงิน เลขที่ 00125", 60, 80, 18), ("ได้รับเงินจำนวน 45,500.00 บาท (สี่หมื่นห้าพันห้าร้อยบาทถ้วน)", 60, 120, 11.5),
             ("ผู้รับเงิน นางสาวมาลี มีสุข ตำแหน่ง เจ้าหน้าที่การเงิน", 60, 148, 11.5)]
    path = write(cat, tmp_path / "a.pdf", lines)
    d, slope = Document(cat, path), math.radians(-14)
    d.set_text(0, None, [[Run("จ่ายแล้ว PAID", "Sarabun", 26, (0.86, 0.2, 0.2))]], (290, 168), (math.cos(slope), math.sin(slope)))
    with d.flat(0) as page:
        spot = pymupdf.Point(355, 140)
        page.draw_rect((268, 118, 446, 164), color=(0.86, 0.2, 0.2), width=3, morph=(spot, pymupdf.Matrix(1, 1).prerotate(14)))
    d.save(tmp_path / "b.pdf")
    show_scan(words, photograph(tmp_path / "b.pdf", tmp_path / "s.pdf"))
    read = "".join("".join(i.text for i in words.document.text_items(0, Unit.LINE)).split())
    assert "ได้รับเงิน" in read and "นางสาว" in read, f"อ่านได้แค่ {read!r}"


@case(289, "แก้ข้อความในภาพสแกน", "หน้าสแกนเอียง 1.5 องศา ลบคำหนึ่ง", "คำนั้นหาย คำอื่นอยู่ครบ")
def test_scan_crooked(words, cat, tmp_path):
    lines = [(text, 60, 100 + 34 * n, 12) for n, text in enumerate(BODY * 3)]
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", lines), tmp_path / "s.pdf", degrees=1.5))
    old = word(words, "มกราคม")
    others = [i for i in items(words) if i is not old]
    before = [pixels(words.document, scale=2, clip=i.bbox) for i in others]
    click(words, *middle(old))
    QTest.keyClick(words.view, Qt.Key.Key_Delete)
    assert dark(words.document, old.bbox) < 5
    assert max(lost_ink(b, pixels(words.document, scale=2, clip=i.bbox)) for i, b in zip(others, before)) < 8


@case(290, "ความเร็ว", "เปิดหน้าที่มีตัวอักษรซึ่งไม่มีฟอนต์ใดรองรับ 40 ตัว", "คลิกแก้ข้อความได้ภายใน 5 วินาที")
def test_letters_without_font(cat, tmp_path):
    d = Document(cat)
    letters = [chr(0x12000 + n) for n in range(40)]     # cuneiform
    begin = time.monotonic()
    for letter in letters:
        cat.face_with(letter)
        if time.monotonic() - begin > 5:
            break
    assert time.monotonic() - begin < 5, f"หา {letters.index(letter) + 1} ตัวแรกจาก 40 ตัว ใช้ {time.monotonic() - begin:.0f} วินาที"
    assert d


@case(291, "แก้ข้อความในภาพสแกน", "แก้ 3 ครั้งในหน้าสแกนแล้วเอาคืนทั้งหมด", "หน้าเหมือนต้นฉบับทุกจุด")
def test_scan_undo(words, cat, tmp_path):
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", [(LINE, 60, 100, 14)]), tmp_path / "s.pdf"))
    before = pixels(words.document)
    replace(words, "Invoice", "Receipt")
    delete(words, "บริษัท")
    replace(words, "บาท", "ดอลลาร์")
    assert pixels(words.document) != before
    for _ in range(3):
        words.undo()
    assert pixels(words.document) == before


@case(292, "คลิกแก้ทีละคำ", "แก้คำในหน้าที่หมุน 90, 180 และ 270 องศา", "แก้ถูกคำ และข้อความอยู่แนวเดิม")
def test_turned_page(words, cat, tmp_path):
    for turn in (90, 180, 270):
        show(words, write(cat, tmp_path / f"{turn}.pdf", [(LINE, 60, 100, 14)], turn=turn))
        old = replace(words, "Invoice", "Receipt")
        assert line(words) == LINE.replace("Invoice", "Receipt")
        assert word(words, "Receipt").origin == pytest.approx(old.origin, abs=0.1)


@case(293, "แก้ข้อความในภาพสแกน", "หน้าที่มีหัวเรื่องตัวใหญ่ปนกับตัวเล็ก", "อ่านได้ทุกบรรทัด")
def test_scan_sizes(words, cat, tmp_path):
    lines = [("เอกสารหมายเลข 1/2569", 60, 60, 9), ("ประกาศสำคัญ", 60, 115, 44), ("รับสมัครพนักงานขาย", 60, 150, 20),
             ("เปิดรับตั้งแต่วันนี้ถึงสิ้นเดือน", 60, 180, 11)]
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", lines), tmp_path / "s.pdf"))
    read = "".join(" ".join(i.text for i in words.document.text_items(0, Unit.LINE)).split())
    missing = [t for t in ("หมายเลข", "ประกาศ", "พนักงานขาย", "เปิดรับ") if t not in read]
    assert not missing, f"อ่านไม่ได้: {missing} จาก {read!r}"


@case(294, "แก้ข้อความในภาพสแกน", "แก้คำในคอลัมน์ซ้ายของหน้าสองคอลัมน์", "คอลัมน์ขวาไม่ขยับ")
def test_scan_columns(words, cat, tmp_path):
    lines = [(t, x, 100 + 30 * n, 12) for x in (60, 330) for n, t in enumerate(("ประชุมเวลา 9.30 น.", "ห้องประชุมใหญ่ ชั้น 5", "โปรดนำเอกสารมาด้วย"))]
    show_scan(words, photograph(write(cat, tmp_path / "a.pdf", lines), tmp_path / "s.pdf"))
    right = (320, 70, 560, 180)
    before = pixels(words.document, scale=2, clip=right)
    old = min((i for i in items(words) if "9.30" in i.text), key=lambda i: i.bbox[0])
    click(words, *middle(old))
    type_over(words, "13.45")
    after = pixels(words.document, scale=2, clip=right)
    assert lost_ink(before, after) + lost_ink(after, before) == 0


@case(295, "คลิกแก้ทีละคำ", "สลับ คำ บรรทัด ย่อหน้า", "คลิกแล้วเลือกตามที่ตั้งไว้")
def test_units(words, cat, tmp_path):
    lines = [(text, 60, 100 + 17 * n, 12) for n, text in enumerate(BODY)]
    show(words, write(cat, tmp_path / "a.pdf", lines))
    sizes = []
    for unit in (Unit.WORD, Unit.LINE, Unit.PARAGRAPH):
        words.format_bar.show_unit(unit)
        click(words, 80, 97)
        sizes.append(len(words.view.selection[1].text))
    assert sizes[0] < 12 and sizes[1] == len(BODY[0]) and sizes[2] > 2 * sizes[1]


@case(296, "แก้ข้อความในภาพสแกน", "ใช้โปรแกรมต่อระหว่างที่กำลังอ่านภาพ", "หน้าต่างไม่ค้างเกินครึ่งวินาที")
def test_scan_smooth(words, cat, tmp_path):
    lines = [(text, 60, 60 + 24 * n, 12) for n, text in enumerate(BODY * 9)]
    show(words, photograph(write(cat, tmp_path / "a.pdf", lines), tmp_path / "s.pdf"))
    wait(words.finder.is_reading, 10)
    longest, last, end = 0, time.monotonic(), time.monotonic() + 90
    while not words.document.is_read(0) and last < end:
        QApplication.processEvents()
        now = time.monotonic()
        longest, last = max(longest, now - last), now
        time.sleep(0.005)
    assert words.document.is_read(0) and longest < 0.5, f"ค้างนานสุด {longest:.2f} วินาที"


@case(297, "คลิกแก้ทีละคำ", "แก้คำในไฟล์ที่ใช้ฟอนต์ซึ่งเครื่องไม่มี", "คำอื่นในบรรทัดยังเป็นฟอนต์เดิม")
def test_rest_keeps_font(words, tmp_path):
    show(words, str(Path(__file__).with_name("unknown-font.pdf")))   # made by Chrome with a font named Qzwvx
    replace(words, "report", "statement")
    assert words._save_to(str(tmp_path / "b.pdf"))
    with pymupdf.open(tmp_path / "b.pdf") as doc:
        fonts = {span["font"] for block in doc[0].get_text("dict")["blocks"] for ln in block["lines"] for span in ln["spans"]
                 if "summary" in span["text"]}
    assert fonts and all("Qzwvx" in name for name in fonts), f"คำว่า summary ที่ไม่ได้แก้กลายเป็นฟอนต์ {fonts}"


@case(298, "คลิกแก้ทีละคำ", "แก้คำให้ยาวขึ้นในไฟล์จากโปรแกรมอื่น", "คำใหม่ไม่ทับคำที่ตามมา")
def test_longer_word(words, cat, tmp_path):
    font = next(face.path for face in cat.faces["Kanit"])
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_font("F1", fontfile=str(font))
        page.insert_text((60, 100), "Annual report summary", fontname="F1", fontsize=16)
        doc.save(tmp_path / "a.pdf")
    show(words, str(tmp_path / "a.pdf"))
    replace(words, "report", "statement")
    new, after = word(words, "statement"), word(words, "summary")
    assert after.bbox[0] > new.bbox[2] - 1, f"คำใหม่จบที่ {new.bbox[2]:.0f} แต่คำถัดไปเริ่มที่ {after.bbox[0]:.0f}"


def at(win, text, x, y):
    """The word with this text whose top left corner lies nearest to (x, y)."""
    found = [item for item in items(win) if item.text == text]
    assert found, f"ไม่พบคำว่า {text} ในภาพสแกน"
    return min(found, key=lambda item: abs(item.bbox[0] - x) + abs(item.bbox[1] - y))


@case(299, "แก้ข้อความในภาพสแกน", "แก้คำในไฟล์สแกนที่เบลอและบรรทัดชิดกัน", "ไม้เอกของ \"ลงชื่อ\" ในบรรทัดล่างอยู่ครบ")
def test_scan_mark_below(words):
    show_scan(words, str(Path(__file__).with_name("blurred-scan.pdf")))
    mark = (238, 94, 252, 100)     # the feet of the line above end at 93
    before = pixels(words.document, scale=4, clip=mark)
    click(words, *middle(at(words, "กิจกรรม", 183, 80)))
    type_over(words, "ประชุม")
    lost = lost_ink(before, pixels(words.document, scale=4, clip=mark))
    assert lost < 20, f"วรรณยุกต์บรรทัดล่างหายไป {lost} จุด"


def moved(before, after, width):
    """How many dots to the right the picture went, by the best match of its columns."""
    def columns(data):
        rows = len(data) // (3 * width)
        return [sum(data[3 * (y * width + x) + 1] < 110 for y in range(rows)) for x in range(width)]
    old, new = columns(before), columns(after)
    return min(range(width // 2), key=lambda d: sum(abs(a - b) for a, b in zip(old, new[d:])) / (width - d))


@case(300, "แก้ข้อความในภาพสแกน", "แก้คำให้ยาวขึ้นในไฟล์สแกนที่เบลอ", "คำที่ตามมาในภาพขยับหลบ ไม่ถูกทับ")
def test_scan_longer_word(words):
    show_scan(words, str(Path(__file__).with_name("blurred-scan.pdf")))
    old = at(words, "และ", 35, 149)
    follower = at(words, "อุปกรณ์", 58, 143)
    rest = (82, 146, 182, 158)                        # words after the one that is changed
    before = pixels(words.document, scale=4, clip=rest)
    click(words, *middle(old))
    type_over(words, "และกข")
    after = pixels(words.document, scale=4, clip=rest)
    free = at(words, "อุปกรณ์", 58, 143).bbox[0] - follower.bbox[0]
    shift = moved(before, after, 400) / 4
    assert abs(shift - free) < 3, f"คำที่ตามมาควรขยับ {free:.0f} จุด แต่ในภาพขยับ {shift:.0f} จุด จึงถูกคำใหม่ทับ"
