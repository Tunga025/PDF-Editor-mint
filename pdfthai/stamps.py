"""Watermarks that this program puts on pages."""
import io
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

import pymupdf

from .writer import Run, measure, write_lines

BEGIN = b"/Artifact <</Type /Pagination /Subtype /Watermark>> BDC\n"  # the standard way to name a watermark
END = b"\nEMC\n"


@dataclass
class Stamp(ABC):
    """A watermark in the middle of the page."""
    share: float = 0.7      # how much of the room along its direction it fills
    angle: float = 45.0     # degrees, counter-clockwise
    opacity: float = 0.25

    @abstractmethod
    def draw(self, page):
        """Draw the watermark on an empty page."""

    def room(self, page) -> float:
        """The length of a line through the middle of the page at this angle."""
        across, up = abs(math.cos(math.radians(self.angle))), abs(math.sin(math.radians(self.angle)))
        limits = [size / part for size, part in ((page.rect.width, across), (page.rect.height, up)) if part > 0.01]
        return min(limits)


@dataclass
class TextStamp(Stamp):
    catalogue: object = None
    text: str = ""
    family: str = "Sarabun"
    color: tuple = (0.5, 0.5, 0.5)

    def draw(self, page):
        sample = [Run(self.text, self.family, 100.0, self.color, bold=True)]
        size = min(100.0 * self.share * self.room(page) / max(1.0, measure(self.catalogue, sample)), page.rect.height / 3)
        runs = [Run(self.text, self.family, size, self.color, bold=True)]
        half = measure(self.catalogue, runs) / 2
        dx, dy = math.cos(math.radians(self.angle)), -math.sin(math.radians(self.angle))
        drop = 0.3 * size  # from the middle of the letters down to the baseline
        middle = page.rect.width / 2, page.rect.height / 2
        origin = middle[0] - half * dx - drop * dy, middle[1] - half * dy + drop * dx
        write_lines(self.catalogue, page, [(origin, runs, 0.0)], (dx, dy))
        _fade(page, self.opacity)


@dataclass
class PictureStamp(Stamp):
    picture: bytes = b""

    def draw(self, page):
        with pymupdf.open(stream=self.picture) as opened:
            width, height = opened[0].rect.width, opened[0].rect.height
        # A slanted picture is drawn flat on a sheet of its own, and the sheet is turned.
        scale = min(self.share * self.room(page) / width, 0.8 * page.rect.height / height)
        width, height = width * scale, height * scale
        page.insert_image((0, 0, width, height), stream=self.picture, keep_proportion=False)
        cos, sin = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        # The picture lies at the top left of the page; PDF counts from the bottom left.
        px, py = width / 2, page.rect.height - height / 2
        x = page.rect.width / 2 - (px * cos - py * sin)
        y = page.rect.height / 2 - (px * sin + py * cos)
        _fade(page, self.opacity, f"{cos:.6f} {sin:.6f} {-sin:.6f} {cos:.6f} {x:.4f} {y:.4f} cm\n")


def _fade(page, opacity, turn=""):
    """Make everything on the page see-through."""
    pdf = page.parent
    state = pdf.get_new_xref()
    pdf.update_object(state, f"<</Type/ExtGState/ca {opacity:.3f}/CA {opacity:.3f}>>")
    kind, value = pdf.xref_get_key(page.xref, "Resources")
    owner, prefix = (int(value.split()[0]), "") if kind == "xref" else (page.xref, "Resources/")
    pdf.xref_set_key(owner, prefix + "ExtGState", f"<</Faded {state} 0 R>>")
    contents = pdf.get_new_xref()
    pdf.update_object(contents, "<<>>")
    pdf.update_stream(contents, b"q /Faded gs\n" + turn.encode() + page.read_contents() + b"\nQ\n", new=True)
    page.set_contents(contents)


class Stamper:
    """Puts one stamp on many pages, storing its drawing once for each page size."""

    def __init__(self, stamp: Stamp, behind=False):
        self._stamp, self._behind, self._sheets = stamp, behind, {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        for sheet in self._sheets.values():
            sheet.close()

    def _sheet(self, width, height):
        key = round(width, 1), round(height, 1)
        if key not in self._sheets:
            drawing = pymupdf.open()
            self._stamp.draw(drawing.new_page(width=width, height=height))
            # Read it back: only a finished file can be copied into others again and again.
            self._sheets[key] = pymupdf.open(stream=drawing.tobytes(), filetype="pdf")
        return self._sheets[key]

    def apply(self, page, rotation):
        """Stamp a page whose own rotation, given in degrees, is switched off."""
        width, height = page.rect.width, page.rect.height
        sheet = self._sheet(height, width) if rotation in (90, 270) else self._sheet(width, height)
        page.wrap_contents()
        before = page.get_contents()
        page.show_pdf_page(page.rect, sheet, 0, overlay=not self._behind, rotate=rotation)
        for xref in set(page.get_contents()) - set(before):
            stream = page.parent.xref_stream(xref)
            if b" Do" in stream:
                page.parent.update_stream(xref, BEGIN + stream + END)


def picture_bytes(path) -> bytes:
    """The picture in path, checked by reading it. Raises an error when it is not one."""
    with open(path, "rb") as file:
        data = file.read()
    pymupdf.Pixmap(io.BytesIO(data).getvalue())
    return data
