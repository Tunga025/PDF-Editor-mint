"""What must stay on the page while something else is taken off it."""
import pymupdf
import pytest

from pdfthai import contentfilter
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run

CAT = Catalogue()
RED = "ff0000"


def red_dots(document):
    _, _, _, data = document.render(0, 1.0)
    return sum(r > 200 and g < 60 and b < 60 for r, g, b in zip(data[::3], data[1::3], data[2::3]))


def edited(document):
    line = next(i for i in document.text_items(0) if "Edit me" in i.text)
    document.set_text(0, line, [[Run("แก้แล้ว")]], (60, 100))
    return document


def drawing(palette, bits=1, sample=b"@"):
    return (b"\nq 200 0 0 20 60 600 cm\nBI /W 1 /H 1 /BPC %d /CS %s ID\n" % (bits, palette)) + sample + b"\nEI\nQ\n"


@pytest.mark.parametrize("palette", [
    f"[/I/RGB 1<{RED}{RED}>]".encode(), f"[ /Indexed /DeviceRGB 1 <{RED} {RED}> ]".encode(),
    rb"[/I/RGB 1(\377\000\000\377\000\000)]", b"[/I/RGB 1(\xff\\000\x00\xff\x00\x00)]"])
@pytest.mark.parametrize("in_form", [False, True])
def test_inline_picture_keeps_its_palette(tmp_path, palette, in_form):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((60, 100), "Edit me")
    last = page.get_contents()[-1]
    stream = drawing(palette)
    if in_form:
        form = pdf.get_new_xref()
        pdf.update_object(form, "<</Type/XObject/Subtype/Form/BBox[0 0 600 850]/Resources<<>>>>")
        pdf.update_stream(form, stream, new=True)
        resources = int(pdf.xref_get_key(page.xref, "Resources")[1].split()[0])
        pdf.xref_set_key(resources, "XObject", f"<</Drawing {form} 0 R>>")
        stream = b"\n/Drawing Do\n"
    pdf.update_stream(last, pdf.xref_stream(last) + stream)
    pdf.save(tmp_path / "a.pdf")
    document = Document(CAT, tmp_path / "a.pdf")
    before = red_dots(document)
    assert before > 3000
    assert red_dots(edited(document)) == before and document.take_warning() is None
    document.save(tmp_path / "b.pdf")
    assert red_dots(Document(CAT, tmp_path / "b.pdf")) == before


@pytest.mark.parametrize("action", ["edit", "add"])
def test_annotations_inside_the_page_object_stay(tmp_path, action):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((60, 100), "Edit me")
    pdf.xref_set_key(page.xref, "Annots", "[<</Type/Annot/Subtype/Highlight/F 4/C[1 0 0]/Rect[60 500 260 520]"
                                          "/QuadPoints[60 520 260 520 60 500 260 500]>>]")
    pdf.save(tmp_path / "a.pdf")
    document = Document(CAT, tmp_path / "a.pdf")
    before = red_dots(document)
    assert before > 3000 and not document.dirty
    if action == "edit":
        edited(document)
    else:
        document.set_text(0, None, [[Run("เพิ่ม")]], (60, 140))
    assert red_dots(document) == before
    document.undo()
    assert red_dots(document) == before


@pytest.mark.parametrize("color", [(255, 255, 0), (0, 255, 255), (255, 0, 255)])
def test_check_sees_every_colour(color):
    white = 40, 40, 120, b"\xff" * 4800
    changed = 40, 40, 120, bytes(color) * 1600
    assert contentfilter.differs_outside(white, changed, (0, 0, 0, 0))
    assert not contentfilter.differs_outside(white, changed, (0, 0, 40, 40))
