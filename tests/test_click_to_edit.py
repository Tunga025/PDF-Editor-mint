"""Choosing a word with one click, typing over it, and reading letters from pictures."""
import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest

from pdfthai import mainwindow as ui
from pdfthai import readinglanguages as languages
from pdfthai import inkparts, language, letters, thai
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.languagesdialog import LanguagesDialog
from pdfthai.system import SYSTEM
from pdfthai.textitem import Unit
from pdfthai.writer import Run
from test_ui import close_unasked, qt  # noqa: F401

LINE = "บริษัท ตัวอย่างการค้า จำกัด Invoice 1,250.00"
PATIENCE = 60   # seconds


@pytest.fixture(autouse=True)
def usual_languages(monkeypatch):
    monkeypatch.setattr(languages, "reading_languages", lambda usual: list(usual))


@pytest.fixture
def win(qt):  # noqa: F811
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    window.show()
    yield window
    window.view.cancel()
    window.finder.stop()
    close_unasked(window)


@pytest.fixture
def paper(win, tmp_path):
    """A window with one line of text in the mode for editing."""
    d = Document(win.cat)
    d.set_text(0, None, [[Run(LINE, "Sarabun", 14, (0.8, 0, 0))]], (60, 100))
    d.save(tmp_path / "a.pdf")
    win.load(str(tmp_path / "a.pdf"))
    win.a_select.trigger()
    return win


def scanned(cat, path, rule=False):
    """A page that is nothing but a picture of Thai and English text, with a table line below and beside it."""
    d = Document(cat)
    d.set_text(0, None, [[Run(LINE, "Sarabun", 14)]], (60, 100))
    d.set_text(0, None, [[Run("ผู้จัดการฝ่ายจัดซื้อ Total amount", "Sarabun", 14)]], (60, 130))
    if rule:
        with d.flat(0) as page:
            page.draw_line((50, 107), (500, 107), width=0.7)
            page.draw_line((50, 80), (50, 107), width=0.7)
    picture = d.doc[0].get_pixmap(dpi=200)
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=picture)
        out.save(path)
    return path


def click(window, item_or_point, page=0):
    view = window.view
    x, y = item_or_point if isinstance(item_or_point, tuple) else middle(item_or_point)
    place = view.mapFromScene(view.pages[page].mapToScene(QPointF(x, y)))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, place)


def middle(item):
    x0, y0, x1, y1 = item.bbox
    return (x0 + x1) / 2, (y0 + y1) / 2


def word(window, text):
    return next(item for item in window.document.text_items(0, Unit.WORD) if item.text == text)


def type_letters(window, text, modifiers=Qt.KeyboardModifier.NoModifier):
    for letter in text:
        target = window.view
        if window.view.editor:
            window.view.editor.insert_plain(letter)
        else:
            window.app_send(target, QKeyEvent(QEvent.Type.KeyPress, 0, modifiers, letter))


@pytest.fixture(autouse=True)
def sending(qt, monkeypatch):  # noqa: F811
    monkeypatch.setattr(ui.MainWindow, "app_send", staticmethod(qt.sendEvent), raising=False)


def text_of(window):
    return " ".join(window.document.page_text(0).text(0, len(window.document.page_text(0))).split())


def wait_for(qt, condition):  # noqa: F811
    end = time.monotonic() + PATIENCE
    while not condition() and time.monotonic() < end:
        qt.processEvents()
        time.sleep(0.01)
    assert condition()


# -- words --------------------------------------------------------------------------

def test_a_click_chooses_one_word(paper):
    for text in ("บริษัท", "การค้า", "จำกัด", "Invoice", "1,250.00"):
        click(paper, word(paper, text))
        assert paper.view.selection[1].text == text


def test_typing_replaces_the_word_where_it_was(paper):
    old = word(paper, "Invoice")
    behind = word(paper, "1,250.00")
    click(paper, old)
    type_letters(paper, "ใบกำกับภาษี")
    paper.view.commit()
    assert "จำกัด ใบกำกับภาษี 1,250.00" in text_of(paper)
    new = next(item for item in paper.document.text_items(0, Unit.WORD) if abs(item.origin[0] - old.origin[0]) < 0.1)
    run = new.lines[0][0]
    assert (run.family, run.size) == ("Sarabun", 14) and run.color[0] == pytest.approx(0.8, abs=0.01)
    assert new.origin[1] == pytest.approx(old.origin[1], abs=0.05)
    assert word(paper, "1,250.00").origin[0] > behind.origin[0] + 5  # it gave way


def test_delete_removes_only_the_word(paper):
    click(paper, word(paper, "Invoice"))
    QTest.keyClick(paper.view, Qt.Key.Key_Delete)
    assert "Invoice" not in text_of(paper)
    assert "จำกัด" in text_of(paper) and "1,250.00" in text_of(paper)


def test_undo_and_redo(paper):
    before = text_of(paper)
    click(paper, word(paper, "การค้า"))
    type_letters(paper, "ค้าขาย")
    paper.view.commit()
    after = text_of(paper)
    click(paper, word(paper, "Invoice"))
    QTest.keyClick(paper.view, Qt.Key.Key_Delete)
    paper.undo()
    assert text_of(paper) == after
    paper.undo()
    assert text_of(paper) == before
    paper.redo()
    assert text_of(paper) == after


def test_escape_keeps_the_old_word(paper):
    before = text_of(paper)
    click(paper, word(paper, "Invoice"))
    type_letters(paper, "xyz")
    paper.view.cancel()
    assert text_of(paper) == before and not paper.document.dirty


def test_keys_of_commands_do_not_type(paper):
    click(paper, word(paper, "Invoice"))
    type_letters(paper, "x", Qt.KeyboardModifier.ControlModifier)
    assert not paper.view.editor
    type_letters(paper, "x", Qt.KeyboardModifier.AltModifier)
    assert not paper.view.editor
    type_letters(paper, "@", Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier)  # AltGr
    assert paper.view.editor


def test_pasting_replaces_the_word(paper, qt):  # noqa: F811
    qt.clipboard().setText("Receipt")
    click(paper, word(paper, "Invoice"))
    QTest.keyClick(paper.view, Qt.Key.Key_V, Qt.KeyboardModifier.ControlModifier)
    paper.view.commit()
    assert "Receipt" in text_of(paper) and "Invoice" not in text_of(paper)


def test_a_second_click_opens_the_word(paper):
    click(paper, word(paper, "Invoice"))
    QTest.qWait(500)  # not a double click
    click(paper, word(paper, "Invoice"))
    assert paper.view.editor and paper.view.editor.toPlainText() == "Invoice"


def test_a_new_file_leaves_the_old_one_alone(paper, tmp_path, monkeypatch):
    old = (tmp_path / "a.pdf").read_bytes()
    offered = []

    def ask(_parent, _title, start, _filter):
        offered.append(start)
        return str(tmp_path / "b.pdf"), ""
    monkeypatch.setattr(ui.QFileDialog, "getSaveFileName", ask)
    click(paper, word(paper, "Invoice"))
    QTest.keyClick(paper.view, Qt.Key.Key_Delete)
    assert paper.save_as()
    assert (tmp_path / "a.pdf").read_bytes() == old
    assert not offered[0].endswith("a.pdf")
    with pymupdf.open(tmp_path / "b.pdf") as saved:
        assert "Invoice" not in saved[0].get_text()


def test_text_that_can_not_be_removed_is_covered(paper, monkeypatch):
    monkeypatch.setattr(Document, "_remove_glyphs", lambda *_: None)
    old = word(paper, "Invoice")
    click(paper, old)
    QTest.keyClick(paper.view, Qt.Key.Key_Delete)
    assert "ค้นหาหรือคัดลอกได้" in paper.statusBar().currentMessage()
    dots = paper.document.render(0, 2, old.bbox)[3]
    assert min(dots) > 240  # nothing is seen there


def test_long_text_stays_in_its_cell(win, tmp_path):
    d = Document(win.cat)
    d.set_text(0, None, [[Run("ราคา รวม", "Sarabun", 14)]], (60, 100))
    with d.flat(0) as page:
        page.draw_line((130, 80), (130, 110), width=1)
    d.save(tmp_path / "cell.pdf")
    win.load(str(tmp_path / "cell.pdf"))
    win.a_select.trigger()
    click(win, word(win, "ราคา"))
    type_letters(win, "จำนวนเงินทั้งหมดที่ต้องจ่าย")
    win.view.commit()
    assert word(win, "รวม").bbox[2] < 130
    assert "ยาวกว่าที่ว่าง" in win.statusBar().currentMessage()


@pytest.mark.parametrize("text, wanted", [
    ("ผู้จัดการฝ่ายจัดซื้อ", 1), ("hello world", 2), ("東京 大阪", 2), ("สวัสดีครับ", 2)])
def test_words_of_many_languages(text, wanted):
    parts = [part for part, *_ in thai.clusters(text)]
    assert len([1 for a, b in thai.words(parts) if "".join(parts[a:b]).strip()]) == wanted


# -- pictures -----------------------------------------------------------------------

def read_all(win, qt):  # noqa: F811
    wait_for(qt, lambda: win.document.is_read(0))


def test_a_scan_is_read_and_changed(win, qt, tmp_path):  # noqa: F811
    path = scanned(win.cat, tmp_path / "scan.pdf", rule=True)
    win.load(str(path))
    assert not win.document.has_text(0)
    win.a_select.trigger()
    read_all(win, qt)
    line = " ".join(item.text for item in win.document.text_items(0))
    assert "จำกัด" in line and "Total" in line and "จัดซื้อ" in line
    old = word(win, "จำกัด")
    rules = win.document.render(0, 2, (50, 106, 500, 108))[3]
    click(win, old)
    assert win.view.selection[1].text == "จำกัด"
    type_letters(win, "มหาชน")
    win.view.commit()
    assert text_of(win) == "มหาชน"
    assert win.document.render(0, 2, (50, 106, 500, 108))[3] == rules
    assert word(win, "Total") and word(win, "Invoice")
    win.undo()
    assert text_of(win) == "" and word(win, "จำกัด")


def test_delete_clears_the_picture_too(win, qt, tmp_path):  # noqa: F811
    win.load(str(scanned(win.cat, tmp_path / "scan.pdf")))
    win.a_select.trigger()
    read_all(win, qt)
    old = word(win, "Total")
    click(win, old)
    QTest.keyClick(win.view, Qt.Key.Key_Delete)
    assert min(win.document.render(0, 2, old.bbox)[3]) > 230
    assert not [item for item in win.document.text_items(0, Unit.WORD) if item.text == "Total"]


def test_a_click_on_a_picture_beside_text(win, qt, tmp_path):  # noqa: F811
    """The page has text of its own, so only the click makes the program read its picture."""
    scanned(win.cat, tmp_path / "scan.pdf")
    d = Document(win.cat, tmp_path / "scan.pdf")
    d.set_text(0, None, [[Run("ตัวอักษรจริง", "Sarabun", 14)]], (60, 300))
    d.save(tmp_path / "both.pdf")
    win.load(str(tmp_path / "both.pdf"))
    win.a_select.trigger()
    QTest.qWait(600)
    assert not win.finder.is_reading()
    click(win, (70, 96))
    wait_for(qt, lambda: win.view.selection)
    assert win.view.selection[1].text == "บริษัท"


def test_nothing_to_read(win, qt, tmp_path):  # noqa: F811
    d = Document(win.cat)
    with d.flat(0) as page:
        page.draw_circle((200, 200), 60, color=None, fill=(0.2, 0.4, 0.8))
    d.save(tmp_path / "circle.pdf")
    win.load(str(tmp_path / "circle.pdf"))
    win.a_select.trigger()
    click(win, (200, 200))
    wait_for(qt, lambda: "ไม่ออก" in win.statusBar().currentMessage())


def test_closing_while_reading(win, qt, tmp_path):  # noqa: F811
    win.load(str(scanned(win.cat, tmp_path / "scan.pdf")))
    win.a_select.trigger()
    wait_for(qt, win.finder.is_reading)
    win.close_file(win.files.front)
    QTest.qWait(300)
    assert not win.document


def test_a_failure_is_told(win, qt, tmp_path, monkeypatch):  # noqa: F811
    monkeypatch.setattr(languages, "file_of", lambda code: tmp_path / "missing")
    win.load(str(scanned(win.cat, tmp_path / "scan.pdf")))
    win.a_select.trigger()
    wait_for(qt, lambda: "ไม่สำเร็จ" in win.statusBar().currentMessage())


def test_a_page_that_lies_crooked():
    picture = letters.Picture(b"\xff" * 1000 * 1400, 1000, 1400, 120)
    assert letters.crookedness(picture) == 0


# -- languages ----------------------------------------------------------------------

def test_every_language_has_a_name():
    try:
        for code in ("th", "en"):
            language.use_language(code)
            names = [languages.name(code) for code in languages.every_code()]
            assert len(set(names)) == len(names) > 100
    finally:
        language.use_language("th")
    assert languages.every_code()[:2] == ["tha", "eng"]


@pytest.fixture
def store(monkeypatch, tmp_path):
    """A place to fetch languages from; its content can be changed."""
    content = {"data": b"letters of Lao" * 9}
    known = {"source": "https://example.org/", "files": {"tha": [1, ""], "eng": [1, ""], "lao": [
        len(content["data"]), hashlib.sha256(content["data"]).hexdigest()]}}
    monkeypatch.setattr(languages, "_catalogue", lambda: known)
    monkeypatch.setattr(languages, "folder", lambda: tmp_path / "ภาษา")

    def download(url, target, progress):
        assert url == "https://example.org/lao.traineddata"
        target.write_bytes(content["data"])
        return progress(len(content["data"]), len(content["data"]))
    monkeypatch.setattr(type(SYSTEM), "download", staticmethod(download))
    return content


def test_fetching_a_language(store):
    assert not languages.file_of("lao")
    assert languages.fetch("lao", lambda done: True)
    assert languages.file_of("lao").read_bytes() == store["data"]


def test_a_changed_language_file_is_refused(store):
    store["data"] = store["data"].replace(b"Lao", b"XXX")
    with pytest.raises(OSError):
        languages.fetch("lao", lambda done: True)
    assert not languages.file_of("lao") and not list(languages.folder().iterdir())


def test_choosing_languages(qt):  # noqa: F811
    dialog = LanguagesDialog(None)
    assert dialog.codes() == ["tha", "eng"]
    dialog.search.setText("japan")
    shown = [row for row in dialog._rows() if not row.isHidden()]
    assert len(shown) == 1 and "ญี่ปุ่น" in shown[0].text()
    shown[0].setCheckState(Qt.CheckState.Checked)
    assert "jpn" in dialog.codes() and "MB" in dialog.need.text()
    dialog.deleteLater()


# -- fonts --------------------------------------------------------------------------

def test_a_letter_that_no_font_has():
    assert Catalogue().face_with("\U0001F9FF") is None
    assert Catalogue().face_with("ก").thai


def read_as_scan(path, folder, dpi):
    """The text of each line that is read from a picture of the first page."""
    with pymupdf.open(path) as doc:
        dots = doc[0].get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    picture = folder / "page"
    picture.write_bytes(json.dumps({"width": dots.width, "height": dots.height, "dpi": dpi}).encode() + b"\n" + bytes(dots.samples))
    return ["".join(word[0] for word in line["words"]) for line in read_picture(picture)]


def read_picture(picture) -> list:
    """What the second process says about a picture."""
    files = "|".join(str(languages.file_of(code)) for code in ("tha", "eng"))
    program = Path(__file__).resolve().parent.parent / "main.py"
    done = subprocess.run([sys.executable, program, letters.FLAG, picture, files, "0", "0"], capture_output=True, check=True)
    return [json.loads(line) for line in done.stdout.splitlines()]


@pytest.mark.parametrize("dpi", [200, 300])
def test_no_line_is_lost_below_a_heading(tmp_path, dpi):
    """A small line above a big heading made the heading swallow the paragraphs that follow."""
    lines = read_as_scan(Path(__file__).parent / "data" / "chrome.pdf", tmp_path, dpi)
    for start in ("บันทึกข้อความน้ำใจ", "เรียนผู้จัดการ", "ประสิทธิภาพ", "ประชุมชั้น", "ข้อความฟอนต์", "12/25/26"):
        assert any(line.startswith(start) for line in lines), start


@pytest.mark.parametrize("read, right", [("น้าใจ", "น้ำใจ"), ("ก้ากึ่ง", "ก้ำกึ่ง"), ("ค่าต่าสุด", "ค่าต่ำสุด"), ("ค่าน้า", "ค่าน้ำ"),
                                         ("เจ้าหน้าที่", "เจ้าหน้าที่"), ("ลูกค้าประจำ", "ลูกค้าประจำ"), ("ข้างหน้าบ้าน", "ข้างหน้าบ้าน")])
def test_sara_am_is_put_back(read, right):
    assert thai.with_sara_am(read) == right


def crowded_scan(cat, path):
    """A scan with lines so close together that marks of one reach into the rows of the next, and a word underlined."""
    d = Document(cat)
    for n, text in enumerate(("ผู้จัดการชุมชนดูแลปูกุ้ง", "กิจกรรม ที่ชื่อนี้มีปี่", "ผู้ซื้อที่ดินที่นี่ชื่อปิ่น")):
        d.set_text(0, None, [[Run(text, "Sarabun", 16)]], (60, 100 + 24 * n))
    d.set_text(0, None, [[Run("งาน underlined", "Sarabun", 16)]], (60, 220))
    with d.flat(0) as page:
        page.draw_line((90, 223), (163, 223), width=0.8)
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=200))
        out.save(path)
    return path


def with_letters_read(cat, path):
    """The document after its first page has been read, without the window."""
    document = Document(cat, str(path))
    sheet = document.picture_to_read(0)
    picture = path.with_name("page")
    picture.write_bytes(sheet.as_file())
    for line in read_picture(picture):
        document.add_read(0, sheet.line(line))
    return document


def ink_between(document, top, bottom, left=0, right=595):
    width, height, stride, dots = document.render(0, 2, (left, top, right, bottom))
    return [dots[y * stride:y * stride + 3 * width] for y in range(height)]


def replaced(document, start, new):
    item = next(i for i in document.text_items(0, Unit.WORD) if i.text.startswith(start))
    document.set_text(0, item, [[replace(item.lines[0][0], text=new)]], item.origin, item.direction)


@pytest.fixture
def cat():
    return Catalogue()


def test_lines_close_by_keep_their_marks(cat, tmp_path):
    """Moving the rest of a line used to cut through the lines above and below."""
    document = with_letters_read(cat, crowded_scan(cat, tmp_path / "scan.pdf"))
    before = ink_between(document, 85, 99.5) + ink_between(document, 128, 145)
    replaced(document, "กิจ", "งาน")
    after = ink_between(document, 85, 99.5) + ink_between(document, 128, 145)
    changed = sum(abs(a - b) > 90 for old, now in zip(before, after) for a, b in zip(old, now))
    assert changed < 60


def test_an_underline_goes_with_its_words(cat, tmp_path):
    document = with_letters_read(cat, crowded_scan(cat, tmp_path / "scan.pdf"))
    replaced(document, "งาน", "งานประชุม")
    assert not any(min(row) < 128 for row in ink_between(document, 222.5, 223.5, 87, 100))
    assert all(min(row) < 128 for row in ink_between(document, 222.9, 223.1, 200, 210))


def test_letters_that_no_font_has_take_no_time(cat):
    """Every search opened all font files again."""
    start = time.monotonic()
    for number in range(200):
        assert cat.face_with(chr(0xF0000 + number)) is None
    assert time.monotonic() - start < 1


def test_a_longer_word_moves_the_letters_of_the_file(cat, tmp_path):
    """The rest of the line used to stay under a longer word, or came back in another font."""
    path = tmp_path / "a.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_font("F1", fontfile=str(cat.faces["Kanit"][0].path))
        page.insert_text((60, 100), "Annual report summary", fontname="F1", fontsize=16)
        doc.save(path)
    document = Document(cat, str(path))
    replaced(document, "report", "statement of")
    words = {i.text.strip(): i for i in document.text_items(0, Unit.WORD)}
    assert words["summary"].bbox[0] > words["of"].bbox[2] - 1
    spans = [span for block in document.doc[0].get_text("dict")["blocks"] for line in block["lines"] for span in line["spans"]]
    assert "Kanit" in next(span["font"] for span in spans if "summary" in span["text"])


@pytest.mark.parametrize("drawing, dropped, left", [
    ("14 TL 60 700 Td (one) Tj (two) ' (six) '", "one", {"two": 156, "six": 170}),
    ("60 700 Td (one) Tj ET BT 1 0 0 1 60 600 Tm [(t) 5 (wo)] TJ", "one", {"two": 242}),
    ("60 700 Td (one) Tj 9 TL 0 -20 TD T* (two) Tj", "one", {"two": 182})])
def test_other_lines_stay_when_text_goes(cat, tmp_path, drawing, dropped, left):
    """MuPDF's filter lost the distance between lines, and moved what comes after a text object that it emptied."""
    path = tmp_path / "a.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_font("helv")
        xref = doc.get_new_xref()
        doc.update_object(xref, "<<>>")
        doc.update_stream(xref, f"BT /helv 12 Tf {drawing} ET".encode(), new=True)
        page.set_contents(xref)
        doc.save(path)
    document = Document(cat, str(path))
    document.delete_text(0, next(i for i in document.text_items(0, Unit.WORD) if i.text == dropped))
    assert {i.text: round(i.origin[1]) for i in document.text_items(0, Unit.WORD)} == left
    assert all(abs(i.origin[0] - 60) < 0.1 for i in document.text_items(0, Unit.WORD))


def test_a_stamp_over_the_lines_does_not_hide_them(cat, tmp_path):
    d = Document(cat)
    for n, text in enumerate(("ได้รับเงินจำนวน 45,500.00 บาทถ้วน", "ผู้รับเงิน นางสาวมาลี มีสุข ตำแหน่ง เจ้าหน้าที่")):
        d.set_text(0, None, [[Run(text, "Sarabun", 12)]], (60, 120 + 28 * n))
    with d.flat(0) as page:
        turned = pymupdf.Point(320, 140), pymupdf.Matrix(1, 1).prerotate(14)
        page.draw_rect((240, 115, 420, 165), color=(0.86, 0.2, 0.2), width=3, morph=turned)
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=200))
        out.save(tmp_path / "scan.pdf")
    read = "".join(i.text for i in with_letters_read(cat, tmp_path / "scan.pdf").text_items(0)).replace(" ", "")
    assert "ได้รับเงิน" in read and "นางสาวมาลี" in read


def test_tone_marks_right_below_a_ruled_line_are_read(cat, tmp_path):
    d = Document(cat)
    d.set_text(0, None, [[Run("รวมทั้งสิ้น", "Sarabun", 12.5, bold=True)]], (380, 120))
    with d.flat(0) as page:
        page.draw_line((60, 104.6), (540, 104.6), width=0.7)
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=300))
        out.save(tmp_path / "scan.pdf")
    assert [i.text for i in with_letters_read(cat, tmp_path / "scan.pdf").text_items(0)] == ["รวมทั้งสิ้น"]


def test_a_line_right_above_a_heading_stays_a_line(cat, tmp_path):
    d = Document(cat)
    d.set_text(0, None, [[Run("เปิดไฟล์แล้วจะเห็นหน้าจอนี้ แบ่งเป็น 6 ส่วน", "Sarabun", 11)]], (60, 100))
    d.set_text(0, None, [[Run("แถบเครื่องมือ", "Sarabun", 24, bold=True)]], (60, 129))
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=200))
        out.save(tmp_path / "scan.pdf")
    read = [i.text.replace(" ", "") for i in with_letters_read(cat, tmp_path / "scan.pdf").text_items(0)]
    assert len(read) == 2 and read[0] == "เปิดไฟล์แล้วจะเห็นหน้าจอนี้แบ่งเป็น6ส่วน"


def test_an_address_close_to_a_logo_is_read(cat, tmp_path):
    d = Document(cat)
    for n, text in enumerate(("โรงเรียนบ้านตัวอย่าง", "123 ถนนสุขใจ อำเภอเมือง", "www.example.com")):
        d.set_text(0, None, [[Run(text, "Sarabun", 11)]], (120, 60 + 17 * n))
    with d.flat(0) as page:
        page.draw_rect((60, 48, 111, 98), color=None, fill=(0.3, 0.3, 0.3))
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=200))
        out.save(tmp_path / "scan.pdf")
    read = "".join(i.text for i in with_letters_read(cat, tmp_path / "scan.pdf").text_items(0))
    assert "โรงเรียน" in read and "123" in read and "example" in read


def test_dots_to_write_on_are_not_read_as_letters(cat, tmp_path):
    d = Document(cat)
    d.set_text(0, None, [[Run("นายสมชาย ใจดี " + "." * 60 + " (ลงชื่อ) อนุมัติ", "Sarabun", 12)]], (50, 100))
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=150))
        out.save(tmp_path / "scan.pdf")
    left, right = sorted(with_letters_read(cat, tmp_path / "scan.pdf").text_items(0), key=lambda item: item.bbox[0])
    assert left.text.replace(" ", "") == "นายสมชายใจดี" and "อนุมัติ" in right.text
    assert all(11 < item.lines[0][0].size < 13 for item in (left, right))


def test_a_mark_goes_to_the_next_line_when_the_word_above_has_none():
    lines = [(0, 20, 40), (60, 80, 40)]     # top, bottom of the small letters, size
    letter, mark, below = (inkparts.Part([(y, 0, 10) for y in range(*rows)]) for rows in ((0, 20), (25, 30), (60, 80)))
    pieces = [letter, mark, below]
    assert inkparts.share(pieces, lines) == [0, 0, 1]
    assert inkparts.share(pieces, lines, reaches_below=lambda n, box: n != 0) == [0, 1, 1]


def test_letters_with_a_tail_or_a_mark_below_are_known():
    assert all(thai.ends_at_the_line(word) for word in ("กิจกรรม", "วันที่", "Total", "12.5"))
    assert not any(thai.ends_at_the_line(word) for word in ("ชุม", "ผู้", "ญ", "ฎ", "ฏ", "ฐ", "ฤ", "ฦ", "page", "(ก)"))


def test_a_scan_that_is_far_larger_than_paper(cat, tmp_path):
    """Some programs make a point of each dot. Such pages could hardly be read, and parts of deleted letters stayed."""
    d = Document(cat)
    d.set_text(0, None, [[Run("ประชุมฝ่ายบัญชี", "Sarabun", 22)]], (60, 100))
    with pymupdf.open() as out:
        picture = d.doc[0].get_pixmap(dpi=216)
        page = out.new_page(width=picture.width, height=picture.height)
        page.insert_image(page.rect, pixmap=picture)
        out.save(tmp_path / "scan.pdf")
    document = with_letters_read(cat, tmp_path / "scan.pdf")
    line, = document.text_items(0)
    assert "".join(line.text.split()) == "ประชุมฝ่ายบัญชี" and line.lines[0][0].size == pytest.approx(66, rel=0.12)
    document.delete_text(0, line)
    assert min(document.doc[0].get_pixmap(colorspace=pymupdf.csGRAY).samples) > 200


def test_a_cell_of_a_scanned_table(cat, tmp_path):
    d = Document(cat)
    for text, x in (("รายการ", 66), ("120", 206)):
        d.set_text(0, None, [[Run(text, "Sarabun", 14)]], (x, 100))
    with d.flat(0) as page:
        for y in (80, 107, 134):
            page.draw_line((50, y), (320, y), width=0.8)
        for x in (50, 200, 320):
            page.draw_line((x, 80), (x, 134), width=0.8)
    with pymupdf.open() as out:
        page = out.new_page(width=d.doc[0].rect.width, height=d.doc[0].rect.height)
        page.insert_image(page.rect, pixmap=d.doc[0].get_pixmap(dpi=200))
        out.save(tmp_path / "scan.pdf")
    unread = Document(cat, str(tmp_path / "scan.pdf"))
    assert unread.cell_text(0, *unread.cell_at(0, (120, 95)), Run("")) is None
    document = with_letters_read(cat, tmp_path / "scan.pdf")
    filled = document.cell_text(0, *document.cell_at(0, (120, 95)), Run(""))
    assert "".join(run.text for run in filled.paragraphs[0]) == "รายการ"
    empty = document.cell_text(0, *document.cell_at(0, (120, 120)), Run(""))
    assert not empty.pieces
    document.set_cell(0, empty, [[replace(empty.style, text="ปากกา")]])
    assert "ปากกา" in [item.text for item in document.text_items(0)]


def test_a_raised_mark_without_text_goes_with_its_word(cat, tmp_path):
    """LibreOffice draws the circle of SARA AM apart from the rest, a little higher. It used to stay on the page."""
    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_font("F1", fontfile=str(cat.faces["Sarabun"][0].path))
        page.insert_text((60, 100), "ล\u0e4dา", fontname="F1", fontsize=20)
        xref = page.get_contents()[0]
        glyphs = re.search(rb"<([0-9a-fA-F]{12})>", doc.xref_stream(xref))[1]
        high = page.rect.height
        shown = "".join(f"1 0 0 1 {x} {high - y} Tm <{glyphs[4 * n:4 * n + 4].decode()}> Tj\n"
                        for n, (x, y) in enumerate(((60, 100), (73, 97), (72, 100))))
        doc.update_stream(xref, f"BT /F1 20 Tf /Span<</ActualText<FEFF0E250E33>>>BDC\n{shown}EMC ET".encode())
        doc.save(tmp_path / "a.pdf")
    document = Document(cat, str(tmp_path / "a.pdf"))
    item, = document.text_items(0)
    assert item.text == "ลำ"
    document.delete_text(0, item)
    assert min(document.doc[0].get_pixmap(colorspace=pymupdf.csGRAY).samples) == 255
