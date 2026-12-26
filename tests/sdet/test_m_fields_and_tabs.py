"""TC-257..275: text in fields and notes after it has been changed, text among table lines, and several open files."""
import subprocess
from pathlib import Path

import pymupdf
import pytest
from kit import case, click, item, pump
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from test_f_tools import differing, seen, words
from test_l_every_letter import SARABUN, SPOT, change, thai_form, thai_look

from pdfthai import app as ui

FIELD, TABLE, TABS = "ข้อความในฟอร์มและกล่องข้อความ", "ข้อความในตาราง", "เปิดหลายไฟล์"


def middle(w, text):
    box = item(w.document, text).bbox
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def saved(w, tmp_path, name="new.pdf"):
    w.document.save(tmp_path / name)
    return tmp_path / name


def dots(path, clip):
    """Dark dots in a part of the page as it is shown, drawn by MuPDF."""
    with pymupdf.open(path) as d:
        shot = d[0].get_pixmap(clip=pymupdf.Rect(clip), colorspace=pymupdf.csGRAY)
    return sum(v < 128 for v in shot.samples)


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
@case(257, FIELD, "แก้ข้อความไทยในช่องฟอร์มและกล่องข้อความ ในหน้าที่หมุน 0, 90, 180 และ 270 องศา", "ข้อความใหม่อยู่ที่เดิม ทิศเดิม และส่วนอื่นไม่เปลี่ยน")
def test_turned(win, raw, tmp_path, angle):
    def draw(page):
        d = page.parent
        thai_form(page)
        d[0].set_rotation(angle)
    path = raw("t.pdf", draw)
    win.load(path)
    for old in ("น้ำทิพย์", "ได้รับเงิน"):
        before = item(win.document, old)
        x, y = middle(win, old)
        change(win, x, y, "ผู้ป่วยใหม่")
        after = [i for i in win.document.text_items(0) if i.text == "ผู้ป่วยใหม่" and abs(i.origin[1] - before.origin[1]) < 1]
        assert len(after) == 1 and abs(after[0].origin[0] - before.origin[0]) < 1 and after[0].direction == before.direction
        assert not [i for i in win.document.text_items(0) if old in i.text], f"ข้อความเดิม {old} ยังอยู่"
    assert item(win.document, "ชื่อผู้ป่วย")
    assert win.document.geometry(0)[2] == angle
    found = words(saved(win, tmp_path), 0)
    assert str(found).count("ผู้ป่วยใหม่") == 2, found


def patched(page, below="WRONGPRICE"):
    """Old text hidden under a white box, with new text typed over it: the usual way to correct a PDF in other programs."""
    page.insert_text((105, 114), below, fontsize=16)
    box = page.add_rect_annot(pymupdf.Rect(98, 98, 345, 132))
    box.set_colors(stroke=(1, 1, 1), fill=(1, 1, 1))
    box.update()
    page.add_freetext_annot(pymupdf.Rect(SPOT), "OLDTEXT", fontsize=16)


@case(258, FIELD, "แก้ข้อความที่โปรแกรมอื่นพิมพ์ทับไว้บนกล่องสีขาว", "เห็นข้อความใหม่บนหน้า ไม่หายไปใต้กล่องสีขาว")
def test_on_white_box(win, raw, tmp_path):
    path = raw("p.pdf", lambda page: patched(page, " "))
    assert dots(path, SPOT) > 100
    win.load(path)
    change(win, 125, 112, "NEWTEXT")
    left = dots(saved(win, tmp_path), (98, 98, 345, 132))
    assert left > 100, f"ข้อความใหม่มองไม่เห็น เหลือจุดสีเข้ม {left} จุด (โปรแกรมบอกว่า: {win.statusBar().currentMessage()})"


@case(275, FIELD, "คลิกข้อความที่มองเห็น ซึ่งพิมพ์ทับบนกล่องสีขาวที่ปิดข้อความเก่าไว้", "เลือกข้อความที่มองเห็น ไม่ใช่ข้อความเก่าที่ถูกปิด")
def test_seen_first(win, raw):
    win.load(raw("p.pdf", patched))
    win.a_select.trigger()
    chosen = []
    for y in range(103, 118, 2):
        win.view.select(None)
        click(win, 125, y)
        pump()
        chosen.append(win.view.selection and win.view.selection[1].text)
    assert set(chosen) == {"OLDTEXT"}, f"คลิกที่ OLDTEXT แต่ได้ {chosen}"


@case(259, FIELD, "แก้ข้อความในช่องฟอร์มที่อยู่ใต้ไฮไลต์", "ข้อความใหม่มองเห็น และไฮไลต์ยังอยู่")
def test_under_highlight(win, raw, tmp_path):
    def draw(page):
        d = page.parent
        thai_form(page)
        d[0].add_highlight_annot(pymupdf.Rect(SPOT))
    win.load(raw("h.pdf", draw))
    change(win, *middle(win, "น้ำทิพย์"), "ผู้ป่วยใหม่")
    path = saved(win, tmp_path)
    assert dots(path, SPOT) > 50
    with pymupdf.open(path) as d:
        assert [a.type[1] for a in d[0].annots()].count("Highlight") == 1


def two_same(page):
    for top in (100, 200):
        box = pymupdf.Widget()
        box.field_type, box.field_name = pymupdf.PDF_WIDGET_TYPE_TEXT, f"name{top}"
        box.rect, box.field_value, box.text_fontsize = pymupdf.Rect(100, top, 340, top + 30), f"FIELD{top}", 16
        page.add_widget(box)


@case(260, FIELD, "แก้ช่องหนึ่งของแบบฟอร์มที่มีหลายช่อง แล้วเอาคืนและทำซ้ำ", "ช่องอื่นยังกรอกได้ เอาคืนแล้วช่องที่แก้กลับมากรอกได้")
def test_other_fields(win, raw, tmp_path):
    win.load(raw("f.pdf", two_same))
    change(win, *middle(win, "FIELD100"), "NEWTEXT")

    def fields(name):
        with pymupdf.open(saved(win, tmp_path, name)) as d:
            return sorted(str(f.field_value) for f in d[0].widgets())
    assert "FIELD200" in fields("a.pdf")
    win.undo()
    assert fields("b.pdf") == ["FIELD100", "FIELD200"]
    win.redo()
    assert "FIELD200" in fields("c.pdf") and "FIELD100" not in fields("c.pdf")
    check = subprocess.run(["qpdf", "--check", tmp_path / "c.pdf"], capture_output=True, text=True, check=False)
    assert check.returncode == 0, check.stdout + check.stderr


def lined(page):
    """A table with thin lines that touch the vowels above and below the letters."""
    page.insert_font(fontname="F0", fontfile=SARABUN)
    for n, text in enumerate(("ผู้ซื้อ ปู่ฎีกา", "น้ำทิพย์ ที่นี่", "กู้ยืมปั๊มน้ำ")):
        page.insert_text((104, 116 + 15 * n), text, fontname="F0", fontsize=14)
    for n in range(4):
        page.draw_line((100, 103 + 15 * n), (300, 103 + 15 * n), width=0.4)
    for x in (100, 200, 300):
        page.draw_line((x, 103), (x, 148), width=0.4)


def only_lines(page):
    for n in range(4):
        page.draw_line((100, 103 + 15 * n), (300, 103 + 15 * n), width=0.4)
    for x in (100, 200, 300):
        page.draw_line((x, 103), (x, 148), width=0.4)


@case(261, TABLE, "ลบข้อความไทยทุกบรรทัดในตารางที่เส้นชิดสระบนและสระล่าง", "เส้นตารางเหมือนเดิมทุกเส้น ไม่มีเศษตัวอักษรเหลือ")
def test_table_lines(win, raw, tmp_path):
    win.load(raw("l.pdf", lined))
    win.a_select.trigger()
    for text in ("ปู่ฎีกา", "น้ำทิพย์", "กู้ยืม"):
        click(win, *middle(win, text))
        pump()
        if win.view.editor:  # since 1.3.0 a click in a table opens the cell
            QTest.keyClick(win.focusWidget(), Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
            QTest.keyClick(win.focusWidget(), Qt.Key.Key_Delete)
            QTest.keyClick(win.focusWidget(), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
        else:
            QTest.keyClick(win.view, Qt.Key.Key_Delete)
        pump()
    assert not win.document.text_items(0)
    assert differing(seen(saved(win, tmp_path), 0), seen(raw("only.pdf", only_lines), 0)) == 0


@case(262, FIELD, "คลิกช่องลายเซ็นดิจิทัล", "บอกว่าเป็นลายเซ็นดิจิทัลจึงแก้ไม่ได้ และช่องยังอยู่")
def test_digital_signature(win, raw):
    def draw(page):
        d = page.parent
        thai_form(page)
        page = d[0]
        box = pymupdf.Widget()
        box.field_type, box.field_name, box.rect = pymupdf.PDF_WIDGET_TYPE_SIGNATURE, "sign", pymupdf.Rect(100, 300, 340, 330)
        page.add_widget(box)
        thai_look(d, next(f.xref for f in page.widgets() if f.field_name == "sign"), "ลงนามโดย ผู้อำนวยการ")
    win.load(raw("s.pdf", draw))
    win.a_select.trigger()
    click(win, 140, 316)
    pump()
    assert not win.view.selection and "ลายเซ็นดิจิทัล" in win.statusBar().currentMessage(), win.statusBar().currentMessage()


# -- several open files ------------------------------------------------------


@pytest.fixture
def pair(win, make, tmp_path):
    """Two files with the same name from two folders, and a third one."""
    paths = []
    for n, name in enumerate(("same.pdf", "same.pdf", "third.pdf")):
        folder = tmp_path / str(n)
        folder.mkdir()
        paths.append(str(Path(make(name, [f"ไฟล์ที่ {n + 1} น้ำผู้ป่วย", "บรรทัดสอง"])).rename(folder / name)))
    win.open_files(paths)
    pump()
    assert len(win.files) == 3 and win.tabs.count() == 3
    return paths


def go(w, n):
    w.show_file(w.files[n])
    pump()


@case(263, TABS, "เปิดสองไฟล์ที่ชื่อเหมือนกันจากคนละโฟลเดอร์ แก้ทั้งสองแล้วบันทึก", "เป็นคนละแท็บ และบันทึกลงไฟล์ของตัวเอง")
def test_same_name(win, pair):
    for n in (0, 1):
        go(win, n)
        change(win, *middle(win, "บรรทัดสอง"), f"แก้ไฟล์ {n + 1}")
        win.a_save.trigger()
    for n in (0, 1):
        assert f"แก้ไฟล์ {n + 1}" in str(words(pair[n], 0)) and f"แก้ไฟล์ {2 - n}" not in str(words(pair[n], 0))
    assert "บรรทัดสอง" in str(words(pair[2], 0))
    assert str(Path(pair[0]).parent) in win.tabs.tabToolTip(0) and str(Path(pair[1]).parent) in win.tabs.tabToolTip(1)


@case(264, TABS, "กำลังพิมพ์แก้ข้อความอยู่ แล้วคลิกแท็บอื่นด้วยเมาส์", "สิ่งที่พิมพ์เก็บไว้ในไฟล์เดิม ไม่ข้ามไปไฟล์อื่น")
def test_typing_then_tab(win, pair):
    go(win, 0)
    win.a_select.trigger()
    x, y = middle(win, "บรรทัดสอง")
    click(win, x, y)
    click(win, x, y, twice=True)
    win.view.editor.insert_plain("พิมพ์ค้าง")
    QTest.mouseClick(win.tabs, Qt.MouseButton.LeftButton, pos=win.tabs.tabRect(1).center() - QPoint(15, 0))
    pump()
    assert win.files.front is win.files[1] and not win.view.editor
    assert "พิมพ์ค้าง" not in str([i.text for i in win.document.text_items(0)]) and not win.document.dirty
    assert "พิมพ์ค้าง" in str([i.text for i in win.files[0].document.text_items(0)]) and win.files[0].document.dirty


@case(265, TABS, "เอาคืน (Ctrl+Z) หลังแก้หลายไฟล์สลับกัน", "เอาคืนเฉพาะไฟล์ที่อยู่ด้านหน้า")
def test_undo_each(win, pair):
    for n in (0, 1):
        go(win, n)
        change(win, *middle(win, "บรรทัดสอง"), f"แก้ {n + 1}")
    go(win, 0)
    win.a_undo.trigger()
    pump()
    assert "บรรทัดสอง" in str([i.text for i in win.files[0].document.text_items(0)])
    assert "แก้ 2" in str([i.text for i in win.files[1].document.text_items(0)])


@case(266, TABS, "วางลายเซ็นค้างไว้ยังไม่กดเสร็จ แล้วเปลี่ยนแท็บ", "ลายเซ็นไม่ไปโผล่ในไฟล์อื่น และไม่มีข้อผิดพลาด")
def test_signature_then_tab(win, pair):
    from PySide6.QtGui import QImage
    go(win, 0)
    picture = QImage(200, 80, QImage.Format.Format_ARGB32)
    picture.fill(Qt.GlobalColor.blue)
    win.view.start_placing(picture, "วางแล้ว")
    pump()
    go(win, 1)
    assert not win.view.placement
    assert not win.files[1].document.signatures(0) and not win.document.dirty


@case(267, TABS, "เปิดไฟล์ที่ห้ามแก้ไขเป็นแท็บ แล้วสลับไปมากับไฟล์ปกติ", "ปุ่มแก้ไขเป็นสีเทาเฉพาะไฟล์ที่ห้าม และกลับมาใช้ได้")
def test_locked_tab(win, pair, raw):
    win.load(raw("k.pdf", thai_form, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="",
                 permissions=int(pymupdf.PDF_PERM_PRINT)))
    for n, allowed in ((3, False), (0, True), (3, False), (2, True)):
        go(win, n)
        assert win.a_select.isEnabled() == allowed and ("ไม่อนุญาต" in win.a_select.toolTip()) != allowed


@case(268, TABS, "ค้นหาคำในไฟล์หนึ่ง แล้วสลับไปอีกไฟล์และกดหาถัดไป", "ผลค้นหาเป็นของไฟล์ที่อยู่ด้านหน้า ไม่มีข้อผิดพลาด")
def test_find_each(win, pair):
    go(win, 0)
    win.a_find.trigger()
    win.view.search("ไฟล์ที่ 1")
    pump(200)
    assert win.view.hits
    go(win, 1)
    pump(200)
    win.a_next.trigger()
    pump()
    assert not win.view.hits, "ยังแสดงผลค้นหาของไฟล์ก่อนหน้า"


@case(269, TABS, "ลบไฟล์ออกจากเครื่องขณะเปิดอยู่ แล้วสลับแท็บและบันทึก", "ไม่มีข้อผิดพลาด และไม่เสียงานที่แก้")
def test_file_gone(win, pair):
    go(win, 0)
    change(win, *middle(win, "บรรทัดสอง"), "แก้แล้ว")
    Path(pair[0]).unlink()
    go(win, 1)
    go(win, 0)
    win.a_save.trigger()
    pump()
    assert "แก้แล้ว" in str(words(pair[0], 0))


@case(270, TABS, "ปิดโปรแกรมตอนมีสองไฟล์ที่ยังไม่บันทึก แล้วเลือกยกเลิกที่ไฟล์ที่สอง", "โปรแกรมไม่ปิด และทั้งสองไฟล์ยังเปิดอยู่")
def test_leave_and_stay(win, pair, said, monkeypatch):
    for n in (0, 1):
        go(win, n)
        change(win, *middle(win, "บรรทัดสอง"), f"แก้ {n + 1}")
    answers = iter(["ไม่บันทึก", "ยกเลิก"])

    def answer(box):
        said.answer = next(answers)
        return said(box)
    monkeypatch.setattr(ui.QMessageBox if hasattr(ui, "QMessageBox") else __import__("PySide6.QtWidgets", fromlist=["x"]).QMessageBox,
                        "exec", answer)
    win.close()
    pump()
    assert win.isVisible() and len(win.files) == 3
    assert all(win.files[n].document.dirty for n in (0, 1)), "งานที่ยังไม่บันทึกหายไป"


@case(271, TABS, "เปิด 25 ไฟล์พร้อมกัน แล้วไล่สลับทุกแท็บด้วย Ctrl+Tab", "ทุกไฟล์แสดงถูกต้อง และแท็บที่เลือกมองเห็นเสมอ")
def test_many(win, make, tmp_path):
    paths = [make(f"m{n}.pdf", [f"เอกสารเลขที่ {n}"]) for n in range(25)]
    win.open_files(paths)
    pump()
    win.activateWindow()
    for _ in range(25):
        win.a_next_file.trigger()
        pump(1)
        n = list(win.files).index(win.files.front)
        assert f"เลขที่ {n}" in win.document.text_items(0)[0].text
        box = win.tabs.tabRect(win.tabs.currentIndex())
        assert box.right() > 0 and box.left() < win.tabs.width(), "แท็บที่เลือกอยู่นอกจอ"


@case(272, TABS, "ปิดไฟล์จนหมด แล้วเปิดไฟล์ใหม่อีกครั้ง", "กลับหน้าแรก แล้วเปิดและแก้ไขได้ตามปกติ")
def test_close_all_and_open(win, pair):
    while len(win.files):
        win.a_close.trigger()
        pump()
    assert win.stack.currentIndex() == 0 and not win.a_select.isEnabled()
    win.load(pair[0])
    pump()
    change(win, *middle(win, "บรรทัดสอง"), "แก้หลังเปิดใหม่")
    assert win.document.dirty


@case(273, FIELD, "คลิกข้อความที่เลือกไว้แล้วซ้ำอีกครั้ง และลากข้อความนั้น", "คลิกซ้ำเปิดกล่องแก้ไข ส่วนการลากย้ายข้อความโดยไม่เปิดกล่อง")
def test_second_click(win, pair):
    from kit import drag, spot
    go(win, 0)
    win.a_select.trigger()
    x, y = middle(win, "บรรทัดสอง")
    click(win, x, y)
    pump(500)
    assert win.view.selection and not win.view.editor
    drag(win, spot(win, x, y), spot(win, x + 40, y + 60))
    pump()
    assert not win.view.editor
    moved = middle(win, "บรรทัดสอง")
    assert abs(moved[0] - x - 40) < 2 and abs(moved[1] - y - 60) < 2
    click(win, *moved)
    pump(500)
    if not win.view.editor:
        click(win, *moved)
        pump()
    assert win.view.editor


@case(274, FIELD, "ย้ายข้อความจากช่องฟอร์มไปอีกตำแหน่งในหน้าเดียวกัน", "ข้อความอยู่ที่ใหม่ที่เดียว ที่เดิมว่าง")
def test_move_field(win, raw, tmp_path):
    from kit import drag, spot
    win.load(raw("f.pdf", thai_form))
    win.a_select.trigger()
    x, y = middle(win, "น้ำทิพย์")
    click(win, x, y)
    pump(500)
    drag(win, spot(win, x, y), spot(win, x + 50, y + 200))
    pump()
    path = saved(win, tmp_path)
    assert str(words(path, 0)).count("น้ำทิพย์") == 1 and dots(path, SPOT) == 0
