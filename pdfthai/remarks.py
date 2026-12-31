"""Sticky notes on a page: PDF annotations, so other programs show them too."""
from dataclasses import dataclass

import pymupdf

COLOR = (1.0, 0.76, 0.2)
SIDE = 20    # points; how large MuPDF draws the picture of a note


@dataclass(frozen=True)
class Remark:
    xref: int
    box: tuple      # on the page before it is rotated
    text: str

    def holds(self, x, y) -> bool:
        x0, y0, x1, y1 = self.box
        return x0 <= x <= x1 and y0 <= y <= y1


def _notes(page) -> list:
    return list(page.annots(types=[pymupdf.PDF_ANNOT_TEXT]))


def read(page) -> list[Remark]:
    """The notes of a page, those of other programs too, from top to bottom."""
    found = [Remark(note.xref, tuple(note.rect), note.info["content"]) for note in _notes(page)]
    return sorted(found, key=lambda remark: (remark.box[1], remark.box[0]))


def add(page, point, text):
    """Put a note with its middle at point, wholly on the page."""
    x, y = (min(max(place - SIDE / 2, 0), room - SIDE) for place, room in zip(point, (page.rect.width, page.rect.height)))
    note = page.add_text_annot((x, y), text, icon="Note")
    note.set_colors(stroke=COLOR)
    note.update()


def change(page, xref, text):
    for note in [note for note in _notes(page) if note.xref == xref]:
        note.set_info(content=text)
        note.update()


def remove(page, xref):
    for note in [note for note in _notes(page) if note.xref == xref]:
        page.delete_annot(note)
