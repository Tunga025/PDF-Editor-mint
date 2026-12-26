"""TC-313..351: typing straight into the cells of a table (1.3.0)."""
import json
from pathlib import Path

import numpy as np
import pymupdf
import pypdfium2
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from kit import case, click, pump, wait

pytest.importorskip("pdfthai.tables", reason="ต้องใช้โปรแกรมเวอร์ชัน 1.3.0 ขึ้นไป")
from pdfthai import updates
from pdfthai.document import Document
from pdfthai.textitem import Unit

TABLES = Path(__file__).parent / "tables"
TRUTH = json.loads((TABLES / "truth.json").read_text(encoding="utf-8"))
CLICK, KEYS, LOOKS, KINDS, NEWS = ("พิมพ์ในเซลล์: คลิก", "พิมพ์ในเซลล์: ปุ่ม Enter Tab Esc", "พิมพ์ในเซลล์: สีพื้นและเส้นขอบ",
                                   "พิมพ์ในเซลล์: ตารางหลายแบบ", "แถบบอกเวอร์ชันใหม่")
SHIFT, CTRL = Qt.KeyboardModifier.ShiftModifier, Qt.KeyboardModifier.ControlModifier
SCALE = 4


class Sheet:
    """A window with one of the sample tables, whose true cells are known."""

    def __init__(self, win, name, table=0):
        self.win, self.rows = win, (TRUTH.get(name.split("_turned")[0]) or [None])[table]
        win.format_bar.show_unit(Unit.WORD)
        win.load(str(TABLES / f"{name}.pdf"))
        win.a_select.trigger()
        pump()

    def box(self, row, column):
        return self.rows[row][column]["box"]

    def click(self, row, column):
        x0, y0, x1, y1 = self.box(row, column)
        self.click_at((x0 + x1) / 2, (y0 + y1) / 2)

    def click_at(self, x, y):
        click(self.win, x, y)
        QTest.qWait(QApplication.doubleClickInterval() // 8)
        pump()

    def key(self, code, modifier=Qt.KeyboardModifier.NoModifier):
        QTest.keyClick(self.win.focusWidget(), code, modifier)
        pump(5)

    def type(self, text):
        assert self.win.view.editor, "ไม่มีเคอร์เซอร์ในเซลล์"
        self.win.view.editor.insert_plain(text)

    def replace(self, text):
        self.key(Qt.Key.Key_A, CTRL)
        self.type(text)

    @property
    def place(self):
        """(row, column) being typed in, or None."""
        editor = self.win.view.editor
        if not editor:
            return None
        cell = editor.text.cell
        x, y = (cell.x0 + cell.x1) / 2, (cell.y0 + cell.y1) / 2
        return next((r, c) for r, row in enumerate(self.rows) for c, own in enumerate(row)
                    if own["box"][0] < x < own["box"][2] and own["box"][1] < y < own["box"][3])

    def text(self, row, column):
        return read(self.win.document, self.box(row, column))

    def picture(self):
        return picture(self.win.document)


def read(document, box):
    x0, y0, x1, y1 = box
    own = [i for i in document.text_items(0) if x0 - 1 <= i.bbox[0] and i.bbox[2] <= x1 + 1 and y0 < i.origin[1] < y1 + 1]
    return " ".join(i.text.strip() for i in sorted(own, key=lambda i: (round(i.origin[1]), i.origin[0])))


def picture(document):
    width, height, stride, dots = document.render(0, SCALE)
    return np.frombuffer(dots, "uint8").reshape(height, stride)[:, :width * 3].reshape(height, width, 3).astype("int16")


def changed_outside(before, after, box):
    """How many dots changed that are not in the box."""
    changed = abs(before - after).max(2) > 24
    x0, y0, x1, y1 = (round(side * SCALE) for side in box)
    changed[y0:y1, x0:x1] = False
    return int(changed.sum())


@pytest.fixture
def sheet(win):
    yield lambda *what: Sheet(win, *what)
    win.view.cancel()
    win.finder.stop()


@case(313, CLICK, "คลิกหนึ่งครั้งในเซลล์ที่มีข้อความ แล้วกดแป้นพิมพ์ทันที", "มีเคอร์เซอร์ในเซลล์นั้น และตัวอักษรเข้าไปอยู่ในเซลล์")
def test_click_and_type(sheet):
    s = sheet("grid")
    s.click(1, 2)
    assert s.place == (1, 2) and s.win.view.editor.hasFocus()
    QTest.keyClicks(s.win.focusWidget(), "345")
    s.key(Qt.Key.Key_Return, CTRL)
    assert "345" in s.text(1, 2)


@case(314, CLICK, "คลิกเซลล์ว่าง แล้วพิมพ์ภาษาไทย", "ข้อความใหม่อยู่ในเซลล์ ขนาดและชิดขอบเหมือนเซลล์ในคอลัมน์เดียวกัน")
def test_empty_cell(sheet):
    s = sheet("empty")
    row, column = next((r, c) for r, cells in enumerate(s.rows) for c, cell in enumerate(cells) if r and not cell["text"].strip())
    s.click(row, column)
    assert s.place == (row, column)
    s.type("ผู้ป่วย")
    s.key(Qt.Key.Key_Return, CTRL)
    assert s.text(row, column) == "ผู้ป่วย"


@case(315, CLICK, "คลิกหน้าอักษรตัวแรก แล้วพิมพ์", "ข้อความแทรกตรงจุดที่คลิก ไม่ใช่ท้ายข้อความ")
def test_cursor_where_clicked(sheet):
    s = sheet("grid")
    was = s.text(1, 1)
    first = next(i for i in s.win.document.text_items(0) if i.text.strip() == was)
    s.click_at(first.bbox[0] + 0.3, first.origin[1] - 3)
    s.type("X")
    s.key(Qt.Key.Key_Return, CTRL)
    assert s.text(1, 1) == "X" + was


@case(316, CLICK, "พิมพ์ในเซลล์ แล้วคลิกที่ว่างนอกตาราง", "ข้อความถูกบันทึกและกล่องปิด")
def test_click_away(sheet):
    s = sheet("grid")
    s.click(2, 1)
    s.replace("ก้ำกึ่ง")
    s.click_at(500, 700)
    assert s.place is None and s.text(2, 1) == "ก้ำกึ่ง"


@case(317, CLICK, "พิมพ์ในเซลล์ แล้วคลิกอีกเซลล์", "เซลล์แรกถูกบันทึก และมีเคอร์เซอร์ในเซลล์ที่สอง")
def test_click_other_cell(sheet):
    s = sheet("grid")
    s.click(2, 1)
    s.replace("ปั๊มน้ำ")
    s.click(3, 3)
    assert s.text(2, 1) == "ปั๊มน้ำ" and s.place == (3, 3)


@case(318, CLICK, "คลิกเข้าออกทุกเซลล์โดยไม่พิมพ์อะไร", "ไฟล์ไม่เปลี่ยน และไม่มีอะไรให้เลิกทำ")
def test_only_looking(sheet):
    s = sheet("merged")
    before = s.picture()
    for row, cells in enumerate(s.rows):
        for column in range(len(cells)):
            s.click(row, column)
            assert s.place == (row, column)
    s.key(Qt.Key.Key_Return, CTRL)
    assert not s.win.document.dirty and (s.picture() == before).all()


@case(319, KEYS, "กด Enter ไล่ลงทั้งคอลัมน์ พิมพ์เลขใหม่ทุกแถว", "บันทึกทุกแถว ไปคอลัมน์เดิมของแถวถัดไป และจบที่แถวสุดท้าย")
def test_enter_down(sheet):
    s = sheet("zebra_border")
    s.click(1, 2)
    for row in range(1, len(s.rows)):
        assert s.place == (row, 2)
        s.replace(str(row * 11))
        s.key(Qt.Key.Key_Return)
    assert s.place is None and "แถวสุดท้าย" in s.win.statusBar().currentMessage()
    assert [s.text(row, 2) for row in range(1, len(s.rows))] == [str(row * 11) for row in range(1, len(s.rows))]


@case(320, KEYS, "กด Tab ไล่ทุกเซลล์ตั้งแต่เซลล์แรก พิมพ์ข้อความใหม่ทุกเซลล์", "ไปทีละเซลล์จากซ้ายไปขวา ขึ้นแถวใหม่เอง และบันทึกครบ")
def test_tab_through(sheet):
    s = sheet("grid")
    s.click(0, 0)
    places = [(r, c) for r, row in enumerate(s.rows) for c in range(len(row))]
    for row, column in places:
        assert s.place == (row, column)
        s.replace(f"{row}{column}")
        s.key(Qt.Key.Key_Tab)
    assert s.place is None and "เซลล์สุดท้าย" in s.win.statusBar().currentMessage()
    assert [s.text(*place) for place in places] == [f"{r}{c}" for r, c in places]


@case(321, KEYS, "กด Shift+Tab ในเซลล์แรกของแถว", "บันทึก และกลับไปเซลล์สุดท้ายของแถวก่อน")
def test_back(sheet):
    s = sheet("grid")
    s.click(2, 0)
    s.replace("9")
    s.key(Qt.Key.Key_Backtab, SHIFT)
    assert s.text(2, 0) == "9" and s.place == (1, len(s.rows[1]) - 1)


@case(322, KEYS, "พิมพ์แล้วกด Esc", "ข้อความเดิมกลับมา ไฟล์ไม่เปลี่ยน")
def test_escape(sheet):
    s = sheet("zebra")
    before, was = s.picture(), s.text(1, 1)
    s.click(1, 1)
    s.replace("ผิด")
    s.key(Qt.Key.Key_Escape)
    assert s.place is None and s.text(1, 1) == was and not s.win.document.dirty and (s.picture() == before).all()


@case(323, KEYS, "บันทึกด้วย Tab แล้วกด Esc ในเซลล์ถัดไป", "ยกเลิกเฉพาะเซลล์ที่สอง เซลล์แรกยังบันทึกอยู่")
def test_escape_only_this(sheet):
    s = sheet("grid")
    was = s.text(1, 2)
    s.click(1, 1)
    s.replace("ใหม่")
    s.key(Qt.Key.Key_Tab)
    s.replace("ผิด")
    s.key(Qt.Key.Key_Escape)
    assert s.text(1, 1) == "ใหม่" and s.text(1, 2) == was


@case(324, KEYS, "แก้สามเซลล์ แล้วเลิกทำสามครั้งและทำซ้ำสามครั้ง", "ย้อนและคืนทีละเซลล์ ภาพตรงกับก่อนและหลังแก้ทุกจุด")
def test_undo(sheet):
    s = sheet("grid")
    before = s.picture()
    s.click(1, 1)
    for text in ("ก", "ข", "ค"):
        s.replace(text)
        s.key(Qt.Key.Key_Tab)
    s.key(Qt.Key.Key_Escape)
    after = s.picture()
    for _ in range(3):
        s.win.undo()
    assert (s.picture() == before).all() and not s.win.document.dirty
    for _ in range(3):
        s.win.redo()
    assert (s.picture() == after).all()


@case(325, KEYS, "กด Shift+Enter กลางเซลล์", "ได้สองบรรทัดในเซลล์เดียว ไม่ย้ายเซลล์")
def test_new_line(sheet):
    s = sheet("wrapped")
    row, column = max(((r, c) for r, row in enumerate(s.rows) for c in range(len(row))),
                      key=lambda p: s.box(*p)[3] - s.box(*p)[1])
    s.click(row, column)
    s.replace("บน")
    s.key(Qt.Key.Key_Return, SHIFT)
    assert s.place == (row, column)
    s.type("ล่าง")
    s.key(Qt.Key.Key_Return, CTRL)
    assert s.text(row, column) == "บน ล่าง"
    top, bottom = (next(i for i in s.win.document.text_items(0) if i.text.strip() == t) for t in ("บน", "ล่าง"))
    assert bottom.origin[1] > top.origin[1] + 5


@case(326, KEYS, "ลบข้อความทั้งเซลล์ แล้วกด Enter", "เซลล์ว่าง ไม่มีเศษตัวอักษร และพิมพ์ใหม่ลงไปได้")
def test_emptied(sheet):
    s = sheet("zebra")
    s.click(1, 1)
    s.key(Qt.Key.Key_A, CTRL)
    s.key(Qt.Key.Key_Delete)
    s.key(Qt.Key.Key_Return)
    s.key(Qt.Key.Key_Escape)
    x0, y0, x1, y1 = (round(side * SCALE) for side in s.box(1, 1))
    inside = s.picture()[y0 + 6:y1 - 6, x0 + 6:x1 - 6]
    assert s.text(1, 1) == "" and int(inside.max()) - int(inside.min()) < 40 and abs(inside - inside[0, 0]).max() < 6
    s.click(1, 1)
    s.type("คืน")
    s.key(Qt.Key.Key_Return)
    assert s.text(1, 1) == "คืน"


@case(327, KEYS, "คัดลอกข้อความสองบรรทัดที่มี Tab จาก Excel แล้ววางในเซลล์", "ข้อความอยู่ในเซลล์นั้นทั้งหมด ไม่ล้นไปเซลล์อื่น")
def test_paste(sheet):
    s = sheet("grid")
    before = s.picture()
    s.click(1, 1)
    s.key(Qt.Key.Key_A, CTRL)
    QApplication.clipboard().setText("ก\tข\r\nค\tง")
    s.key(Qt.Key.Key_V, CTRL)
    s.key(Qt.Key.Key_Return, CTRL)
    assert "".join(s.text(1, 1).split()) == "กขคง" and changed_outside(before, s.picture(), s.box(1, 1)) == 0


KINDS_WITH_FILL = ("zebra", "zebra_border", "dotted", "dashed", "thick_double", "white_lines", "hairline", "separate", "colours")


@case(328, LOOKS, "พิมพ์ข้อความยาวที่มีสระและวรรณยุกต์ซ้อน ในตาราง 9 แบบ", "เส้นขอบ สีพื้น และเซลล์ข้าง ๆ เหมือนเดิมทุกจุดภาพ")
def test_nothing_else_changes(sheet):
    for name in KINDS_WITH_FILL:
        s = sheet(name)
        before = s.picture()
        s.click(1, 1)
        s.replace("น้ำใจผู้ใหญ่ที่ปั๊มน้ำมัน ก้ำกึ่ง และอุปกรณ์อื่นๆ")
        s.key(Qt.Key.Key_Return, CTRL)
        assert s.win.document.dirty, name
        assert changed_outside(before, s.picture(), s.box(1, 1)) == 0, name


@case(329, LOOKS, "เปิดเซลล์ที่มีสีพื้นต่างกัน", "กล่องที่พิมพ์มีสีเดียวกับเซลล์")
def test_box_colour(sheet):
    s = sheet("colours")
    shown = s.picture()
    for row, cells in enumerate(s.rows):
        for column in range(len(cells)):
            if (row, column) == (1, 0):
                continue  # shaded from one colour to another
            x0, y0, _, _ = s.box(row, column)
            s.click(row, column)
            there = shown[round((y0 + 1.5) * SCALE), round((x0 + 1.5) * SCALE)]
            assert s.win.view.editor.background.getRgb()[:3] == pytest.approx(tuple(there), abs=4), (row, column)


@case(330, LOOKS, "พิมพ์ในเซลล์ที่ชิดขวา กึ่งกลาง และชิดล่าง", "ข้อความใหม่ชิดด้านเดิม")
def test_alignment(sheet):
    s = sheet("aligned")
    for row, cells in enumerate(s.rows):
        for column in range(len(cells)):
            was = own(s, row, column)
            s.click(row, column)
            s.replace("ที่ 7")
            s.key(Qt.Key.Key_Return, CTRL)
            new, side = own(s, row, column), cells[column]["box"]
            sides = [abs(new[0] - was[0]), abs(new[0] + new[2] - was[0] - was[2]) / 2, abs(new[2] - was[2])]
            free = was[0] - side[0], side[2] - was[2]
            wanted = 1 if abs(free[0] - free[1]) < 2 else 0 if free[0] < free[1] else 2
            assert sides[wanted] < 1.5, (row, column, was, new)


def own(s, row, column):
    x0, y0, x1, y1 = s.box(row, column)
    return next(i.bbox for i in s.win.document.text_items(0) if x0 < (i.bbox[0] + i.bbox[2]) / 2 < x1 and y0 < i.origin[1] < y1 + 1)


@case(331, LOOKS, "พิมพ์ในเซลล์ บันทึกเป็นไฟล์ใหม่ แล้วเปิดด้วยตัวอ่านของ Chrome", "ข้อความใหม่อยู่ครบ ข้อความเก่าไม่เหลือในไฟล์")
def test_saved(sheet, tmp_path):
    s = sheet("grid")
    was = s.text(1, 1)
    s.click(1, 1)
    s.replace("ผู้ใหญ่ใจดี")
    s.key(Qt.Key.Key_Return, CTRL)
    s.win.document.save(tmp_path / "new.pdf")
    file = pypdfium2.PdfDocument(tmp_path / "new.pdf")
    text = file[0].get_textpage().get_text_range()
    file.close()
    assert "ผู้ใหญ่ใจดี" in text and was not in text


@case(332, LOOKS, "กดบันทึกไฟล์ทั้งที่ยังพิมพ์ค้างอยู่ในเซลล์", "ข้อความที่พิมพ์ค้างอยู่ในไฟล์ที่บันทึก")
def test_save_while_typing(sheet, tmp_path, cat):
    s = sheet("grid")
    s.win.document.save(tmp_path / "own.pdf")
    s.win.load(str(tmp_path / "own.pdf"))
    s.win.a_select.trigger()
    s.click(1, 1)
    s.replace("ค้างไว้")
    s.win.save()
    assert read(Document(cat, tmp_path / "own.pdf"), s.box(1, 1)) == "ค้างไว้"


@case(333, KINDS, "คลิกทุกเซลล์ของตาราง 17 แบบที่ Chrome พิมพ์ออกมา", "เคอร์เซอร์อยู่ในเซลล์ที่คลิก และข้อความในกล่องตรงกับที่เห็น")
def test_every_cell(sheet):
    wrong = []
    for name in ("grid", "zebra", "zebra_border", "dotted", "dashed", "thick_double", "white_lines", "hairline", "separate",
                 "merged", "empty", "wrapped", "aligned", "colours", "two_tables", "narrow"):
        for table in range(len(TRUTH[name])):
            s = sheet(name, table)
            for row, cells in enumerate(s.rows):
                for column, cell in enumerate(cells):
                    s.click(row, column)
                    shown = "".join(r.text for runs in s.win.view.editor.content() for r in runs) if s.win.view.editor else None
                    if s.place != (row, column) or "".join(shown.split()) != "".join(cell["text"].split()):
                        wrong.append((name, row, column, cell["text"], shown))
    assert not wrong, wrong[:5]


@case(334, KINDS, "กด Tab และ Enter ในตารางที่มีเซลล์ผสาน", "Tab นับเซลล์ผสานครั้งเดียว Enter ไปเซลล์ที่อยู่ใต้ต้นเซลล์เดิม")
def test_merged(sheet):
    s = sheet("merged")
    boxes = [cell["box"] for row in s.rows for cell in row]
    s.click(0, 0)
    seen = []
    while s.place and len(seen) < 40:
        seen.append(s.place)
        s.key(Qt.Key.Key_Tab)
    assert len(seen) == len(set(seen)) == len(boxes)
    s.click(0, 0)
    s.key(Qt.Key.Key_Return)
    under = s.box(*s.place)
    assert abs(under[0] - s.box(0, 0)[0]) < 3 and abs(under[1] - s.box(0, 0)[3]) < 3


@case(335, KINDS, "พิมพ์ในตารางของหน้าที่หมุน 90 และ 270 องศา", "Tab ไปตามแนวที่อ่าน และข้อความใหม่หันทางเดียวกับข้อความเดิม")
def test_turned(sheet):
    for name in ("grid_turned_90", "grid_turned_270"):
        s = sheet(name)
        direction = next(i.direction for i in s.win.document.text_items(0) if i.text.strip() == s.text(1, 1))
        s.click(1, 1)
        s.replace("ใหม่")
        s.key(Qt.Key.Key_Tab)
        assert s.place == (1, 2), name
        s.key(Qt.Key.Key_Return)
        assert s.place == (2, 2) and s.text(1, 1) == "ใหม่", name
        assert next(i.direction for i in s.win.document.text_items(0) if i.text.strip() == "ใหม่") == pytest.approx(direction, abs=0.02)


@case(336, KINDS, "คลิกข้อความในกรอบเดี่ยว ข้อความขีดเส้นใต้ แผนภูมิแท่ง และตารางที่ไม่มีเส้น", "ไม่ถือเป็นเซลล์ คลิกแล้วเลือกคำเหมือนเดิม")
def test_no_tables(sheet):
    for name in ("one_cell", "underlines", "no_lines", "only_rows", "bar_chart"):
        s = sheet(name)
        text = max(s.win.document.text_items(0, Unit.WORD), key=lambda i: i.bbox[1] < 160 and len(i.text.strip()))
        s.click_at((text.bbox[0] + text.bbox[2]) / 2, (text.bbox[1] + text.bbox[3]) / 2)
        assert not s.win.view.editor and s.win.view.selection, name


@case(337, KINDS, "พิมพ์ในตารางที่ส่งออกจาก Excel และ Word", "คลิก พิมพ์ Enter และ Tab ใช้ได้ เส้นและสีเหมือนเดิม")
def test_office(sheet):
    for path in sorted(TABLES.glob("word_*.pdf")) + [TABLES / "excel.pdf"]:
        s = sheet(path.stem)
        table = s.win.document.tables_on(0)[0]
        order = table.in_order()
        assert len(order) == 30, path.stem
        before, start = s.picture(), order[6]
        s.click_at((start.x0 + start.x1) / 2, (start.y0 + start.y1) / 2)
        s.replace("ผู้ใหญ่")
        s.key(Qt.Key.Key_Return)
        assert s.win.view.editor.text.cell == order[11], path.stem
        s.key(Qt.Key.Key_Tab)
        assert s.win.view.editor.text.cell == order[12], path.stem
        s.key(Qt.Key.Key_Escape)
        assert read(s.win.document, start) == "ผู้ใหญ่", path.stem
        around = start.x0 - 1, start.y0 - 2, start.x1 + 1, start.y1 + 2  # old vowels may have stood on the border
        assert changed_outside(before, s.picture(), around) == 0, path.stem


@case(338, KINDS, "พิมพ์ในตารางที่ซ้อนอยู่ในเซลล์ของอีกตาราง", "แก้เฉพาะเซลล์ชั้นใน ตารางชั้นนอกเหมือนเดิม")
def test_nested(sheet):
    s = sheet("nested")
    cells = s.win.document.cells(0)
    inner = [c for c in cells if any(c.lies_in(o) for o in cells)]
    assert inner
    before = s.picture()
    s.click_at((inner[0].x0 + inner[0].x1) / 2, (inner[0].y0 + inner[0].y1) / 2)
    assert s.win.view.editor.text.cell == inner[0]
    s.replace("ใน")
    s.key(Qt.Key.Key_Return, CTRL)
    assert read(s.win.document, inner[0]) == "ใน" and changed_outside(before, s.picture(), inner[0]) == 0


@case(339, KINDS, "พิมพ์ในตารางของหน้าที่สแกนเป็นรูป", "เซลล์เปิดได้ ข้อความใหม่แทนที่ตัวเดิม และเส้นตารางอยู่ครบ")
def test_scan(sheet, win, tmp_path):
    with pymupdf.open(TABLES / "grid.pdf") as source, pymupdf.open() as scan:
        page = scan.new_page(width=source[0].rect.width, height=source[0].rect.height)
        page.insert_image(page.rect, stream=source[0].get_pixmap(dpi=200).tobytes("jpg", jpg_quality=88))
        scan.save(tmp_path / "scan.pdf")
    s = sheet("grid")
    win.load(str(tmp_path / "scan.pdf"))
    win.a_select.trigger()
    wait(lambda: win.document.is_read(0), 90, "อ่านตัวอักษรในภาพไม่เสร็จใน 90 วินาที")
    before = s.picture()
    s.click(1, 2)
    assert s.place == (1, 2)
    s.replace("777")
    s.key(Qt.Key.Key_Return)
    assert s.place == (2, 2) and s.text(1, 2) == "777"
    x0, y0, x1, y1 = s.box(1, 2)
    after = s.picture()
    assert changed_outside(before, after, (x0 - 1, y0 - 1, x1 + 1, y1 + 1)) == 0
    for x in (x0 - 0.4, x1 + 0.4):
        column = after[round((y0 + 2) * SCALE):round((y1 - 2) * SCALE), round((x - 1) * SCALE):round((x + 1) * SCALE)]
        assert (column.max(2).min(1) < 170).all(), "เส้นตารางขาด"


@case(340, KINDS, "ลบคำว่า ลำดับ ในตารางที่ส่งออกจาก Word", "ไม่มีวงกลมหรือเศษสระอำค้างอยู่")
def test_no_ring_left(sheet):
    s = sheet("word_table_grid")
    found = next(i for i in s.win.document.text_items(0) if "ลำดับ" in i.text)
    s.click_at((found.bbox[0] + found.bbox[2]) / 2, found.origin[1] - 3)
    cell = s.win.view.editor.text.cell
    s.key(Qt.Key.Key_A, CTRL)
    s.key(Qt.Key.Key_Delete)
    s.key(Qt.Key.Key_Return, CTRL)
    x0, y0, x1, y1 = (round(side * SCALE) for side in cell)
    assert s.picture()[y0 + 3:y1 - 3, x0 + 3:x1 - 3].min() > 245


@case(341, KINDS, "พิมพ์ตัวอักษร 60 ตัวในเซลล์แคบ", "ข้อความครบทุกตัวและไม่ทับเซลล์ข้าง ๆ")
def test_long_in_narrow(sheet):
    s = sheet("narrow")
    before, text = s.picture(), "ค่าน้ำประปาและค่าไฟฟ้าส่วนกลางของอาคารผู้ป่วยนอกชั้นที่สอง"
    s.click(2, 1)
    s.replace(text)
    s.key(Qt.Key.Key_Return, CTRL)
    assert changed_outside(before, s.picture(), s.box(2, 1)) == 0
    assert "".join(s.text(2, 1).split()) == text


@pytest.fixture
def announce(win):
    def go(version="9.9.9", news=None):
        win.updater._offer(updates.Release(version, "https://github.com/x", "0" * 64, 1, news or {"th": "พิมพ์ในตารางได้"}))
        pump()
    return go


@case(342, NEWS, "มีเวอร์ชันใหม่ขณะเปิดเอกสาร", "แถบอยู่เหนือหน้าเอกสาร บอกเลขเวอร์ชันและสิ่งที่ใหม่ ไม่บังหน้า")
def test_band(win, announce):
    win.load(str(TABLES / "grid.pdf"))
    announce()
    bar = win.updater._bar
    assert bar.isVisible() and "9.9.9" in bar._title.text() and bar._news.text() == "พิมพ์ในตารางได้"
    band = bar.rect().translated(bar.mapTo(win, bar.rect().topLeft()))
    page = win.view.rect().translated(win.view.mapTo(win, win.view.rect().topLeft()))
    assert not band.intersects(page)


@case(343, NEWS, "กด ไว้ทีหลัง", "แถบหายไป เหลือปุ่มเล็กที่กดอัปเดตได้ และแถบไม่เด้งซ้ำของเวอร์ชันเดิม")
def test_later(win, announce):
    win.load(str(TABLES / "grid.pdf"))
    announce()
    win.updater._bar.later.click()
    pump()
    assert not win.updater._bar.isVisible() and win.updater._reminder.isVisible()
    announce()
    assert not win.updater._bar.isVisible() and "9.9.9" in win.updater._reminder.text()
    announce("9.9.10")
    assert win.updater._bar.isVisible()


@case(344, NEWS, "มีเวอร์ชันใหม่ขณะกำลังพิมพ์ในเซลล์", "แถบรอจนพิมพ์เสร็จ ข้อความที่พิมพ์ค้างไม่หาย")
def test_waits_for_typing(sheet, announce, monkeypatch):
    from pdfthai import updater
    monkeypatch.setattr(updater, "WAIT_FOR_TYPING", 100)
    s = sheet("grid")
    s.click(1, 1)
    s.replace("กำลังพิมพ์")
    announce()
    assert not s.win.updater._bar.isVisible() and s.place == (1, 1)
    s.key(Qt.Key.Key_Return, CTRL)
    wait(s.win.updater._bar.isVisible, 3)
    assert s.text(1, 1) == "กำลังพิมพ์"


@case(345, NEWS, "เปลี่ยนเมนูเป็นภาษาอังกฤษตอนแถบแสดงอยู่", "แถบยังอยู่และเป็นภาษาอังกฤษ")
def test_band_in_english(win, announce):
    announce(news={"th": "พิมพ์ในตารางได้", "en": "Type in tables"})
    try:
        win.change_language("en")
        pump()
        assert win.updater._bar.isVisible() and win.updater._bar._news.text() == "Type in tables"
    finally:
        win.change_language("th")


@case(346, KINDS, "ชี้เมาส์ที่ตารางในรูปถ่ายจากมือถือที่แปลงเป็น PDF (หน้าใหญ่ 3,024 x 4,032 จุด)", "โปรแกรมไม่ค้างเกิน 3 วินาที และเปิดเซลล์ได้")
def test_phone_photo(win, cat, tmp_path):
    import time
    zoom = 3024 / 595.92
    with pymupdf.open(TABLES / "grid.pdf") as source, pymupdf.open() as photo:
        dots = source[0].get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
        page = photo.new_page(width=dots.width, height=dots.height)
        page.insert_image(page.rect, stream=dots.tobytes("jpg"))
        photo.save(tmp_path / "photo.pdf")
    document = Document(cat, tmp_path / "photo.pdf")
    start = time.monotonic()
    cells = document.cells(0)
    seconds = time.monotonic() - start
    assert seconds < 3, f"โปรแกรมค้าง {seconds:.0f} วินาทีขณะหาตาราง"
    assert len(cells) == 30, f"พบ {len(cells)} จาก 30 เซลล์"


@case(347, KINDS, "ไฮไลต์ข้อความหลายบรรทัดด้วยโปรแกรมนี้ แล้วคลิกคำในนั้น", "ยังเลือกทีละคำได้ ไม่ถูกมองเป็นตาราง")
def test_highlighted(win, raw):
    def lines(page):
        for n in range(5):
            page.insert_text((72, 100 + 15 * n), "The quick brown fox jumps over the dog", fontsize=11)
    win.format_bar.show_unit(Unit.WORD)
    win.load(raw("h.pdf", lines))
    win.document.add_highlight({0: [(70, 89 + 15 * n, 290 - 20 * (n % 2), 104 + 15 * n) for n in range(5)]}, (1, 0.9, 0.2))
    win.a_select.trigger()
    pump()
    click(win, 100, 112)
    assert not win.view.editor and win.view.selection[1].text.strip() == "quick"


def coloured(rows, columns, width, height, size, text):
    """A table that has no lines, only cells of different colours."""
    colours = (.8, .9, 1), (1, 1, .8), (.9, 1, .9), (1, .9, .9)

    def draw(page):
        for row in range(rows):
            for column in range(columns):
                x, y = 40 + column * width, 60 + row * height
                page.draw_rect((x, y, x + width, y + height), color=None, fill=colours[(row + column) % 4])
        for row in range(rows):
            for column in range(columns):
                page.insert_text((42 + column * width, 60 + (row + 0.7) * height), text, fontsize=size)
    return draw


@case(348, KINDS, "คลิกคำในย่อหน้าที่โปรแกรมอื่นไฮไลต์ไว้ (สีเป็นส่วนหนึ่งของหน้า)", "เลือกทีละคำ ไม่เปิดทั้งบรรทัดเป็นเซลล์")
def test_highlighted_elsewhere(win, raw):
    lines = ("The quick brown fox jumps over", "the lazy dog and then runs", "back to the forest again to", "sleep")

    def draw(page):
        for n, line in enumerate(lines):
            end = 72 + pymupdf.get_text_length(line, fontsize=11)
            page.draw_rect((72, 100 + 14 * n, end, 114 + 14 * n), color=None, fill=(1, 1, 0))
            page.insert_text((72, 111 + 14 * n), line, fontsize=11)
    win.format_bar.show_unit(Unit.WORD)
    win.load(raw("h.pdf", draw))
    win.a_select.trigger()
    pump()
    for x, y, wanted in ((100, 107, "quick"), (82, 121, "the"), (80, 149, "sleep")):
        click(win, x, y)
        assert not win.view.editor and win.view.selection[1].text.strip() == wanted
        QTest.qWait(QApplication.doubleClickInterval() + 20)


@case(349, KINDS, "พิมพ์ข้อความยาวจนเต็มช่องในตารางที่มีแต่สีพื้น แล้วคลิกช่องเดิมอีกครั้ง", "ยังเป็นเซลล์ แก้ต่อได้ และเซลล์อื่นอยู่ครบ")
def test_filled_coloured_cell(win, raw):
    win.load(raw("c.pdf", coloured(8, 4, 90, 20, 9, "ab")))
    win.a_select.trigger()
    pump()
    for text in ("WWWWWWWWWWWWWWWWWWWWWWWW", "ค่าน้ำประปาและค่าไฟฟ้าส่วนกลางของอาคาร", "สั้น"):
        click(win, 175, 110)
        assert win.view.editor, f"เปิดเซลล์ไม่ได้ก่อนพิมพ์ {text}"
        QTest.keyClick(win.focusWidget(), Qt.Key.Key_A, CTRL)
        win.view.editor.insert_plain(text)
        QTest.keyClick(win.focusWidget(), Qt.Key.Key_Return, CTRL)
        assert len(win.document.cells(0)) == 32, text
        QTest.qWait(QApplication.doubleClickInterval() + 20)


@case(350, KINDS, "พิมพ์ข้อความ 60 ตัวในเซลล์แคบ แล้วดูแถบสถานะ", "บอกว่าข้อความยาวเกินช่องจึงตัวเล็กลงมาก ข้อความสั้นไม่ขึ้นคำเตือน")
def test_tells_of_tiny_text(sheet):
    s = sheet("narrow")
    s.click(2, 1)
    s.replace("ค่าน้ำประปาและค่าไฟฟ้าส่วนกลางของอาคารผู้ป่วยนอกชั้นที่สอง")
    s.key(Qt.Key.Key_Return, CTRL)
    assert "ยาวเกินช่อง" in s.win.statusBar().currentMessage()
    s.click(3, 1)
    s.replace("7")
    s.key(Qt.Key.Key_Return, CTRL)
    assert "ยาวเกินช่อง" not in s.win.statusBar().currentMessage()


@case(351, KINDS, "กด Enter ในตารางสี 1,240 เซลล์ในหน้าเดียว (ตารางเวร 40 คน 31 วัน)", "ไปเซลล์ถัดไปได้ใน 2.5 วินาที")
def test_large_coloured_table(win, raw):
    import time
    win.load(raw("c.pdf", coloured(40, 31, 16, 18, 5, "8")))
    win.a_select.trigger()
    pump()
    click(win, 49, 70)
    assert win.view.editor
    win.view.editor.insert_plain("5")
    start = time.monotonic()
    QTest.keyClick(win.focusWidget(), Qt.Key.Key_Return)
    seconds = time.monotonic() - start
    assert win.view.editor and seconds < 2.5, f"รอ {seconds:.1f} วินาทีต่อการกด Enter หนึ่งครั้ง"
