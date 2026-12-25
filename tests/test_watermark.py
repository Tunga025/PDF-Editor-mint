"""Watermarks: found, removed exactly, and never mistaken for the body."""
import pymupdf
import pytest

from pdfthai import watermark
from pdfthai.document import Document, NotAllowed
from pdfthai.fonts import Catalogue
from pdfthai.scans import is_scan

CAT = Catalogue()


def pdf(tmp_path, *draws, pages=3, rotate=0, after=None):
    d = pymupdf.open()
    for n in range(pages):
        p = d.new_page(width=595, height=842)
        for i in range(28):
            p.insert_text((60, 90 + 25 * i), f"Line {i} of page {n} runs across the whole width of this page here", fontsize=14)
        p.insert_image((60, 20, 110, 60), pixmap=picture(alpha=False, shade=n * 40))  # a logo
        p.draw_rect((400, 780, 500, 800), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
        for draw in draws:
            draw(d, p)
        if rotate:
            p.set_rotation(rotate)
    if after:
        after(d)
    d.save(tmp_path / "w.pdf")
    return Document(CAT, tmp_path / "w.pdf")


def picture(alpha=True, shade=120):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60), alpha)
    pix.set_rect(pix.irect, (shade, 60, 60, 80) if alpha else (shade, 60, 60))
    return pix


def slanted(text="CONFIDENTIAL", color=(0.8, 0.8, 0.8)):
    def draw(d, p):
        p.insert_text((130, 600), text, fontsize=60, color=color, morph=(pymupdf.Point(130, 600), pymupdf.Matrix(45)))
    return draw


def flat(d, p):
    p.insert_text((80, 420), "SAMPLE", fontsize=90, color=(0, 0, 0.8), fill_opacity=0.2)


def seal(d, p):
    p.insert_image((150, 270, 450, 570), pixmap=picture())


def shape(d, p):
    s = p.new_shape()
    for i in range(4):
        s.draw_circle((180 + 80 * i, 300 + 80 * i), 40)
        s.draw_circle((180 + 80 * i, 300 + 80 * i), 20)
    s.finish(fill=(0.75, 0.75, 0.75), color=None, even_odd=True)
    s.commit()


def note(d, p):
    d.xref_set_key(p.add_stamp_annot((150, 300, 450, 400)).xref, "Subtype", "/Watermark")


def named(properties=b"/Artifact <</Type /Pagination /Subtype /Watermark>>"):
    def draw(d, p):
        was = len(p.get_contents())
        p.insert_text((100, 500), "NAMED (x) MARK", fontsize=12)
        xref = p.get_contents()[was]
        d.update_stream(xref, properties + b" BDC " + d.xref_stream(xref) + b" EMC\n")
    return draw


def layer(d):
    group = d.add_ocg("ลายน้ำ")
    for p in d:
        owner = int(d.xref_get_key(p.xref, "Resources")[1].split()[0])
        d.xref_set_key(owner, "Properties", f"<</MC7 {group} 0 R>>")


def look(d, p=0):
    return d.doc[p].get_pixmap(dpi=60).samples


CASES = [(slanted(), None), (slanted("ห้ามเผยแพร่ COPY"), None), (flat, None), (seal, None), (shape, None), (note, None),
         (named(), None), (named(b"/OC /MC7"), layer)]


@pytest.mark.parametrize("rotate", (0, 90))
@pytest.mark.parametrize("case", range(len(CASES)))
def test_removed_exactly(tmp_path, case, rotate):
    draw, after = CASES[case]
    clean = [look(pdf(tmp_path, rotate=rotate), n) for n in range(3)]
    d = pdf(tmp_path, draw, rotate=rotate, after=after)
    body = [[i.text for i in d.text_items(n) if i.text.startswith("Line")] for n in range(3)]
    assert look(d) != clean[0]
    marks = watermark.find(d)
    assert len(marks) == 1 and marks[0].sure and list(marks[0].places) == [0, 1, 2]
    marked = [look(d, n) for n in range(3)]
    d.remove_watermarks(marks, [1])
    assert look(d, 1) == clean[1] and look(d, 0) == marked[0] and look(d, 2) == marked[2]
    d.undo()
    assert look(d, 1) == marked[1]
    d.remove_watermarks(watermark.find(d), range(3))
    assert [look(d, n) for n in range(3)] == clean
    assert [[i.text for i in d.text_items(n)] for n in range(3)] == body
    d.save(tmp_path / "out.pdf")
    assert not watermark.find(Document(CAT, tmp_path / "out.pdf"))


def test_two_kinds_at_once_on_a_single_page(tmp_path):
    d = pdf(tmp_path, slanted(), seal, pages=1)
    marks = watermark.find(d)
    assert {m.kind: m.sure for m in marks} == {"text": True, "picture": False}  # one picture may be a real one
    clean = look(pdf(tmp_path, pages=1))
    d.remove_watermarks(marks, [0])
    assert look(d) == clean


def test_ordinary_things_are_not_watermarks(tmp_path):
    def title(d, p):
        p.insert_text((60, 70), "Annual Report", fontsize=30, color=(0.6, 0.6, 0.6))
        p.insert_text((570, 300), "Side heading", fontsize=20, rotate=90)
    assert not watermark.find(pdf(tmp_path, title))


def test_scan_is_recognised(tmp_path):
    d = pymupdf.open()
    d.new_page().insert_image((0, 0, 595, 842), pixmap=picture(alpha=False), keep_proportion=False)
    d.save(tmp_path / "s.pdf")
    s = Document(CAT, tmp_path / "s.pdf")
    assert not watermark.find(s) and is_scan(s, 0)


def test_protected_file_is_respected(tmp_path):
    d = pdf(tmp_path, slanted())
    d.doc.save(tmp_path / "p.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="", permissions=0)
    p = Document(CAT, tmp_path / "p.pdf")
    with pytest.raises(NotAllowed):
        p.remove_watermarks(watermark.find(p), [0])
