import shutil

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog

from kit import *
from pdfthai import app as ui
from pdfthai.document import Document
from pdfthai.writer import Run

G = "เปิดไฟล์"


@case(1, G, "เปิดไฟล์ PDF ภาษาไทยที่สร้างจาก Chrome", "อ่านข้อความไทยได้ถูกต้องทุกตัว")
def test_001(win):
    win.load(str(DATA / "chrome.pdf"))
    assert "บันทึกข้อความ น้ำใจผู้ใหญ่" in texts(win.document)


@case(2, G, "เปิดไฟล์ที่ชื่อเป็นไทย มีเว้นวรรค และมีอักขระพิเศษ # % &", "เปิดได้และชื่อขึ้นบนหน้าต่าง")
def test_002(win, tmp_path):
    p = tmp_path / "ใบเสนอราคา #1 (100%) & สำเนา.pdf"
    shutil.copy(DATA / "chrome.pdf", p)
    win.load(str(p))
    assert win.document and p.name in win.windowTitle()


@case(3, G, "เปิดรูป PNG และ JPG", "แปลงเป็นหน้า PDF 1 หน้าและแสดงภาพ")
def test_003(win, tmp_path):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 300, 200))
    pix.set_rect(pix.irect, (200, 30, 30))
    for name in ("a.png", "b.jpg"):
        pix.save(tmp_path / name)
        win.load(str(tmp_path / name))
        assert win.document.page_count == 1
        assert pixels(win.document)[0] > 180 and pixels(win.document)[1] < 60, f"{name} ภาพไม่ถูกต้อง"
        assert win.document.path is None, "การบันทึกอาจเขียนทับไฟล์รูป"


@case(4, G, "เปิดไฟล์ TIFF ที่มีหลายหน้า (ไฟล์จากเครื่องแฟกซ์/สแกน)", "ได้ครบทุกหน้า")
def test_004(cat, tmp_path):
    Image = pytest.importorskip("PIL.Image")
    frames = [Image.new("RGB", (200, 280), c) for c in ("red", "green", "blue")]
    frames[0].save(tmp_path / "s.tiff", save_all=True, append_images=frames[1:])
    n = Document(cat, tmp_path / "s.tiff").page_count
    assert n == 3, f"ได้ {n} หน้า จาก 3 หน้า"


@case(5, G, "เปิดไฟล์เสียหาย ขณะเปิดเอกสารอื่นอยู่", "แจ้งเตือน และเอกสารเดิมยังอยู่")
def test_005(win, said, tmp_path):
    win.load(str(DATA / "chrome.pdf"))
    (tmp_path / "bad.pdf").write_bytes(b"%PDF-1.7\n" + b"\x00garbage" * 300)
    win.load(str(tmp_path / "bad.pdf"))
    assert said and "เปิดไฟล์นี้ไม่ได้" in said[0], f"ไม่มีข้อความแจ้งเตือน (เปิดเป็นเอกสาร {win.document.page_count} หน้า)"
    assert win.document.path.name == "chrome.pdf"


@case(6, G, "เปิดไฟล์ขนาด 0 ไบต์", "แจ้งเตือน ไม่ค้างหรือปิดตัว")
def test_006(win, said, tmp_path):
    (tmp_path / "empty.pdf").write_bytes(b"")
    win.load(str(tmp_path / "empty.pdf"))
    assert said and "เปิดไฟล์นี้ไม่ได้" in said[0] and win.document is None


@case(7, G, "เปิดไฟล์ Word ที่เปลี่ยนนามสกุลเป็น .pdf", "แจ้งเตือนว่าเปิดไม่ได้")
def test_007(win, said, tmp_path):
    import zipfile
    with zipfile.ZipFile(tmp_path / "w.pdf", "w") as z:
        z.writestr("word/document.xml", "<w:document/>")
        z.writestr("[Content_Types].xml", "<Types/>")
    win.load(str(tmp_path / "w.pdf"))
    assert said and win.document is None


def lock(tmp_path, user="รหัส123", **kw):
    src = pymupdf.open(DATA / "chrome.pdf")
    src.save(tmp_path / "lock.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner", user_pw=user, **kw)
    return str(tmp_path / "lock.pdf")


@case(8, G, "เปิดไฟล์ที่มีรหัสผ่าน โดยใส่ผิด 1 ครั้งแล้วใส่ถูก", "ถามใหม่เมื่อผิด และเปิดได้เมื่อถูก พร้อมเตือนเรื่องรหัส")
def test_008(win, said, tmp_path, monkeypatch):
    prompts, answers = [], iter([("ผิด", True), ("secret", True)])
    monkeypatch.setattr(QInputDialog, "getText", lambda *a: (prompts.append(a[2]), next(answers))[1])
    win.load(lock(tmp_path, "secret"))
    assert len(prompts) == 2 and "ไม่ถูกต้อง" in prompts[1]
    assert win.document.page_count == 1 and any("จะไม่มีรหัสผ่าน" in s for s in said)


@case(9, G, "กดยกเลิกตอนถามรหัสผ่าน", "กลับหน้าเดิม ไม่มีข้อผิดพลาด")
def test_009(win, said, tmp_path):
    win.load(lock(tmp_path, "secret"))
    assert win.document is None and not said


@case(10, G, "เปิดไฟล์ที่เจ้าของห้ามแก้ไข", "อ่านได้อย่างเดียว ปุ่มแก้ไขและบันทึกกดไม่ได้")
def test_010(win, tmp_path):
    win.load(lock(tmp_path, "", permissions=int(pymupdf.PDF_PERM_PRINT)))
    assert win.document.page_count == 1
    on = [a.text() for a in win.edit_actions if a.isEnabled()]
    assert not on, f"ปุ่มที่ยังกดได้: {on}"
    assert win.a_print.isEnabled()


@case(11, G, "เปิดไฟล์เดิมอีกครั้งหลังอ่านค้างไว้ที่หน้า 4", "กลับมาที่หน้า 4 และอยู่บนสุดของไฟล์ล่าสุด")
def test_011(win, make):
    p = make("ยาว.pdf", *[[f"หน้า {i}"] for i in range(6)])
    win.load(p)
    win.page_box.setValue(4)
    win.load(str(DATA / "chrome.pdf"))
    win.load(p)
    assert win.view.current() == 3, f"เปิดมาที่หน้า {win.view.current() + 1}"
    assert ui.recent_files()[0][0].endswith("ยาว.pdf")


@case(12, G, "ลากไฟล์ที่ไม่รองรับ (.docx) มาวาง", "มีข้อความบอกว่าไม่รองรับ")
def test_012(win, said, tmp_path):
    (tmp_path / "a.docx").write_bytes(b"x")
    win._dropped([str(tmp_path / "a.docx")])
    assert said or win.statusBar().currentMessage(), "ไม่มีข้อความใด ๆ ขึ้น ผู้ใช้ไม่รู้ว่าทำไมไฟล์ไม่เปิด"


G = "อ่านเอกสาร"


@pytest.fixture
def long(win, make):
    win.load(make("long.pdf", *[[f"หน้าที่ {i + 1} น้ำใจ", "บรรทัดสอง"] for i in range(8)]))
    return win


@case(13, G, "ไปหน้าที่ต้องการด้วยช่องเลขหน้า", "เลื่อนไปหน้านั้นและตัวเลขตรงกัน")
def test_013(long):
    long.page_box.setValue(6)
    assert long.view.current() == 5 and long.page_label.text() == "/ 8"


@case(14, G, "พิมพ์เลขหน้าเกินจำนวน เช่น 99", "ไม่ออกนอกช่วง ไม่มีข้อผิดพลาด")
def test_014(long):
    long.page_box.setFocus()
    long.page_box.selectAll()
    QTest.keyClicks(long.page_box, "99")
    QTest.keyClick(long.page_box, Qt.Key.Key_Return)
    assert 0 <= long.view.current() <= 7 and long.page_box.value() <= 8


@case(15, G, "ซูมเข้าและออกต่อเนื่อง 40 ครั้ง", "หยุดที่ 600% และ 10%")
def test_015(long):
    for _ in range(40):
        long.a_in.trigger()
    assert long.zoom_label.text() == "600%"
    for _ in range(60):
        long.a_out.trigger()
    assert long.zoom_label.text() == "10%"


@case(16, G, "กดพอดีความกว้าง และพอดีหน้า", "ทั้งหน้าอยู่ในกรอบพอดี ไม่ถูกตัด")
def test_016(long):
    port = long.view.viewport()
    long.a_fit.trigger()
    pump()
    a, b = spot(long, 0, 0), spot(long, 595, 0)
    assert a.x() >= 0 and b.x() <= port.width() and b.x() - a.x() > port.width() * 0.85
    long.a_fit_page.trigger()
    pump()
    a, b = spot(long, 0, 0, long.view.current()), spot(long, 595, 842, long.view.current())
    assert a.y() >= 0 and b.y() <= port.height(), "หน้าล้นกรอบด้านบนหรือล่าง"


@case(17, G, "เข้าเต็มจอขณะอยู่หน้า 5 แล้วกด Esc", "อยู่หน้าเดิม และเครื่องมือกลับมาครบ")
def test_017(long):
    long.page_box.setValue(5)
    long.a_full.trigger()
    pump(80)
    inside = long.view.current()
    assert long.isFullScreen() and not long.tool_bar.isVisible()
    QTest.keyClick(long.view, Qt.Key.Key_Escape)
    pump(80)
    assert not long.isFullScreen() and long.tool_bar.isVisible() and long.side.isVisible()
    assert (inside, long.view.current()) == (4, 4), f"ตอนเต็มจออยู่หน้า {inside + 1} ออกแล้วอยู่หน้า {long.view.current() + 1}"


@case(18, G, "ลากเลือกข้อความไทย 2 บรรทัดแล้ว Ctrl+C", "คลิปบอร์ดได้ข้อความตรงทุกตัว")
def test_018(long):
    drag(long, spot(long, 56, 95), spot(long, 320, 135))
    QTest.keyClick(long.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == "หน้าที่ 1 น้ำใจ\nบรรทัดสอง"


@case(19, G, "คัดลอกตาราง", "คั่นช่องด้วยแท็บ วางใน Excel ได้")
def test_019(win):
    win.load(str(DATA / "libreoffice.pdf"))
    win.view.choose_all()
    assert "กล้องถ่ายรูป\t2\t15,000.00" in win.view.chosen_text()


@case(20, G, "ดับเบิลคลิกที่คำไทยในโหมดอ่าน", "เลือกทั้งคำ ไม่ตัดกลางคำ")
def test_020(win, make):
    win.load(make("w.pdf", ["โรงเรียนประกาศผลสอบ"]))
    b = item(win.document, "โรงเรียน").bbox
    click(win, b[0] + 12, (b[1] + b[3]) / 2, twice=True)
    assert win.view.chosen_text() == "โรงเรียน", f"เลือกได้ {win.view.chosen_text()!r}"


@case(21, G, "เลือกทั้งหมด (Ctrl+A) ในเอกสาร 8 หน้า", "ได้ข้อความครบทุกหน้าตามลำดับ")
def test_021(long):
    QTest.keyClick(long.view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    got = [t for t in long.view.chosen_text().split("\n") if t.startswith("หน้าที่")]
    assert got == [f"หน้าที่ {i + 1} น้ำใจ" for i in range(8)]


@case(22, G, "คลิกหัวข้อในสารบัญ", "ไปหน้าที่หัวข้อนั้นชี้")
def test_022(win, make):
    p = make("t.pdf", *[[f"บท {i}"] for i in range(5)])
    d = pymupdf.open(p)
    d.set_toc([[1, "บทนำ", 1], [2, "ที่มา", 2], [1, "สรุป", 5]])
    d.save(p.replace("t.pdf", "toc.pdf"))
    win.load(p.replace("t.pdf", "toc.pdf"))
    assert win.side.isTabVisible(1) and win.contents.topLevelItemCount() == 2
    win.contents.itemClicked.emit(win.contents.topLevelItem(1), 0)
    assert win.view.current() == 4


@case(23, G, "คลิกลิงก์ภายในเอกสาร และลิงก์เว็บ", "ลิงก์ภายในไปหน้าที่ชี้ ลิงก์เว็บเปิดที่อยู่ถูกต้อง")
def test_023(win, make, monkeypatch):
    p = make("k.pdf", ["ไปหน้า 3", "เว็บ"], ["2"], ["3"])
    d = pymupdf.open(p)
    d[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(55, 80, 200, 108), "page": 2})
    d[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(55, 120, 200, 148), "uri": "https://example.com/ก"})
    d.save(p + "2.pdf")
    opened = []
    monkeypatch.setattr(ui.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    win.load(p + "2.pdf")
    click(win, 80, 135)
    assert len(opened) == 1 and opened[0].startswith("https://example.com/")
    click(win, 80, 95)
    assert win.view.current() == 2


@case(24, G, "คลิกลิงก์ที่สั่งเปิดไฟล์ .exe ในเครื่อง (file:///)", "ไม่เปิดอะไร")
def test_024(win, make, monkeypatch):
    p = make("e.pdf", ["อันตราย"])
    d = pymupdf.open(p)
    for i, u in enumerate(("file:///C:/Windows/System32/calc.exe", "javascript:alert(1)")):
        d[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(55, 80 + 40 * i, 200, 108 + 40 * i), "uri": u})
    d[0].insert_link({"kind": pymupdf.LINK_LAUNCH, "from": pymupdf.Rect(55, 160, 200, 188), "file": "calc.exe"})
    d.save(p + "2.pdf")
    opened = []
    monkeypatch.setattr(ui.QDesktopServices, "openUrl", lambda u: opened.append(u.toString()))
    win.load(p + "2.pdf")
    for y in (95, 135, 175):
        click(win, 80, y)
    assert not opened


@case(25, G, "อ่านและคัดลอกจากหน้าที่หมุน 90 องศา", "แสดงแนวตั้งถูก และเลือกข้อความได้ถูก")
def test_025(win, make):
    p = make("r.pdf", ["ข้อความในหน้าหมุน"])
    d = pymupdf.open(p)
    d[0].set_rotation(90)
    d.save(p + "2.pdf")
    win.load(p + "2.pdf")
    assert win.view.pages[0].shown_size()[0] > win.view.pages[0].shown_size()[1]
    b = item(win.document, "ข้อความ").bbox
    win.view.go_to(0)
    drag(win, spot(win, b[0] - 2, (b[1] + b[3]) / 2), spot(win, b[2] + 4, (b[1] + b[3]) / 2))
    assert win.view.chosen_text() == "ข้อความในหน้าหมุน"


G = "ค้นหา"


def seek(w, q):
    w.a_find.trigger()
    w.find.box.setText(q)
    w.find._start()
    wait(lambda: not w.view._todo)
    pump()
    return w.find.count.text()


@case(26, G, "ค้นหาคำไทยที่มี 8 แห่ง", "นับได้ 8 และไฮไลต์แห่งแรก")
def test_026(long):
    assert seek(long, "น้ำใจ") == "1 / 8"


@case(27, G, "ค้นหาคำที่พิมพ์สระอำแยกเป็น 2 ตัว (จากบางแป้นพิมพ์/การคัดลอก)", "พบเหมือนคำปกติ")
def test_027(long):
    assert seek(long, "น\u0e49\u0e4d\u0e32ใจ") == "1 / 8"


@case(28, G, "ค้นหาภาษาอังกฤษไม่สนตัวเล็กใหญ่ และเลขอารบิกเจอเลขไทย", "พบทั้งสองแบบ")
def test_028(win):
    win.load(str(DATA / "libreoffice.pdf"))
    assert seek(win, "eNGLISH mixed") == "1 / 1"
    assert seek(win, "25 ธันวาคม") == "1 / 1"


@case(29, G, "กดถัดไปเมื่ออยู่ผลสุดท้าย และก่อนหน้าเมื่ออยู่ผลแรก", "วนกลับไปต้นและท้าย")
def test_029(long):
    seek(long, "น้ำใจ")
    long.a_prev.trigger()
    assert long.find.count.text() == "8 / 8" and long.view.current() == 7
    long.a_next.trigger()
    assert long.find.count.text() == "1 / 8" and long.view.current() == 0


@case(30, G, "ค้นหาอักขระพิเศษ ( . * [ และคำที่ไม่มี", "ค้นตามตัวอักษรจริง ไม่ค้าง แสดง ไม่พบ")
def test_030(win, make):
    win.load(make("s.pdf", ["ราคา (รวม) 1.50*2 [ก]", "1x50"]))
    for q in ("(รวม)", "1.50*2", "[ก]"):
        assert seek(win, q) == "1 / 1", q
    assert seek(win, "xyz(") == "ไม่พบ"


@case(31, G, "ค้นหาคำที่ถูกแก้ไขไปแล้ว ขณะช่องค้นหาเปิดอยู่", "ผลอัปเดตตามข้อความใหม่")
def test_031(long):
    seek(long, "บรรทัดสอง")
    assert long.find.count.text().endswith("/ 8")
    edit(long, "บรรทัดสอง", "เปลี่ยนแล้ว")
    wait(lambda: not long.view._todo)
    assert len(long.view.hits) == 7
    long.a_next.trigger()
    assert long.find.count.text() == "1 / 7"


@case(32, G, "ค้นหาวลีอังกฤษ 'in form' ในไฟล์ที่มีคำว่า inform", "พบเฉพาะที่เว้นวรรคจริง 1 แห่ง")
def test_032(win, make):
    win.load(make("i.pdf", ["please inform us", "fill in form A"]))
    got = seek(win, "in form")
    assert got == "1 / 1", f"โปรแกรมแสดง {got} เพราะนับคำว่า inform ด้วย"
