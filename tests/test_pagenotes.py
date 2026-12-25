"""Text in form fields and in text boxes from other programs can be edited like any other text."""
import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pdfthai import app as ui
from pdfthai.contentfilter import differs_outside
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run
from test_ui import close_unasked, qt  # noqa: F401

THAI = "ผู้จัดการฝ่ายจัดซื้อ"
BOX = pymupdf.Rect(100, 200, 340, 230)


def look(pdf, words):
    """A drawing with words, as other programs store it for a field or a text box. Answers its xref."""
    paper = Document(Catalogue())
    paper.doc.new_page(width=240, height=30)
    paper.doc.delete_page(0)
    for n, line in enumerate(words):
        paper.set_text(0, None, [[Run(line, "Sarabun", 11, (0, 0, 0.8))]], (4, 12 + 14 * n))
    spare = pdf.new_page()
    outer = spare.show_pdf_page(pymupdf.Rect(0, 0, 240, 30), paper.doc, 0)
    inner = [x[0] for x in spare.get_xobjects() if x[0] != outer]
    pdf.delete_page(spare.number)
    return inner[0] if inner else outer


def with_note(pdf, words=(THAI,)):
    drawing = look(pdf, words)
    page = pdf[0]
    note = page.add_freetext_annot(BOX, "x")
    pdf.xref_set_key(note.xref, "AP", f"<</N {drawing} 0 R>>")


def with_field(pdf, words=(THAI,)):
    drawing = look(pdf, words)
    page = pdf[0]
    field = pymupdf.Widget()
    field.field_name, field.field_type, field.rect, field.field_value = "name", pymupdf.PDF_WIDGET_TYPE_TEXT, BOX, "x"
    page.add_widget(field)
    xref = next(found.xref for found in page.widgets())
    pdf.xref_set_key(xref, "AP", f"<</N {drawing} 0 R>>")


@pytest.fixture(params=[0, 90, 180, 270])
def make(request, tmp_path, qt):  # noqa: F811
    def made(add, **options):
        pdf = pymupdf.open()
        page = pdf.new_page()
        page.insert_text((100, 180), "Above")
        page.draw_rect(BOX, color=(1, 0, 0))
        add(pdf, **options)
        pdf[0].set_rotation(request.param)
        path = tmp_path / "form.pdf"
        pdf.save(path)
        return Document(Catalogue(), path)
    return made


def words_on(document):
    return [item.text for item in document.text_items(0)]


@pytest.mark.parametrize("add", (with_note, with_field))
def test_text_is_found_and_changed(make, add):
    document = make(add)
    before = document.render(0, 1.0)
    item = next(item for item in document.text_items(0) if item.text == THAI)
    assert item.note and item.lines[0][0].color[2] > 0.7
    document.set_text(0, item, [[Run("ฝ่ายบัญชี", "Sarabun", 11)]], item.origin, item.direction)
    assert sorted(words_on(document)) == ["Above", "ฝ่ายบัญชี"] and not document.take_warning()
    assert not differs_outside(before, document.render(0, 1.0), (98, 198, 342, 232), 0)
    page = document.doc[0]
    assert not list(page.annots()) and not list(page.widgets())
    document.undo()
    assert THAI in words_on(document) and document.render(0, 1.0) == before


@pytest.mark.parametrize("add", (with_note, with_field))
def test_the_other_lines_stay(make, add):
    document = make(add, words=("บรรทัดแรก", "บรรทัดที่สอง"))
    first = next(item for item in document.text_items(0) if item.text == "บรรทัดแรก")
    document.delete_text(0, first)
    assert sorted(words_on(document)) == ["Above", "บรรทัดที่สอง"]


def test_moving_leaves_nothing_behind(make):
    document = make(with_note)
    before = document.render(0, 1.0)
    item = next(item for item in document.text_items(0) if item.note)
    document.set_text(0, item, item.paragraphs, (100, 500), item.direction)
    assert [i.origin for i in document.text_items(0) if i.text == THAI] == [pytest.approx((100, 500), abs=0.1)]
    assert differs_outside(before, document.render(0, 1.0), (0, 0, 0, 0), 20)


def test_hidden_notes_are_left_alone(make):
    document = make(with_note)
    page = document.doc[0]
    note = next(page.annots())
    note.set_flags(pymupdf.PDF_ANNOT_IS_HIDDEN)
    document.forget_text()
    assert words_on(document) == ["Above"]


def test_clicking_twice_opens_the_text_box(qt, tmp_path):  # noqa: F811
    pdf = pymupdf.open()
    pdf.new_page()
    with_note(pdf)
    pdf.save(tmp_path / "note.pdf")
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    window.show()
    window.load(str(tmp_path / "note.pdf"))
    window.a_select.trigger()
    view = window.view
    spot = view.mapFromScene(view.pages[0].mapToScene(130, 208))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=spot)
    assert view.selection and not view.editor and "ช่องแบบฟอร์ม" in window._note(*window._style_in_hand())
    QTest.qWait(qt.doubleClickInterval() + 50)
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=spot)
    assert view.editor and view.editor.item.text == THAI
    view.cancel()
    close_unasked(window)
