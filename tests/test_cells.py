"""Typing straight into the cells of a table."""
import time
from dataclasses import replace

import pymupdf
import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from test_ui import close_unasked, qt  # noqa: F401 (qt is a fixture)

from pdfthai import app as ui
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run, ink

COLUMNS, ROWS = (60, 120, 260, 340), (80, 104, 128, 152)
WORDS = (("ที่", "รายการ", "จำนวน"), ("1", "น้ำดื่ม", "20"), ("2", "", "5"))
SHADE = (0.86, 0.92, 0.98)


def make_table(path, rotation=0):
    """A table with a shaded first row and an empty cell in the last one."""
    document = Document(Catalogue())
    page = document.doc[0]
    page.draw_rect(pymupdf.Rect(COLUMNS[0], ROWS[0], COLUMNS[-1], ROWS[1]), color=None, fill=SHADE)
    for x in COLUMNS:
        page.draw_line((x, ROWS[0]), (x, ROWS[-1]), width=0.75)
    for y in ROWS:
        page.draw_line((COLUMNS[0], y), (COLUMNS[-1], y), width=0.75)
    for top, row in zip(ROWS, WORDS):
        for left, word in zip(COLUMNS, row):
            if word:
                document.set_text(0, None, [[Run(word, size=11)]], (left + 6, top + 16))
    document.set_text(0, None, [[Run("ข้อความนอกตาราง", size=14)]], (60, 220))
    document.doc[0].set_rotation(rotation)
    document.save(path)


@pytest.fixture
def win(qt, tmp_path):  # noqa: F811
    path = tmp_path / "ตาราง.pdf"
    make_table(path)
    w = ui.MainWindow(Catalogue(), load_fonts=False)
    w.show()
    w.load(str(path))
    w.a_select.trigger()
    qt.processEvents()
    yield w
    w.view.cancel()
    close_unasked(w)


def middle(column, row):
    return (COLUMNS[column] + COLUMNS[column + 1]) / 2, (ROWS[row] + ROWS[row + 1]) / 2


def click(w, x, y):
    spot = w.view.mapFromScene(w.view.pages[0].mapToScene(QPointF(x, y)))
    QTest.mouseClick(w.view.viewport(), Qt.MouseButton.LeftButton, pos=spot)


def key(w, code, modifier=Qt.KeyboardModifier.NoModifier):
    QTest.keyClick(w.focusWidget(), code, modifier)


def type_text(w, text):
    """What the keyboard does. Thai has no key codes in the tests, so it is put in as text."""
    w.view.editor.insert_plain(text)


def words(w, column, row):
    x0, x1, y0, y1 = COLUMNS[column], COLUMNS[column + 1], ROWS[row], ROWS[row + 1]
    found = [i for i in w.document.text_items(0) if x0 < i.bbox[0] < x1 and y0 < i.origin[1] < y1]
    return " ".join(i.text for i in sorted(found, key=lambda i: (i.origin[1], i.origin[0])))


def cell_of(w):
    """(column, row) of the cell being typed in."""
    cell = w.view.editor.text.cell
    x, y = (cell.x0 + cell.x1) / 2, (cell.y0 + cell.y1) / 2
    return (next(i for i in range(3) if COLUMNS[i] < x < COLUMNS[i + 1]), next(i for i in range(3) if ROWS[i] < y < ROWS[i + 1]))


def test_one_click_gives_a_cursor(win):
    click(win, *middle(1, 1))
    assert cell_of(win) == (1, 1)
    assert win.view.editor.hasFocus() and win.view.scene().focusItem() is win.view.editor
    QTest.keyClicks(win.focusWidget(), "abc")
    click(win, 450, 600)
    assert not win.view.editor and "abc" in words(win, 1, 1)


def test_the_cursor_stands_where_the_click_was(win):
    click(win, COLUMNS[1] + 6.5, ROWS[1] + 13)
    type_text(win, "X")
    key(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert words(win, 1, 1) == "Xน้ำดื่ม"


def test_an_empty_cell_takes_text_that_looks_like_its_neighbours(win):
    click(win, *middle(1, 2))
    type_text(win, "กระดาษ")
    key(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert words(win, 1, 2) == "กระดาษ"
    new = next(i for i in win.document.text_items(0) if i.text == "กระดาษ")
    above = next(i for i in win.document.text_items(0) if i.text == "น้ำดื่ม")
    assert abs(new.origin[0] - above.origin[0]) < 0.5 and abs(new.origin[1] - (ROWS[2] + 16)) < 0.5
    assert abs(new.lines[0][0].size - above.lines[0][0].size) < 0.3


def test_enter_keeps_the_text_and_goes_down(win):
    click(win, *middle(2, 1))
    type_text(win, "0")
    key(win, Qt.Key.Key_Return)
    assert words(win, 2, 1) == "200" and cell_of(win) == (2, 2)


def test_tab_goes_on_and_shift_tab_goes_back(win):
    click(win, *middle(1, 1))
    key(win, Qt.Key.Key_Tab)
    assert cell_of(win) == (2, 1)
    key(win, Qt.Key.Key_Tab)
    assert cell_of(win) == (0, 2)
    key(win, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert cell_of(win) == (2, 1)
    assert not win.document.dirty


def test_the_table_ends_after_the_last_cell(win):
    click(win, *middle(2, 2))
    type_text(win, "5")
    key(win, Qt.Key.Key_Tab)
    assert not win.view.editor and words(win, 2, 2) == "55"
    click(win, *middle(0, 2))
    key(win, Qt.Key.Key_Return)
    assert not win.view.editor


def test_escape_brings_the_old_text_back(win):
    click(win, *middle(1, 1))
    type_text(win, "xyz")
    key(win, Qt.Key.Key_Escape)
    assert not win.view.editor and not win.document.dirty and words(win, 1, 1) == "น้ำดื่ม"


def test_clicking_another_cell_keeps_the_text_and_opens_that_one(win):
    click(win, *middle(0, 1))
    type_text(win, "0")
    click(win, *middle(2, 1))
    assert words(win, 0, 1) == "10" and cell_of(win) == (2, 1)


def test_one_undo_takes_back_one_cell(win):
    click(win, *middle(0, 1))
    type_text(win, "0")
    key(win, Qt.Key.Key_Tab)
    type_text(win, "!")
    key(win, Qt.Key.Key_Return)
    win.view.cancel()
    win.undo()
    assert words(win, 1, 1) == "น้ำดื่ม" and words(win, 0, 1) == "10"
    win.undo()
    assert words(win, 0, 1) == "1" and not win.document.dirty


def test_a_cell_can_be_emptied(win):
    click(win, *middle(1, 1))
    key(win, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    key(win, Qt.Key.Key_Delete)
    key(win, Qt.Key.Key_Return)
    assert words(win, 1, 1) == ""


def dots(w, box):
    return w.document.doc[0].get_pixmap(clip=pymupdf.Rect(box), dpi=144).samples


def test_borders_colour_and_neighbours_stay_with_long_text(win):
    others = [(COLUMNS[0] - 2, ROWS[1] - 1, COLUMNS[-1] + 2, ROWS[-1] + 2), (COLUMNS[0] - 2, ROWS[0] - 2, COLUMNS[1], ROWS[1]),
              (COLUMNS[2] - 1, ROWS[0] - 2, COLUMNS[-1] + 2, ROWS[1]), (COLUMNS[1], ROWS[0] - 2, COLUMNS[2], ROWS[0] + 0.4)]
    before = [dots(win, box) for box in others]
    click(win, *middle(1, 0))
    type_text(win, "ผู้ใหญ่ซื้อน้ำดื่มที่ร้านเดิม " * 4)
    key(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    assert [dots(win, box) for box in others] == before
    inside = win.document.doc[0].get_pixmap(clip=pymupdf.Rect(COLUMNS[1] + 1, ROWS[0] + 1, COLUMNS[1] + 3, ROWS[1] - 1), dpi=144)
    assert abs(inside.pixel(0, 0)[0] - 255 * SHADE[0]) < 3


def test_the_box_has_the_colour_of_the_cell(win):
    for row, color in ((0, [round(255 * part) for part in SHADE]), (1, [255] * 3), (2, [255] * 3)):
        click(win, *middle(1, row))
        assert win.view.editor.background.getRgb()[:3] == pytest.approx(color, abs=2)


def test_the_box_shows_the_text_where_the_page_will_have_it(win):
    click(win, *middle(1, 1))
    type_text(win, " ผู้ใหญ่")
    shown = win.view.editor.origin
    key(win, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    kept = next(i for i in win.document.text_items(0) if i.text.startswith("น้ำดื่ม"))
    assert abs(kept.origin[0] - shown[0]) < 0.3 and abs(kept.origin[1] - shown[1]) < 0.3


def test_outside_a_table_a_click_still_chooses_a_word(win):
    click(win, 70, 216)
    assert not win.view.editor and win.view.selection[1].text


@pytest.mark.parametrize("rotation", (90, 180, 270))
def test_turned_pages(win, tmp_path, rotation):
    path = tmp_path / "หมุน.pdf"
    make_table(path, rotation)
    win.load(str(path))
    win.a_select.trigger()
    click(win, *middle(0, 1))
    type_text(win, "0")
    key(win, Qt.Key.Key_Return)
    assert words(win, 0, 1) == "10" and cell_of(win) == (0, 2)


def test_a_photo_of_a_table_does_not_keep_people_waiting(win, tmp_path):
    """One dot of the photo is one point here, so the page is five times as large as paper."""
    with pymupdf.open(tmp_path / "ตาราง.pdf") as table, pymupdf.open() as photo:
        dots = table[0].get_pixmap(matrix=pymupdf.Matrix(5, 5))
        page = photo.new_page(width=dots.width, height=dots.height)
        page.insert_image(page.rect, stream=dots.tobytes("jpg"))
        photo.save(tmp_path / "photo.pdf")
    start = time.monotonic()
    found = Document(Catalogue(), tmp_path / "photo.pdf").cells(0)
    assert time.monotonic() - start < 3
    assert len(found) == len(win.document.cells(0))
    assert all(abs(side / 5 - other) < 3 for cell, same in zip(sorted(found), sorted(win.document.cells(0)))
               for side, other in zip(cell, same))


@pytest.mark.parametrize("draw", [
    lambda page, box: page.draw_rect(box, color=None, fill=(1, 1, 0)),
    lambda page, box: page.draw_polyline([box.tl, box.tr, box.br, box.bl], color=None, fill=(1, 1, 0), closePath=True)])
def test_text_that_another_program_highlighted_is_no_table(draw):
    document = Document(Catalogue())
    for n, words in enumerate(("หนึ่งสองสามสี่ห้า", "หนึ่งสองสามสี่ห้าหก", "หนึ่งสองสามสี่ห้า", "หนึ่งสอง")):
        document.set_text(0, None, [[Run(words, size=14)]], (60, 100 + 18 * n))
    for item in document.text_items(0):
        x0, _, x1, _ = item.bbox
        draw(document.doc[0], pymupdf.Rect(x0, item.origin[1] - 13, x1, item.origin[1] + 5))
    document.forget_text()
    assert document.cells(0) == []


def test_a_highlighted_word_leaves_its_cell_whole(win):
    before, item = win.document.cells(0), next(i for i in win.document.text_items(0) if i.text == "น้ำดื่ม")
    win.document.doc[0].draw_rect(pymupdf.Rect(item.bbox), color=None, fill=(1, 1, 0), overlay=False)
    win.document.forget_text()
    assert win.document.cells(0) == before


def test_low_and_high_marks_stay_between_the_borders(win):
    """The cell is just as high as the word needs, so there is one place only."""
    table, cell = win.document.cell_at(0, middle(1, 1))
    text = win.document.cell_text(0, table, cell, Run(""))
    word = [[Run("ผู้ใหญ่", size=60)]]
    made = text.layout(win.cat, word)
    above, below = ink(win.cat, made.lines[0])
    assert made.first - above >= cell.y0 and made.first + below <= cell.y1


def test_long_text_gets_closer_lines_before_it_gets_tiny(win):
    table, cell = win.document.cell_at(0, middle(0, 1))
    text = win.document.cell_text(0, table, cell, Run(""))
    long = [[replace(text.style, text="office paper and blue pens and rulers and staples and envelopes")]]
    made = text.layout(win.cat, long)
    size = text.style.size * made.scale
    assert len(made.lines) > 1 and made.leading < 1.3 * size
    inks = [ink(win.cat, line) for line in made.lines]
    assert all(below + above <= made.leading for (_, below), (above, _) in zip(inks, inks[1:]))
    assert made.first + (len(inks) - 1) * made.leading + inks[-1][1] <= cell.y1
    assert text.becomes_tiny(win.cat, [[replace(text.style, text="ใบเสนอราคาวัสดุสำนักงาน" * 6)]])
    assert not text.becomes_tiny(win.cat, [[replace(text.style, text="12")]])


def test_a_huge_picture_is_unpacked_for_one_size(win, monkeypatch, tmp_path):
    """The small views of such a page are made from one that is a little larger, and look the same."""
    with pymupdf.open(tmp_path / "ตาราง.pdf") as table, pymupdf.open() as scan:
        page = scan.new_page(width=600, height=850)
        page.insert_image(page.rect, stream=table[0].get_pixmap(matrix=pymupdf.Matrix(5, 5)).tobytes("jpg"))
        scan.save(tmp_path / "scan.pdf")
    usual = Document(Catalogue(), tmp_path / "scan.pdf").render(0, 0.5)
    monkeypatch.setattr("pdfthai.document.HUGE_PICTURE", 1_000_000)
    small = Document(Catalogue(), tmp_path / "scan.pdf").render(0, 0.5)
    assert small[:3] == usual[:3]
    assert sum(abs(a - b) for a, b in zip(small[3], usual[3])) / len(usual[3]) < 3
