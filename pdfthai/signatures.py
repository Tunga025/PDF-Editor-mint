"""Signatures and other pictures that have been put on a page. Each is a PDF stamp, so it can be moved again at any time."""
import re
from dataclasses import dataclass
from uuid import uuid4

import pymupdf

SIGNATURE, PICTURE = "signature", "picture"
MARKS = {SIGNATURE: "mint-signature-", PICTURE: "mint-picture-"}   # our stamps have such names; those of other programs are left alone
HIDDEN = 2                 # the PDF flag of an annotation that is not shown
TURNS = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}   # cosine and sine


@dataclass(frozen=True)
class Signature:
    xref: int
    box: tuple   # (x0, y0, x1, y1) on the page before it is rotated
    kind: str = SIGNATURE


def read(page) -> list[Signature]:
    """The signatures of a page that can be moved, the one on top last."""
    return [Signature(note.xref, tuple(note.rect), _kind(note)) for note in _notes(page) if _source(page.parent, note.xref)]


def put(page, box, picture, rotation, kind=SIGNATURE):
    """Stamp picture (the bytes of a PNG) into box, turned counter-clockwise by rotation."""
    area = pymupdf.Rect(box)
    width, height = (area.height, area.width) if rotation in (90, 270) else (area.width, area.height)
    note = page.add_stamp_annot(pymupdf.Rect(area.x0, area.y0, area.x0 + width, area.y0 + height), stamp=picture)
    pdf, xref = page.parent, note.xref
    pdf.xref_set_key(xref, "NM", f"({MARKS[kind]}{uuid4().hex})")
    pdf.xref_set_key(xref, "Contents", "null")
    pdf.xref_set_key(xref, "F", "4")  # printed
    _turn(pdf, xref, rotation)
    _set_box(page, xref, box)


def picture(pdf, signature) -> tuple[bytes, int]:
    """The picture that was put in, as PNG, and how far it lies turned counter-clockwise on the page."""
    stored, turned = _source(pdf, signature.xref)
    return _pixels(pdf, stored).tobytes("png"), turned


def move(page, signature, box):
    _set_box(page, signature.xref, box)


def remove(page, signature):
    for note in _notes(page, signature.xref):
        page.delete_annot(note)


def _pixels(pdf, stored):
    """A stored picture in RGB, with its transparency."""
    image = pymupdf.Pixmap(pdf, stored)
    if image.colorspace.n != 3:
        image = pymupdf.Pixmap(pymupdf.csRGB, image)
    kind, mask = pdf.xref_get_key(stored, "SMask")
    if kind != "xref":
        return image if image.alpha else pymupdf.Pixmap(image, 1)
    mask = pymupdf.Pixmap(pdf, int(mask.split()[0]))
    size = max(image.width, mask.width), max(image.height, mask.height)  # 1.2.5 could shrink one more than the other
    image, mask = (part if (part.width, part.height) == size else pymupdf.Pixmap(part, *size) for part in (image, mask))
    return pymupdf.Pixmap(image, mask)


def _source(pdf, xref):
    """The number of the picture in a stamp and how far it is turned. None when another program has redrawn the stamp."""
    if pdf.xref_get_key(xref, "AP/N")[0] != "xref":
        return None
    look = _look(pdf, xref)
    pictures = re.findall(r"/\S+\s+(\d+)\s+0\s+R", _text(pdf, *pdf.xref_get_key(look, "Resources/XObject")))
    matrix = re.findall(r"[-+.\d]+", pdf.xref_get_key(look, "Matrix")[1]) or ["1", "0"]
    turn = tuple(round(float(n)) for n in matrix[:2])
    turned = next((degrees for degrees, known in TURNS.items() if known == turn), None)
    if len(pictures) != 1 or turned is None or pdf.xref_get_key(int(pictures[0]), "Subtype")[1] != "/Image":
        return None
    return int(pictures[0]), turned


def _text(pdf, kind, value):
    """The words of a PDF value, also when it is stored elsewhere in the file."""
    return pdf.xref_object(int(value.split()[0])) if kind == "xref" else value


def is_ours(note) -> bool:
    return note.type[0] == pymupdf.PDF_ANNOT_STAMP and _kind(note) is not None


def _kind(note) -> str | None:
    name = note.info["id"]
    return next((kind for kind, mark in MARKS.items() if name.startswith(mark)), None)


def _notes(page, xref=None):
    return [note for note in page.annots(types=[pymupdf.PDF_ANNOT_STAMP]) if is_ours(note) and xref in (None, note.xref)]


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
