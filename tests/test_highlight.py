"""Highlighting text: colours, changing them, and taking highlights off again."""
import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

from pdfthai import mainwindow
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.settings import saved_highlight
from pdfthai.view import MARK, READ
from pdfthai.writer import Run
from test_ui import click, qt, spot, texts, win  # noqa: F401

YELLOW, GREEN = (1, 0.9, 0.3), (0.6, 0.9, 0.5)


@pytest.fixture
def document():
    d = Document(Catalogue())
    d.set_text(0, None, [[Run("ที่นี่มีน้ำใจ hello")]], (60, 100))
    d.set_text(0, None, [[Run("บรรทัดสอง")]], (60, 118))
    return d


def line_boxes(document, pno=0):
    text = document.page_text(pno)
    return text.rects(0, len(text))


def close_to(color, wanted):
    return all(abs(a - b) < 0.02 for a, b in zip(color, wanted))


def drag(w, start, end):
    port, button = w.view.viewport(), Qt.MouseButton.LeftButton
    a, b = spot(w, *start), spot(w, *end)
    QTest.mousePress(port, button, pos=a)
    for part in (0.3, 0.7, 1):
        QTest.mouseMove(port, a + (b - a) * part)
    QTest.mouseRelease(port, button, pos=b)


# -- the document ---------------------------------------------------------------


def test_add_keeps_text_and_saves_as_annotation(document, tmp_path):
    before = document.page_text(0).text(0, 99)
    document.add_highlight({0: line_boxes(document)[:1]}, YELLOW)
    assert document.page_text(0).text(0, 99) == before
    document.save(tmp_path / "a.pdf")
    page = pymupdf.open(tmp_path / "a.pdf")[0]
    note = next(page.annots())
    assert note.type[1] == "Highlight" and close_to(note.colors["stroke"], YELLOW)


def test_undo_and_redo(document):
    document.add_highlight({0: line_boxes(document)}, YELLOW)
    document.undo()
    assert document.highlights(0) == []
    document.redo()
    assert len(document.highlights(0)) == 1


def test_recolor_and_remove(document):
    document.add_highlight({0: line_boxes(document)[:1]}, YELLOW)
    document.recolor_highlight(0, document.highlights(0)[0], GREEN)
    assert close_to(document.highlights(0)[0].color, GREEN)
    document.remove_highlight(0, document.highlights(0)[0])
    assert document.highlights(0) == []


def test_new_color_replaces_the_old_one(document):
    first, second = line_boxes(document)
    document.add_highlight({0: [first, second]}, YELLOW)
    document.add_highlight({0: [first]}, GREEN)
    old, new = document.highlights(0)
    assert len(old.boxes) == 1 and close_to(old.color, YELLOW) and close_to(new.color, GREEN)


def test_clearing_the_middle_leaves_both_ends(document):
    x0, y0, x1, y1 = line_boxes(document)[0]
    document.add_highlight({0: [(x0, y0, x1, y1)]}, YELLOW)
    third = (x1 - x0) / 3
    document.clear_highlight({0: [(x0 + third, y0, x1 - third, y1)]})
    left, right = sorted(document.highlights(0)[0].boxes)
    assert left[2] == pytest.approx(x0 + third, abs=1) and right[0] == pytest.approx(x1 - third, abs=1)


@pytest.mark.parametrize("rotation", (90, 180, 270))
def test_rotated_page(document, rotation):
    document.doc[0].set_rotation(rotation)
    document._cache.clear()
    box = line_boxes(document)[0]
    document.add_highlight({0: [box]}, YELLOW)
    assert document.highlights(0)[0].boxes[0] == pytest.approx(box, abs=1)
    assert document.doc[0].rotation == rotation


@pytest.mark.parametrize("color, seen", (((0.5,), (0.5, 0.5, 0.5)), ((0, 0, 1, 0), (1, 1, 0)), ((1, 0.5, 0), (1, 0.5, 0))))
def test_highlights_of_other_programs(document, color, seen):
    note = document.doc[0].add_highlight_annot(pymupdf.Rect(60, 90, 120, 110))
    document.doc.xref_set_key(note.xref, "C", "[" + " ".join(map(str, color)) + "]")
    document.doc.xref_set_key(note.xref, "AP", "null")
    found = document.highlights(0)[0]
    assert close_to(found.color, seen)
    document.remove_highlight(0, found)
    assert document.highlights(0) == []


def test_highlight_without_corners(document):
    note = document.doc[0].add_highlight_annot(pymupdf.Rect(60, 90, 120, 110))
    document.doc.xref_set_key(note.xref, "QuadPoints", "null")
    assert document.highlights(0)[0].holds(90, 100)


def test_note_on_a_highlight_survives_cutting(document):
    x0, y0, x1, y1 = line_boxes(document)[0]
    page = document.doc[0]
    note = page.add_highlight_annot(pymupdf.Rect(x0, y0, x1, y1))
    note.set_info(content="ตรวจแล้ว", title="สมชาย")
    note.update()
    document.clear_highlight({0: [(x0, y0, x0 + 20, y1)]})
    page = document.doc[0]
    left = next(page.annots())
    assert left.info["content"] == "ตรวจแล้ว" and left.info["title"] == "สมชาย"


def test_editing_a_line_keeps_the_highlight(document):
    document.add_highlight({0: line_boxes(document)[:1]}, YELLOW)
    second = next(i for i in document.text_items(0) if i.text == "บรรทัดสอง")
    document.set_text(0, second, [[Run("แก้แล้ว")]], second.origin)
    assert len(document.highlights(0)) == 1


# -- the window -----------------------------------------------------------------


@pytest.fixture
def marking(win):  # noqa: F811
    win.a_highlight.trigger()
    assert win.view.mode == MARK
    assert win.highlight_bar.isVisible() and not win.format_bar.isVisible()
    return win


def test_drag_over_text_highlights_it(marking):
    marking.highlight_bar.colors["#9fee8c"].trigger()
    drag(marking, (62, 95), (200, 95))
    found = marking.document.highlights(0)
    assert len(found) == 1 and close_to(found[0].color, QColor("#9fee8c").getRgbF()[:3])
    assert not marking.view.chosen and texts(marking) == ["ที่นี่มีน้ำ", "บรรทัดสอง"]
    marking.a_undo.trigger()
    assert marking.document.highlights(0) == []


def test_double_click_highlights_a_word(marking):
    click(marking, 70, 95)
    QTest.mouseDClick(marking.view.viewport(), Qt.MouseButton.LeftButton, pos=spot(marking, 70, 95))
    assert len(marking.document.highlights(0)) == 1


def test_click_changes_the_color_then_removes(marking):
    drag(marking, (62, 95), (200, 95))
    marking.highlight_bar.colors["#ffb3da"].trigger()
    click(marking, 70, 95)
    assert close_to(marking.document.highlights(0)[0].color, QColor("#ffb3da").getRgbF()[:3])
    marking.highlight_bar.remover.trigger()
    click(marking, 70, 95)
    assert marking.document.highlights(0) == []


def test_removing_where_there_is_none_changes_nothing(marking):
    marking.highlight_bar.remover.trigger()
    stamp = marking.document._stamp
    click(marking, 70, 95)
    drag(marking, (62, 95), (200, 95))
    assert marking.document._stamp == stamp


def test_drag_from_a_margin_reaches_the_text(marking):
    drag(marking, (20, 95), (200, 155))
    assert len(marking.document.highlights(0)[0].boxes) == 2


def test_box_on_a_scan(marking, tmp_path, qt):  # noqa: F811
    picture = QImage(600, 800, QImage.Format.Format_RGB32)
    picture.fill(QColor("white"))
    picture.save(str(tmp_path / "scan.png"))
    marking.load(str(tmp_path / "scan.png"))
    marking.a_highlight.trigger()
    qt.processEvents()
    drag(marking, (100, 100), (200, 140))
    assert marking.document.highlights(0)[0].boxes[0] == pytest.approx((100, 100, 200, 140), abs=2)
    marking.document._saved = marking.document._stamp


def test_right_click_menu(win, monkeypatch):  # noqa: F811
    shown = []

    class Menu(QMenu):
        def exec(self, *_):
            shown.append({a.text(): a for a in self.actions()})
    monkeypatch.setattr(mainwindow, "QMenu", Menu)
    win.a_read.trigger()
    assert win.view.mode == READ
    text = win.document.page_text(0)
    win.view.choose((0, 0), (0, len(text)))
    win._view_menu(spot(win, 70, 95))
    shown[-1]["ไฮไลต์ข้อความที่เลือก"].trigger()
    assert win.document.highlights(0)
    win._view_menu(spot(win, 70, 95))
    shown[-1]["ยกเลิกไฮไลต์"].trigger()
    assert win.document.highlights(0) == []
    win._view_menu(spot(win, 70, 95))
    assert "ยกเลิกไฮไลต์" not in shown[-1]


def test_color_is_remembered(marking):
    marking.highlight_bar.colors["#9adcff"].trigger()
    assert saved_highlight("#ffe94d").name() == "#9adcff"
    marking.highlight_bar.colors["#ffe94d"].trigger()


def test_own_color(marking, monkeypatch):
    from pdfthai import highlightbar
    monkeypatch.setattr(highlightbar.QColorDialog, "getColor", lambda *_: QColor("#123456"))
    marking.highlight_bar.other.trigger()
    assert marking.view.mark_color.name() == "#123456"
    monkeypatch.setattr(highlightbar.QColorDialog, "getColor", lambda *_: QColor())
    marking.highlight_bar.other.trigger()
    assert marking.view.mark_color.name() == "#123456"
    marking.highlight_bar.colors["#ffe94d"].trigger()


def test_erasing_a_part_of_a_line_takes_only_that_part_of_the_highlight(document):
    x0, y0, x1, y1 = line_boxes(document)[0]
    document.add_highlight({0: [(x0, y0, x1, y1)]}, YELLOW)
    middle = (y0 + y1) / 2
    document.erase_area(0, (x0 - 2, y0 - 2, x0 + 20, middle))
    left = document.highlights(0)[0]
    assert not left.holds(x0 + 10, y0 + 1)
    assert left.holds(x0 + 10, y1 - 1) and left.holds(x1 - 5, y0 + 1)
