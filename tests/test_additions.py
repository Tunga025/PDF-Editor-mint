"""Shapes, sticky notes, links, form fields, underlines, and moving the lines of a paragraph."""
import pymupdf
import pytest

from pdfthai import forms, paragraphs, shapes
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.paragraphs import Align
from pdfthai.shapes import Kind, Shape
from pdfthai.textitem import Unit
from pdfthai.writer import Run

THAI = "นางสาวกุ้ง ตั้งใจดี"
RED = (1.0, 0.0, 0.0)


@pytest.fixture(scope="module")
def cat():
    return Catalogue()


@pytest.fixture
def doc(cat):
    return Document(cat)


def saved(doc, tmp_path):
    doc.save(tmp_path / "saved.pdf")
    return Document(doc.cat, tmp_path / "saved.pdf")


def write(doc, text, y, x=80.0, **look):
    doc.set_text(0, None, [[Run(text, size=14, **look)]], (x, y))


def dark(doc, box):
    """How much of a box is not white."""
    dots = doc.render(0, 2.0, box)[3]
    return sum(1 for dot in dots if dot < 128)


@pytest.mark.parametrize("kind", Kind)
def test_shapes_are_kept_moved_and_removed(doc, tmp_path, kind):
    doc.additions.add_shape(0, Shape(kind, (100, 100), (220, 180), RED, 3))
    again = saved(doc, tmp_path)
    shape = again.additions.shapes(0)[0]
    assert shape.kind == kind and shape.color == RED and shape.width == 3
    assert shape.start == pytest.approx((100, 100), abs=0.1) and shape.end == pytest.approx((220, 180), abs=0.1)
    again.additions.move_shape(0, shape, (50, 200))
    moved = again.additions.shapes(0)
    assert len(moved) == 1 and moved[0].start == pytest.approx((150, 300), abs=0.1)
    again.additions.remove_shape(0, moved[0])
    assert not again.additions.shapes(0)
    again.undo()
    assert again.additions.shapes(0)


def test_a_shape_is_found_on_its_line():
    arrow = Shape(Kind.ARROW, (0, 0), (100, 100), RED, 2)
    assert arrow.holds(50, 52) and not arrow.holds(90, 10)


def test_shapes_of_other_programs_are_left_alone(doc):
    doc.doc[0].add_rect_annot(pymupdf.Rect(10, 10, 50, 50))
    assert not shapes.read(doc.doc[0])


def test_sticky_notes(doc, tmp_path):
    doc.additions.add_remark(0, (300, 200), "ตรวจยอดเงินอีกครั้ง")
    again = saved(doc, tmp_path)
    remark = again.additions.remarks(0)[0]
    assert remark.text == "ตรวจยอดเงินอีกครั้ง" and remark.holds(300, 200)
    again.additions.change_remark(0, remark, "ถูกต้องแล้ว")
    remark = again.additions.remarks(0)[0]
    assert remark.text == "ถูกต้องแล้ว"
    again.additions.remove_remark(0, remark)
    assert not again.additions.remarks(0)


def test_links_to_addresses_and_pages(doc, tmp_path):
    doc.insert_blank(1)
    doc.additions.add_link(0, (80, 80, 200, 100), "https://example.com")
    doc.additions.add_link(0, (80, 180, 200, 200), 1)
    again = saved(doc, tmp_path)
    assert [(page, uri) for _, page, uri in again.links(0)] == [(None, "https://example.com"), (1, None)]
    again.additions.remove_link(0, again.links(0)[0][0])
    assert [page for _, page, _ in again.links(0)] == [1]


def form(tmp_path, *fields):
    pdf = pymupdf.open()
    page = pdf.new_page()
    for number, (kind, extra) in enumerate(fields):
        widget = pymupdf.Widget()
        widget.field_type, widget.field_name = kind, f"field{number}"
        widget.rect = pymupdf.Rect(100, 100 + 60 * number, 300, 124 + 60 * number)
        for name, value in extra.items():
            setattr(widget, name, value)
        page.add_widget(widget)
    pdf.save(tmp_path / "form.pdf")
    return tmp_path / "form.pdf"


def test_thai_in_a_form_field(cat, tmp_path):
    doc = Document(cat, form(tmp_path, (pymupdf.PDF_WIDGET_TYPE_TEXT, {})))
    field = doc.additions.fields(0)[0]
    doc.additions.fill(0, field, THAI)
    again = saved(doc, tmp_path)
    assert again.additions.fields(0)[0].value == THAI
    assert again.page_count == 1
    assert dark(again, field.box) > 100
    assert THAI in again.page_text(0).text(0, len(again.page_text(0)))
    again.additions.fill(0, again.additions.fields(0)[0], "")
    assert dark(again, field.box) == 0


def test_long_words_stay_in_their_field(cat, tmp_path):
    doc = Document(cat, form(tmp_path, (pymupdf.PDF_WIDGET_TYPE_TEXT, {})))
    doc.additions.fill(0, doc.additions.fields(0)[0], THAI * 3)
    assert dark(doc, (302, 90, 590, 140)) == 0


def test_several_lines_in_a_field(cat, tmp_path):
    path = form(tmp_path, (pymupdf.PDF_WIDGET_TYPE_TEXT, {"field_flags": forms.MULTILINE, "rect": pymupdf.Rect(100, 100, 300, 200)}))
    doc = Document(cat, path)
    field = doc.additions.fields(0)[0]
    assert field.multiline
    doc.additions.fill(0, field, "บรรทัดแรก\nบรรทัดที่สอง")
    assert dark(doc, (100, 100, 300, 117)) and dark(doc, (100, 119, 300, 136))


def test_check_boxes_and_choices(cat, tmp_path):
    doc = Document(cat, form(tmp_path, (pymupdf.PDF_WIDGET_TYPE_CHECKBOX, {}),
                             (pymupdf.PDF_WIDGET_TYPE_COMBOBOX, {"choice_values": ["ชาย", "หญิง"]})))
    box, choice = doc.additions.fields(0)
    assert not box.checked and choice.options == ("ชาย", "หญิง")
    doc.additions.fill(0, box, True)
    doc.additions.fill(0, choice, "หญิง")
    box, choice = saved(doc, tmp_path).additions.fields(0)
    assert box.checked and choice.value == "หญิง"
    doc.additions.fill(0, doc.additions.fields(0)[0], False)
    assert not doc.additions.fields(0)[0].checked


def underlined(doc):
    return [run.text for item in doc.text_items(0) for line in item.lines for run in line if run.underline]


def test_underlined_words_are_read_again(doc, tmp_path):
    doc.set_text(0, None, [[Run("ก่อน "), Run("ขีดเส้นใต้", underline=True), Run(" หลัง")]], (80, 200))
    assert underlined(saved(doc, tmp_path)) == ["ขีดเส้นใต้"]


def test_the_line_goes_with_its_word(doc):
    doc.set_text(0, None, [[Run("price "), Run("eighteen", underline=True), Run(" baht")]], (80, 200))
    word = next(item for item in doc.text_items(0, Unit.WORD) if item.text == "eighteen")
    doc.delete_text(0, word)
    assert not underlined(doc)
    assert dark(doc, (118, 201, 190, 206)) == 0


def test_the_line_moves_when_a_word_before_it_grows(doc):
    doc.set_text(0, None, [[Run("a "), Run("total", underline=True)]], (80, 200))
    word = doc.text_items(0, Unit.WORD)[0]
    doc.set_text(0, word, [[Run("a much longer")]], word.origin)
    assert underlined(doc) == ["total"]


def paragraph(doc):
    for number, text in enumerate(("The first line of this paragraph is long", "the second line is a little bit shorter", "and this is the end")):
        write(doc, text, 200 + 20 * number)
    return doc.text_items(0, Unit.WORD)[0]


def lefts(doc):
    return [line.origin[0] for line in sorted(doc.text_items(0), key=lambda line: line.origin[1])]


def test_align_a_paragraph(doc):
    word = paragraph(doc)
    assert paragraphs.alignment(doc, 0, word) == Align.LEFT
    assert paragraphs.align(doc, 0, word, Align.CENTER)
    first, second, third = lefts(doc)
    assert first < second - 5 < third - 20
    assert paragraphs.alignment(doc, 0, doc.text_items(0, Unit.WORD)[0]) == Align.CENTER
    paragraphs.align(doc, 0, doc.text_items(0, Unit.WORD)[0], Align.LEFT)
    assert lefts(doc) == pytest.approx([80, 80, 80], abs=1.5)
    assert not paragraphs.align(doc, 0, doc.text_items(0, Unit.WORD)[0], Align.LEFT)


def test_line_spacing(doc):
    word = paragraph(doc)
    assert paragraphs.spacing(doc, 0, word) == 1.2
    paragraphs.space(doc, 0, word, 2.0)
    downs = sorted(line.origin[1] for line in doc.text_items(0))
    assert downs == pytest.approx([200, 200 + 33.6, 200 + 67.2], abs=0.6)
    assert paragraphs.spacing(doc, 0, doc.text_items(0, Unit.WORD)[0]) == 2.0
    doc.undo()
    assert sorted(line.origin[1] for line in doc.text_items(0))[1] == pytest.approx(220, abs=0.6)
