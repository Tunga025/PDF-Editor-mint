"""TC-352..366: the new window of 1.4.0: links, fields, shapes, notes, pages, signatures, text sizes and passwords."""
import random

import pymupdf
import pytest
from kit import case, click, drag, pump, spot, texts
from PIL import Image, ImageDraw
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QFontMetrics, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QLabel, QMenu, QPushButton, QToolButton

from pdfthai import home, savedsignatures, theme, worktabs
from pdfthai.document import Document, PasswordNeeded
from pdfthai.linkdialog import LinkDialog
from pdfthai.notedialog import NoteDialog
from pdfthai.protection import Protection, save_protected
from pdfthai.shapes import Kind, Shape
from pdfthai.signature import SignatureDialog

ADD, FILL, PAGES, SIGN, LOOK = "เพิ่มลงในหน้า", "กรอกแบบฟอร์ม", "หน้ารวมทุกหน้า", "ลายเซ็น", "หน้าตาใหม่"


@pytest.fixture(autouse=True)
def no_open_questions(monkeypatch):
    for kind in (NoteDialog, LinkDialog, SignatureDialog):
        monkeypatch.setattr(kind, "exec", lambda dialog: 0)
    monkeypatch.setattr(QMenu, "exec", lambda *_: None)


def pages(count, turned=0):
    def draw(number):
        def one(page):
            page.insert_text((60, 80), f"Page {number + 1}", fontsize=20)
            page.set_rotation(turned)
        return one
    return [draw(n) for n in range(count)]


def fields(turned=0):
    def draw(page):
        for number, name in enumerate(("name", "town", "day")):
            field = pymupdf.Widget()
            field.field_name, field.field_type = name, pymupdf.PDF_WIDGET_TYPE_TEXT
            field.rect = pymupdf.Rect(60, 100 + 40 * number, 300, 125 + 40 * number)
            page.add_widget(field)
        page.set_rotation(turned)
    return draw


def order(window):
    return [page.get_text().split()[-1] for page in window.document.doc]


def values(document):
    return {field.name: field.value for field in document.additions.fields(0)}


def shown_button(window, action):
    return next(b for b in window.title_row.findChildren(QToolButton) + window.title_row.findChildren(QPushButton)
                if b.isVisible() and b.text() == action.text())


@pytest.mark.parametrize("turned", (0, 90, 180, 270))
@case(352, ADD, "ลากกรอบลิงก์ในหน้าปกติและหน้าที่หมุน 90, 180, 270 องศา แล้วคลิกตรงกรอบนั้น", "ลิงก์อยู่ตรงที่ลาก และคลิกได้")
def test_link_on_turned_page(win, raw, turned):
    win.load(raw("a.pdf", *pages(1, turned)))
    win.a_link.trigger()
    win.view.tool._ask = lambda: "https://example.com/"
    drag(win, spot(win, 100, 300), spot(win, 240, 340))
    assert len(win.document.links(0)) == 1
    assert win.view.pages[0].link_at(QPointF(170, 320)), f"คลิกตรงกรอบแล้วไม่พบลิงก์ โปรแกรมเห็นลิงก์ที่ {win.document.links(0)[0][0]}"


@pytest.mark.parametrize("turned", (0, 90, 180, 270))
@pytest.mark.parametrize("kind", Kind)
@case(353, ADD, "วาดรูปทรงทั้ง 4 แบบในหน้าที่หมุน ย้าย 5 ครั้ง บันทึก แล้วเปิดใหม่", "รูปทรงอยู่ตรงที่วาง ขนาดและความหนาไม่เปลี่ยน")
def test_shapes_do_not_drift(cat, raw, tmp_path, kind, turned):
    document = Document(cat, raw("a.pdf", *pages(1, turned)))
    more = document.additions
    more.add_shape(0, Shape(kind, (100, 200), (200, 280), (1, 0, 0), 6))
    for _ in range(5):
        more.move_shape(0, more.shapes(0)[0], (10, 5))
    document.save(tmp_path / "b.pdf")
    [shape] = Document(cat, tmp_path / "b.pdf").additions.shapes(0)
    assert shape.box == pytest.approx((150, 225, 250, 305), abs=0.6) and shape.kind == kind and shape.width == pytest.approx(6, abs=0.1)


@case(354, ADD, "คลิกรูปทรง กดเลิกทำจนรูปทรงหายไป แล้วกด Delete", "ไม่มีอะไรเปลี่ยน และยังกดทำซ้ำเพื่อเอารูปทรงกลับมาได้")
def test_delete_after_undo(win, raw):
    win.load(raw("a.pdf", *pages(1)))
    win.a_shape.trigger()
    drag(win, spot(win, 100, 300), spot(win, 200, 400))
    click(win, 100, 350)
    win.undo()
    QTest.keyClick(win.view.viewport(), Qt.Key.Key_Delete)
    pump()
    assert not win.document.additions.shapes(0) and win.document.can_redo, "กดทำซ้ำไม่ได้แล้ว และโปรแกรมบอกว่า " + win.statusBar().currentMessage()


@pytest.mark.parametrize("turned", (0, 90, 180, 270))
@case(355, ADD, "แปะโน้ตภาษาไทยหลายบรรทัดพร้อมอีโมจิ และแปะที่มุมหน้า ในหน้าที่หมุน", "โน้ตไม่หลุดหน้า ข้อความครบ และกดเลิกทำได้")
def test_notes(cat, raw, tmp_path, turned):
    document = Document(cat, raw("a.pdf", *pages(1, turned)))
    words = "โน้ตน้ำผึ้ง 😀\nบรรทัดสอง"
    document.additions.add_remark(0, (300, 400), words)
    document.additions.add_remark(0, (594, 841), "มุม")
    document.save(tmp_path / "b.pdf")
    found = Document(cat, tmp_path / "b.pdf").additions.remarks(0)
    assert [note.text for note in found] == [words, "มุม"]
    assert all(0 <= x <= 595 and 0 <= y <= 842 for note in found for x, y in (note.box[:2], note.box[2:]))
    document.undo()
    document.undo()
    assert not document.additions.remarks(0)


@pytest.mark.parametrize("turned", (0, 90, 270))
@case(356, FILL, "กรอกช่องแรก กด Tab ไปทีละช่อง ในหน้าปกติและหน้าที่หมุน บันทึกแล้วเปิดใหม่", "ไปตามลำดับจากบนลงล่าง และข้อความไทยอยู่ครบ")
def test_fields_in_order(win, raw, cat, tmp_path, turned):
    win.load(raw("a.pdf", fields(turned)))
    win.open_tab(worktabs.FILL)
    pump()
    click(win, 100, 112)
    for words in ("นางสาวน้ำผึ้ง ปู่ย่า", "เชียงใหม่", "31 ธันวาคม"):
        win.view.field.insertPlainText(words)
        QTest.keyClick(win.view.field, Qt.Key.Key_Tab)
    win.document.save(tmp_path / "b.pdf")
    assert values(Document(cat, tmp_path / "b.pdf")) == {"name": "นางสาวน้ำผึ้ง ปู่ย่า", "town": "เชียงใหม่", "day": "31 ธันวาคม"}


@case(357, FILL, "กรอกช่องแรก กด Tab พิมพ์ช่องที่สองค้างไว้ แล้วกดปุ่มเลิกทำหนึ่งครั้ง", "ย้อนแค่ช่องที่กำลังพิมพ์ ช่องแรกยังอยู่")
def test_undo_button_while_filling(win, raw):
    win.load(raw("a.pdf", fields()))
    win.open_tab(worktabs.FILL)
    pump()
    click(win, 100, 112)
    win.view.field.insertPlainText("สมชาย")
    QTest.keyClick(win.view.field, Qt.Key.Key_Tab)
    win.view.field.insertPlainText("ภูเก็ต")
    QTest.mouseClick(shown_button(win, win.a_undo), Qt.MouseButton.LeftButton)
    pump()
    assert values(win.document)["name"] == "สมชาย", "ช่องแรกหายไปด้วย"


@case(358, PAGES, "เลือกหน้า 2 กับ 4 ลากไปไว้หน้าแรก แล้วกดเลิกทำ", "หน้าที่เลือกอยู่ยังเป็นหน้า 2 กับ 4 หรือไม่มีหน้าใดถูกเลือก")
def test_chosen_pages_after_undo(win, raw):
    win.load(raw("a.pdf", *pages(6)))
    win.open_tab(worktabs.PAGES)
    win.grid_page.grid.choose([1, 3])
    win.grid_page.grid.reordered.emit([1, 3, 0, 2, 4, 5], [0, 1])
    win.undo()
    chosen = [order(win)[n] for n in win.grid_page.grid.selected()]
    assert chosen in ([], ["2", "4"]), f"หน้าที่ถูกเลือกกลายเป็น {chosen} ถ้ากดลบจะลบผิดหน้า"


@case(359, PAGES, "สลับ 3 ไฟล์ 150 ครั้งแบบสุ่ม พร้อมเปลี่ยนแท็บและคลิก", "รายการหน้าตรงกับไฟล์เสมอ ไม่มีข้อผิดพลาด")
def test_quick_switching(win, raw):
    chance = random.Random(4)
    for count in (1, 5, 12):
        win.load(raw(f"{count}.pdf", *pages(count)))
    for _ in range(150):
        win.show_file(chance.choice(list(win.files)))
        win.open_tab(chance.choice(list(worktabs.TITLES)))
        if win.tab != worktabs.PAGES and chance.random() < 0.3:
            click(win, 100, 150)
        win.view.cancel()
        assert win.view.document is win.document and win.pages.count() == win.document.page_count


def photo(path, waves=11):
    picture = Image.new("RGB", (900, 400), (232, 230, 224))
    pen = ImageDraw.Draw(picture)
    pen.line([(120 + 60 * n, 120 + 150 * (n % 2)) for n in range(waves)], fill=(20, 30, 110), width=12)
    picture.save(path)
    return str(path)


def add_signature(win, monkeypatch, path, keep=True):
    def fill_in(dialog):
        dialog.current().load(path)
        dialog.remember.setChecked(keep)
        assert not dialog.problem()
        return dialog.DialogCode.Accepted
    monkeypatch.setattr(SignatureDialog, "exec", fill_in)
    win.a_signature_picture.trigger()
    pump()


@case(360, SIGN, "เพิ่มลายเซ็นจากรูปถ่าย คลิกวางทับข้อความ บันทึก แล้วเปิดใหม่", "เห็นลายเซ็น และข้อความข้างใต้ไม่ถูกพื้นขาวบัง")
def test_signature_over_text(win, make, monkeypatch, tmp_path):
    win.load(make("a.pdf", ["ข้อความ " * 9] * 14))
    add_signature(win, monkeypatch, photo(tmp_path / "a.png"))
    click(win, 300, 300)
    win.view.commit()
    win.document.save(tmp_path / "b.pdf")
    before, after = (pymupdf.open(tmp_path / name)[0].get_pixmap(dpi=100, colorspace="GRAY").samples for name in ("a.pdf", "b.pdf"))
    assert sum(b > 200 and a < 150 for b, a in zip(before, after)) > 100, "ไม่เห็นลายเซ็น"
    assert sum(b < 100 and a > 190 for b, a in zip(before, after)) == 0, "ข้อความถูกบัง"


@case(361, SIGN, "เพิ่มลายเซ็น 2 แบบ เลือกแบบแรกมาวาง ลบแบบที่สอง แล้วเพิ่มแบบไม่ให้จำ", "วางตรงกับที่เลือก ลบแล้วหายจากเครื่อง และแบบที่ไม่ให้จำไม่ถูกเก็บ")
def test_choose_and_forget_signatures(win, make, monkeypatch, tmp_path):
    win.load(make("a.pdf", ["x"]))
    for number in (0, 1):
        add_signature(win, monkeypatch, photo(tmp_path / f"{number}.png", 6 + 3 * number))
    panel = win.sign_panel
    assert len(panel.cards) == len(savedsignatures.every_one()) == 2
    for card in panel.cards:
        card.click()
        assert panel.picture().size() == card.image.size()
    card = panel.cards[0]
    monkeypatch.setattr("PySide6.QtWidgets.QMessageBox.question", lambda *a: __import__("PySide6.QtWidgets").QtWidgets.QMessageBox.StandardButton.Yes)
    card.removeWanted.emit()
    pump()
    assert len(savedsignatures.every_one()) == 1
    add_signature(win, monkeypatch, photo(tmp_path / "3.png"), keep=False)
    assert len(savedsignatures.every_one()) == 1 and panel.picture() is not None
    click(win, 300, 300)
    win.view.commit()
    assert len(win.document.signatures(0)) == 1


@case(362, SIGN, "มีไฟล์ลายเซ็นที่เสียอยู่ในเครื่อง แล้วเปิดแท็บเซ็นชื่อ", "ไม่มีข้อผิดพลาด และเพิ่มลายเซ็นใหม่ได้")
def test_damaged_signature(win, make, monkeypatch, tmp_path, no_signatures_yet):
    no_signatures_yet.mkdir(parents=True, exist_ok=True)
    (no_signatures_yet / "bad.png").write_bytes(b"nothing")
    win.load(make("a.pdf", ["x"]))
    win.open_tab(worktabs.SIGN)
    win.sign_panel.refresh()
    add_signature(win, monkeypatch, photo(tmp_path / "a.png"))
    assert win.sign_panel.picture() is not None


def too_narrow(window):
    """Buttons and labels whose words don't fit."""
    found = []
    for part in window.findChildren(QLabel) + window.findChildren(QPushButton):
        words = part.text().replace("&&", "&")
        shortened = type(part).__name__ == "ShortenedLabel" or isinstance(part, QLabel) and part.wordWrap() or "<" in words
        if part.isVisible() and words and not shortened:
            needed = max(QFontMetrics(part.font()).horizontalAdvance(line) for line in words.split("\n"))
            found += [words] if needed > part.width() + 1 else []
    return found


@pytest.mark.parametrize("language", ("th", "en"))
@pytest.mark.parametrize("size", (theme.NORMAL, theme.LARGE, theme.LARGEST))
@case(363, LOOK, "ตัวอักษรปกติ ใหญ่ ใหญ่มาก ทั้งไทยและอังกฤษ ในหน้าต่าง 680×440 ถึง 1366×720 ทุกแท็บและทุกหน้าแรก", "หน้าต่างไม่ใหญ่เกินที่ตั้ง คำบนปุ่มไม่ขาด")
def test_small_windows(win, raw, language, size):
    win.load(raw("a.pdf", *pages(6)))
    win.change_language(language)
    pump(40)
    win.change_text_size(size)
    pump(60)
    try:
        for wide, high in ((680, 440), (1024, 600), (1366, 720)):
            win.resize(wide, high)
            pump()
            assert (win.width(), win.height()) == (wide, high)
            for tab in worktabs.TITLES:
                win.open_tab(tab)
                pump(5)
                assert not too_narrow(win), (tab, wide, high)
            for place in (home.START, home.RECENT, home.TOOLS, home.FAVORITES, home.SETTINGS):
                win.show_home(place)
                pump(5)
                assert not too_narrow(win), (place, wide, high)
            win.show_work()
    finally:
        win.change_language("th")
        pump(40)
        win.change_text_size(theme.LARGE)
        pump(60)


@case(364, LOOK, "สลับภาษา 11 ครั้ง แล้วใช้ Ctrl+Z, Ctrl+R และ Ctrl+F", "ปุ่มลัดทำงานครั้งละหนึ่งอย่าง")
def test_keys_after_many_languages(win, raw):
    win.load(raw("a.pdf", *pages(3)))
    for number in range(12):
        win.change_language(("en", "th")[number % 2])
        pump(20)
    win.a_blank.trigger()
    win.a_blank.trigger()
    win.activateWindow()
    QTest.keyClick(win, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert win.document.page_count == 4
    here = win.view.current()
    QTest.keyClick(win, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert win.document.geometry(here)[2] == 90
    QTest.keyClick(win, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert win.find.isVisible()


@pytest.mark.parametrize("password", ("ก็ได้123", "a" * 40, " เว้นวรรค "))
@pytest.mark.parametrize("may_edit", (True, False))
@case(365, LOOK, "ตั้งรหัสผ่านภาษาไทย รหัสยาว 40 ตัว และรหัสที่มีช่องว่าง ทั้งแบบให้แก้และไม่ให้แก้", "ไม่มีรหัสเปิดไม่ได้ ใส่รหัสถูกเปิดได้ สิทธิ์ตรงกับที่ตั้ง")
def test_passwords(cat, raw, tmp_path, password, may_edit):
    save_protected(Document(cat, raw("a.pdf", *pages(1))), Protection(password, may_edit=may_edit), tmp_path / "b.pdf")
    with pytest.raises(PasswordNeeded):
        Document(cat, tmp_path / "b.pdf")
    assert Document(cat, tmp_path / "b.pdf", password).can_edit is may_edit


@case(366, ADD, "เพิ่มรูป เครื่องหมายถูก และวันที่ ในหน้าที่หมุน แล้วเลิกทำและทำซ้ำทั้งหมด", "ทุกอย่างหายครบแล้วกลับมาครบ")
def test_undo_everything(win, raw, monkeypatch, tmp_path):
    win.load(raw("a.pdf", *pages(1, 90)))
    picture = QImage(200, 100, QImage.Format.Format_RGB32)
    picture.fill(0xFF2060C0)
    picture.save(str(tmp_path / "logo.png"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(tmp_path / "logo.png"), ""))
    win.a_image.trigger()
    win.view.commit()
    win.a_check.trigger()
    click(win, 300, 600)
    win.a_date.trigger()
    click(win, 100, 600)
    win.view.commit()

    def state():
        return len(win.document.signatures(0)), len(texts(win.document))
    assert state() == (2, 2)
    steps = 0
    while win.document.can_undo:
        win.undo()
        steps += 1
    assert steps == 3 and state() == (0, 1) and not win.document.dirty
    for _ in range(steps):
        win.redo()
    assert state() == (2, 2)
