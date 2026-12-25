"""TC-195..214 (198 and 204 went with the erase tool, 203 with the compress tool): highlights, signatures that stay movable, and updates from inside the program, in 1.2.5."""
import hashlib
import http.server
import json
import threading
import time

import pymupdf
import pytest
from PIL import ImageChops
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog

from kit import case, click, item, pump, spot, texts
from pdfthai import splitting, tools, updates, watermark
from pdfthai import document as pdf
from pdfthai.document import Document
from pdfthai.system import SYSTEM
from pdfthai.writer import Run
from test_f_tools import differing, fill, save_to, seen, sound, ten, words  # noqa: F401

MARK, SIGN, UPDATE = "ไฮไลต์", "ลายเซ็นที่ย้ายได้", "อัปเดตในโปรแกรม"
YELLOW, BOX = (1, 0.9, 0.3), (100, 300, 220, 360)


def drag(w, start, end, page=0, end_page=None):
    port, left = w.view.viewport(), Qt.MouseButton.LeftButton
    a, b = spot(w, *start, page), spot(w, *end, page if end_page is None else end_page)
    QTest.mousePress(port, left, pos=a)
    QTest.mouseMove(port, (a + b) / 2)
    QTest.mouseMove(port, b)
    QTest.mouseRelease(port, left, pos=b)
    pump()


def ink():
    """A blue signature with a see-through background."""
    from PySide6.QtCore import QBuffer
    from PySide6.QtGui import QImage, QPainter
    image = QImage(240, 120, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.fillRect(10, 10, 60, 100, QColor("#1020d0"))
    painter.end()
    out = QBuffer()
    out.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


def tinted(picture, color="yellow"):
    """How many dots of a picture are clearly yellow, or blue ink."""
    r, g, b = picture.split()
    if color == "yellow":
        mask = ImageChops.multiply(r.point(lambda v: 255 * (v > 200)), b.point(lambda v: 255 * (v < 150)))
    else:
        mask = ImageChops.multiply(b.point(lambda v: 255 * (v > 150)), r.point(lambda v: 255 * (v < 90)))
    return mask.histogram()[255]


@pytest.fixture
def pair(cat, make):
    """A document of 3 pages with a highlight and a signature on the first."""
    d = Document(cat, make("a.pdf", ["หน้าหนึ่ง hello"], ["หน้าสอง"], ["หน้าสาม"]))
    box = item(d, "หน้าหนึ่ง").bbox
    d.add_highlight({0: [tuple(box)]}, YELLOW)
    d.add_signature(0, BOX, ink())
    return d


# -- highlights ---------------------------------------------------------------

@case(195, MARK, "ลากไฮไลต์ข้อความต่อเนื่องจากหน้า 1 ไปหน้า 2 แล้วบันทึก", "ทั้งสองหน้ามีไฮไลต์ เห็นใน Chrome และเอาคืนได้ในครั้งเดียว")
def test_across_pages(ten, tmp_path):  # noqa: F811
    ten.view.set_zoom(0.45)
    pump()
    ten.a_highlight.trigger()
    pump()
    drag(ten, (65, 95), (200, 140), 0, 1)
    assert [len(ten.document.highlights(n)) for n in range(3)] == [1, 1, 0]
    ten.document.save(tmp_path / "o.pdf")
    sound(tmp_path / "o.pdf")
    assert tinted(seen(tmp_path / "o.pdf", 0)) > 200 and tinted(seen(tmp_path / "o.pdf", 1)) > 200
    assert "หน้าที่ 1" in words(tmp_path / "o.pdf", 0)
    ten.undo()
    assert not ten.document.highlights(0) and not ten.document.highlights(1)


@pytest.mark.parametrize("turn", (0, 90, 180, 270))
@case(196, MARK, "ลากไฮไลต์บนหน้าที่หมุน 0, 90, 180, 270 องศา", "สีทับข้อความพอดี และหมุนไปพร้อมหน้า")
def test_rotated(win, make, tmp_path, turn):
    win.load(make("a.pdf", ["ข้อความยาวสำหรับไฮไลต์"]))
    if turn:
        win.document.rotate_pages([0], turn)
        win.view.show_document(win.document)
    win.a_highlight.trigger()
    pump()
    x0, y0, x1, y1 = item(win.document, "ข้อความ").bbox
    drag(win, (x0 + 1, (y0 + y1) / 2), (x1 - 1, (y0 + y1) / 2))
    [mark] = win.document.highlights(0)
    left, right = min(b[0] for b in mark.boxes), max(b[2] for b in mark.boxes)
    assert left == pytest.approx(x0, abs=6) and right == pytest.approx(x1, abs=6)
    win.document.save(tmp_path / "o.pdf")
    assert tinted(seen(tmp_path / "o.pdf")) > 400


@case(197, MARK, "แก้ข้อความ ย้าย และลบบรรทัดอื่น หลังไฮไลต์แล้ว", "ไฮไลต์ของบรรทัดเดิมไม่หายและไม่เลื่อน")
def test_other_line_edited(cat, make):
    d = Document(cat, make("a.pdf", ["บรรทัดหนึ่ง", "บรรทัดสอง", "บรรทัดสาม"]))
    box = tuple(item(d, "บรรทัดสอง").bbox)
    d.add_highlight({0: [box]}, YELLOW)
    before = d.highlights(0)[0].boxes
    one = item(d, "บรรทัดหนึ่ง")
    d.set_text(0, one, [[Run("แก้แล้ว", size=16)]], one.origin)
    three = item(d, "บรรทัดสาม")
    d.set_text(0, three, [[Run("")]], three.origin)
    after = d.highlights(0)[0].boxes
    assert all(a == pytest.approx(b, abs=0.1) for a, b in zip(before, after))


@case(199, MARK, "ไฮไลต์ 200 หน้าในครั้งเดียวด้วยเลือกทั้งหมด แล้วเอาคืน", "เสร็จใน 10 วินาที เอาคืนครั้งเดียวหมด")
def test_highlight_all(win, make):
    win.load(make("a.pdf", *[[f"หน้า {n}", "ข้อความ"] for n in range(200)]))
    pump()
    win.view.choose_all()
    start = time.time()
    win.view.highlight_chosen(win.highlight_bar.color)
    assert time.time() - start < 10, f"{time.time() - start:.0f} วินาที"
    assert len(win.document.highlights(199)) == 1
    win.undo()
    assert not win.document.highlights(0) and not win.document.highlights(199)


@case(200, MARK, "เปิดไฟล์ห้ามแก้ไข แล้วลองไฮไลต์", "ปุ่มกดไม่ได้ และเมนูคลิกขวาไม่มีคำสั่งไฮไลต์")
def test_highlight_read_only(win, raw):
    win.load(raw("a.pdf", lambda p: p.insert_text((72, 100), "locked"), encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 owner_pw="o", user_pw="", permissions=int(pymupdf.PDF_PERM_PRINT)))
    pump()
    assert not win.a_highlight.isEnabled()
    QTest.keyClick(win, Qt.Key.Key_F9)
    pump()
    assert win.view.mode == "read"


# -- signatures ---------------------------------------------------------------

@case(201, SIGN, "ลงลายเซ็นแล้วหมุนหน้า บันทึก และเปิดด้วย Chrome", "ลายเซ็นหมุนไปพร้อมเนื้อหา และยังย้ายได้")
def test_turned_after_signing(cat, pair, tmp_path):
    pair.save(tmp_path / "a.pdf")
    straight = seen(tmp_path / "a.pdf")
    for turn in (90, 180, 270):
        d = Document(cat, tmp_path / "a.pdf")
        d.rotate_pages([0], turn)
        d.save(tmp_path / f"{turn}.pdf")
        turned = seen(tmp_path / f"{turn}.pdf").rotate(turn, expand=True)
        assert differing(straight, turned) < 400, f"หมุน {turn} แล้วภาพไม่ตรง"
        assert tinted(turned, "blue") > 500
        again = Document(cat, tmp_path / f"{turn}.pdf")
        again.move_signature(0, again.signatures(0)[0], (300, 500, 420, 560))
        assert again.signatures(0)[0].box == pytest.approx((300, 500, 420, 560), abs=0.2)


@case(202, SIGN, "รวม แยก และแยกหน้าของไฟล์ที่มีลายเซ็นและไฮไลต์", "ลายเซ็นและไฮไลต์ยังเห็น และลายเซ็นยังย้ายได้")
def test_files_with_signature(cat, pair, make, tmp_path):
    pair.save(tmp_path / "s.pdf")
    before = seen(tmp_path / "s.pdf")
    made = {}
    pair.extract_pages([2, 0], tmp_path / "extract.pdf")
    made["แยกหน้า"] = (tmp_path / "extract.pdf", 1)
    out = tmp_path / "split"
    out.mkdir()
    made["แยกไฟล์"] = (splitting.split(pair, splitting.EveryFewPages(1), out, "p")[0], 0)
    d = Document(cat, make("b.pdf", ["อื่น"]))
    d.insert_file(str(tmp_path / "s.pdf"), 1)
    d.save(tmp_path / "merged.pdf")
    made["แทรกไฟล์"] = (tmp_path / "merged.pdf", 1)
    for name, (path, page) in made.items():
        sound(path)
        assert differing(before, seen(path, page)) == 0, name
        again = Document(cat, path)
        assert len(again.signatures(page)) == 1 and len(again.highlights(page)) == 1, name
        again.signature_picture(again.signatures(page)[0])


@case(205, SIGN, "ค้นหาลายน้ำในเอกสารที่ลงลายเซ็นและไฮไลต์ไว้ทุกหน้า", "ไม่ติ๊กลายเซ็นหรือไฮไลต์ให้ลบ")
def test_not_a_watermark(cat, pair):
    for n in (1, 2):
        pair.add_signature(n, BOX, ink())
        pair.add_highlight({n: [tuple(item(pair, "หน้า", n).bbox)]}, YELLOW)
    found = [m for m in watermark.find(pair) if m.sure]
    assert not found, f"ติ๊กไว้ {len(found)} รายการ"


@case(206, SIGN, "ลากลายเซ็นจากหน้า 1 ไปหน้า 2 แล้วเลิกทำหนึ่งครั้ง", "ลายเซ็นกลับไปหน้า 1 ที่เดิม")
def test_moved_to_other_page(win, pair, tmp_path):
    pair.save(tmp_path / "s.pdf")
    win.load(str(tmp_path / "s.pdf"))
    win.view.set_zoom(0.45)
    pump()
    click(win, 120, 330)
    assert win.view.lifted
    click(win, 300, 400, page=1)
    pump()
    win.placement_bar.place.click()
    pump()
    assert [len(win.document.signatures(n)) for n in range(3)] == [0, 1, 0]
    win.undo()
    assert [len(win.document.signatures(n)) for n in range(3)] == [1, 0, 0]
    assert win.document.signatures(0)[0].box == pytest.approx(BOX, abs=0.2)


@case(207, SIGN, "ยกลายเซ็นค้างไว้ แล้วบันทึก ปิดไฟล์ เปลี่ยนโหมด หรือพิมพ์เลขหน้า", "ลายเซ็นไม่หาย ไม่ซ้ำ")
def test_lifted_then_other_work(win, pair, tmp_path):
    pair.save(tmp_path / "s.pdf")
    for act in ("a_save", "a_highlight", "a_text", "a_rotate", "a_undo", "a_blank", "a_find", "a_full"):
        win.load(str(tmp_path / "s.pdf"))
        win.a_read.trigger()
        pump()
        click(win, 120, 330)
        assert win.view.lifted, act
        getattr(win, act).trigger()
        pump(60)
        win.view.commit()
        assert sum(len(win.document.signatures(n)) for n in range(win.document.page_count)) == 1, act
        _, _, stride, data = win.document.render(0, 1.0)
        assert data != b"" and win.document.signatures(0), act
        win.document._saved = win.document._stamp
        if win.isFullScreen():
            win.a_full.trigger()


@case(208, SIGN, "พิมพ์เอกสารที่มีลายเซ็นและไฮไลต์ลงไฟล์", "ออกมาครบทั้งลายเซ็นและไฮไลต์")
def test_printed(pair, tmp_path):
    from PySide6.QtPrintSupport import QPrinter
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "p.pdf"))
    from pdfthai.printing import PrintJob
    from pdfthai.printing.device import Device
    from pdfthai.printing.layout import OnePage
    from pdfthai.printing.pictures import PagePictures
    from pdfthai.printing.plan import Plan
    pictures = PagePictures(pair)
    PrintJob(printer, pictures, Plan(OnePage(Device.paper_in(printer)), [0], pictures.sizes)).run()
    assert tinted(seen(tmp_path / "p.pdf"), "blue") > 500 and tinted(seen(tmp_path / "p.pdf")) > 200


# -- updates, from a real web server on this computer ------------------------------

FILE = b"new program" * 200_000


class Page(http.server.BaseHTTPRequestHandler):
    manner = "good"

    def do_GET(self):
        body = Page.manifest if self.path.endswith("latest.json") else FILE
        if self.path.endswith("latest.json") and Page.manner == "html":
            body = b"<html>please log in to this wifi</html>"
        self.send_response(404 if Page.manner == "missing" else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if body is not FILE:
            self.wfile.write(body)
            return
        try:
            if Page.manner == "cut":
                self.wfile.write(body[:len(body) // 2])
            elif Page.manner == "slow":
                for n in range(0, len(body), 20_000):
                    self.wfile.write(body[n:n + 20_000])
                    time.sleep(0.05)
            else:
                self.wfile.write(body)
        except OSError:
            pass

    def log_message(self, *_):
        pass


@pytest.fixture
def server(monkeypatch, tmp_path):
    import tempfile
    page = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=page.serve_forever, daemon=True).start()
    home = f"http://127.0.0.1:{page.server_port}"
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    monkeypatch.setattr(type(SYSTEM), "update_home", home)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    Page.manner = "good"
    Page.manifest = json.dumps({"version": "9.0.0", "url": home + "/raw/download/new.exe", "size": len(FILE),
                                "sha256": hashlib.sha256(FILE).hexdigest()}).encode()
    yield Page
    page.shutdown()


@pytest.fixture
def installed(monkeypatch):
    done = []
    monkeypatch.setattr(type(SYSTEM), "update_obstacle", lambda self: None)
    monkeypatch.setattr(type(SYSTEM), "install_update", lambda self, path: done.append(path.read_bytes() == FILE) or True)
    return done


def offered(win):
    from kit import wait
    win.updater.look()
    wait(lambda: win.updater._bar.isVisible())


@case(209, UPDATE, "กดอัปเดตขณะเอกสารมีการแก้ที่ยังไม่บันทึก แล้วเลือก บันทึก", "บันทึกไฟล์ก่อน แล้วจึงติดตั้ง")
def test_update_saves_first(ten, server, installed, said, cat):  # noqa: F811
    offered(ten)
    path = ten.document.path
    it = item(ten.document, "หน้าที่ 1")
    ten.document.set_text(0, it, [[Run("แก้ก่อนอัปเดต", size=16)]], it.origin)
    from PySide6.QtWidgets import QMessageBox
    box_of = {}
    old = QMessageBox.exec

    def answer(box):
        next(b for b in box.buttons() if b.text() == "บันทึก").click()
        box_of["asked"] = box.text()
        return 0
    QMessageBox.exec, keep = answer, old
    QMessageBox.clickedButton, keep2 = (lambda box: next(b for b in box.buttons() if b.text() == "บันทึก")), QMessageBox.clickedButton
    try:
        ten.updater._bar.update_button.click()
    finally:
        QMessageBox.exec, QMessageBox.clickedButton = keep, keep2
    assert installed == [True] and box_of
    assert "แก้ก่อนอัปเดต" in texts(Document(cat, path))


@pytest.mark.parametrize("manner", ("cut", "missing", "html"))
@case(210, UPDATE, "เน็ตหลุดกลางทาง ไฟล์ไม่มีบนเซิร์ฟเวอร์ และ wifi ที่ต้องล็อกอิน", "ไม่ติดตั้ง โปรแกรมเดิมใช้ต่อได้ และมีคำอธิบาย")
def test_bad_network(win, server, installed, said, manner):
    from kit import wait
    if manner == "cut":
        offered(win)
        server.manner = manner
        win.updater._bar.update_button.click()
    else:
        server.manner = manner
        win.updater.look_now()
        wait(lambda: said)
    assert not installed and win.isVisible() and said
    server.manner = "good"
    offered(win)


@case(211, UPDATE, "เน็ตช้า กดยกเลิกระหว่างดาวน์โหลด แล้วกดอัปเดตอีกครั้งทันที", "ยกเลิกได้ทันที และครั้งที่สองติดตั้งสำเร็จ")
def test_cancel_then_again(win, server, installed, said):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QProgressDialog
    offered(win)
    server.manner = "slow"

    def stop():
        next(d for d in win.findChildren(QProgressDialog) if d.isVisible()).cancel()
    QTimer.singleShot(500, stop)
    start = time.time()
    win.updater._bar.update_button.click()
    assert time.time() - start < 2 and not installed and win.isVisible()
    server.manner = "good"
    win.updater._bar.update_button.click()
    assert installed == [True], f"ครั้งที่สองไม่สำเร็จ: {said}"


@case(212, UPDATE, "เปิดโปรแกรมตอนไม่มีเน็ต และตอนเซิร์ฟเวอร์ไม่ตอบ", "เปิดได้ปกติ ไม่มีหน้าต่างเตือน")
def test_no_network(win, server, said):
    server.manner = "missing"
    win.updater.look()
    pump(500)
    assert not said and not win.updater._bar.isVisible()


@case(213, UPDATE, "ประกาศเวอร์ชันชี้ไปที่อื่น หรือไฟล์ถูกเปลี่ยนเนื้อหา", "ไม่ดาวน์โหลดและไม่ติดตั้ง")
def test_wrong_file(win, server, installed, said):
    from kit import wait
    good = json.loads(server.manifest)
    for change in ({"url": "https://example.com/x.exe"}, {"version": "1.0"}):
        server.manifest = json.dumps({**good, **change}).encode()
        said.clear()
        win.updater.look_now()
        wait(lambda: said)
        assert not win.updater._bar.isVisible()
    server.manifest = json.dumps({**good, "sha256": "0" * 64}).encode()
    offered(win)
    win.updater._bar.update_button.click()
    assert not installed and win.isVisible()


@case(214, UPDATE, "เทียบที่อยู่อัปเดตกับหน้าดาวน์โหลดของโปรเจกต์", "ใช้ https ไปที่ GitHub ของโปรเจกต์เท่านั้น")
def test_address():
    assert SYSTEM.update_manifest == "https://github.com/Tunga025/PDF-Editor-mint/raw/download/latest.json"
