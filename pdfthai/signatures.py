"""Signatures that have been put on a page. Each is a PDF stamp, so it can be moved again at any time."""
import re
from dataclasses import dataclass
from math import ceil, floor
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
    """The signatures of a page that can be moved, the one on top last."""
    return [Signature(note.xref, tuple(note.rect)) for note in _notes(page) if _source(page.parent, note.xref)]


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
    stored, turned = _source(pdf, signature.xref)
    return _pixels(pdf, stored).tobytes("png"), turned


def move(page, signature, box):
    _set_box(page, signature.xref, box)


def remove(page, signature):
    for note in _notes(page, signature.xref):
        page.delete_annot(note)


def erase(page, area):
    """Wipe out what the signatures of a page show inside area, and keep the rest of them."""
    for signature in read(page):
        if not pymupdf.Rect(signature.box).intersects(area):
            continue
        stored, turned = _source(page.parent, signature.xref)
        image = _pixels(page.parent, stored)
        before = image.samples
        image.set_rect(_part_of_picture(image, signature.box, area, turned), (0,) * image.n)
        if image.samples == before:
            continue
        remove(page, signature)
        if any(image.samples[image.n - 1::image.n]):  # something can still be seen
            put(page, signature.box, image.tobytes("png"), turned)


def _part_of_picture(image, box, area, turned):
    """The pixels of a picture that lie inside area, when the picture is in box, turned counter-clockwise."""
    x0, y0, x1, y1 = box
    left, right = ((x - x0) / (x1 - x0) for x in (area[0], area[2]))
    top, bottom = ((y - y0) / (y1 - y0) for y in (area[1], area[3]))
    left, top, right, bottom = {0: (left, top, right, bottom), 90: (1 - bottom, left, 1 - top, right),
                                180: (1 - right, 1 - bottom, 1 - left, 1 - top),
                                270: (top, 1 - right, bottom, 1 - left)}[turned]
    return pymupdf.IRect(floor(left * image.width), floor(top * image.height),
                         ceil(right * image.width), ceil(bottom * image.height)) & image.irect


def _pixels(pdf, stored):
    """A stored picture in RGB, with its transparency."""
    image = pymupdf.Pixmap(pdf, stored)
    if image.colorspace.n != 3:
        image = pymupdf.Pixmap(pymupdf.csRGB, image)
    kind, mask = pdf.xref_get_key(stored, "SMask")
    if kind != "xref":
        return image if image.alpha else pymupdf.Pixmap(image, 1)
    mask = pymupdf.Pixmap(pdf, int(mask.split()[0]))
    if (mask.width, mask.height) != (image.width, image.height):  # compressing can shrink one more than the other
        mask = pymupdf.Pixmap(mask, image.width, image.height)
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
