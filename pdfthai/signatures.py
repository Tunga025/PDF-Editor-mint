"""Signatures that have been put on a page. Each is a PDF stamp, so it can be moved again at any time."""
from dataclasses import dataclass
from uuid import uuid4

import pymupdf

MARK = "mint-signature-"   # the names of our stamps begin with this; those of other programs are left alone
HIDDEN = 2                 # the PDF flag of an annotation that is not shown
TURNS = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}   # cosine and sine


@dataclass(frozen=True)
class Signature:
    xref: int
    box: tuple   # (x0, y0, x1, y1) on the page before it is rotated


def read(page) -> list[Signature]:
    """The signatures of a page, the one on top last."""
    return [Signature(note.xref, tuple(note.rect)) for note in _notes(page)]


def put(page, box, picture, rotation):
    """Stamp picture (the bytes of a PNG) into box, turned counter-clockwise by rotation."""
    area = pymupdf.Rect(box)
    width, height = (area.height, area.width) if rotation in (90, 270) else (area.width, area.height)
    note = page.add_stamp_annot(pymupdf.Rect(area.x0, area.y0, area.x0 + width, area.y0 + height), stamp=picture)
    pdf, xref = page.parent, note.xref
    pdf.xref_set_key(xref, "NM", f"({MARK}{uuid4().hex})")
    pdf.xref_set_key(xref, "Contents", "null")
    pdf.xref_set_key(xref, "F", "4")  # printed
    _turn(pdf, xref, rotation)
    _set_box(page, xref, box)


def picture(pdf, signature) -> tuple[bytes, int]:
    """The picture that was put in, as PNG, and how far it lies turned counter-clockwise on the page."""
    look = _look(pdf, signature.xref)
    stored = int(pdf.xref_get_key(look, "Resources/XObject/I")[1].split()[0])
    image = pymupdf.Pixmap(pdf, stored)
    kind, mask = pdf.xref_get_key(stored, "SMask")
    if kind == "xref":
        image = pymupdf.Pixmap(image, pymupdf.Pixmap(pdf, int(mask.split()[0])))
    cos, sin = (round(float(n)) for n in pdf.xref_get_key(look, "Matrix")[1].strip("[]").split()[:2])
    return image.tobytes("png"), next(degrees for degrees, turn in TURNS.items() if turn == (cos, sin))


def move(page, signature, box):
    _set_box(page, signature.xref, box)


def remove(page, signature):
    for note in _notes(page, signature.xref):
        page.delete_annot(note)


def _notes(page, xref=None):
    return [note for note in page.annots(types=[pymupdf.PDF_ANNOT_STAMP])
            if note.info["id"].startswith(MARK) and xref in (None, note.xref)]


def _set_box(page, xref, box):
    """Viewers fit the picture of a stamp into its rectangle, so this both moves and resizes it."""
    paper = pymupdf.Rect(box) * ~page.transformation_matrix
    page.parent.xref_set_key(xref, "Rect", "[{:.3f} {:.3f} {:.3f} {:.3f}]".format(*paper.normalize()))


def _turn(pdf, xref, degrees):
    """Turn the picture of a stamp counter-clockwise."""
    cos, sin = TURNS[degrees % 360]
    pdf.xref_set_key(_look(pdf, xref), "Matrix", f"[{cos} {sin} {-sin} {cos} 0 0]")


def _look(pdf, xref):
    """The number of the drawing that shows a stamp."""
    return int(pdf.xref_get_key(xref, "AP/N")[1].split()[0])
