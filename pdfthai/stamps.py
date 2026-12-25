"""Watermarks that this program puts on pages."""
import io
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass, field

import pymupdf

from .writer import Run, measure, missing_glyphs, write_lines

BEGIN = b"/Artifact <</Type /Pagination /Subtype /Watermark>> BDC\n"  # the standard way to name a watermark
END = b"\nEMC\n"


class Layout(ABC):
    """Decides how large the watermark is and where on the page it goes."""
    bold = True

    @abstractmethod
    def scale(self, stamp, page, width, height) -> float:
        """What to multiply the stamp's own width and height by."""

    @abstractmethod
    def spots(self, page, angle, width, height) -> list[tuple[float, float]]:
        """Where the middles go: (along, below) the slanted line through the middle of the page."""


class Once(Layout):
    """One large watermark in the middle."""

    def scale(self, stamp, page, width, height):
        return min(stamp.share * stamp.room(page) / width, stamp.tallest * page.rect.height / height)

    def spots(self, page, angle, width, height):
        return [(0.0, 0.0)]


class Repeated(Layout):
    """Small watermarks all over the page, every other row shifted by half a step."""
    bold = False

    def scale(self, stamp, page, width, height):
        side = min(page.rect.width, page.rect.height)
        return min(stamp.share * stamp.small * side / height, stamp.room(page) / width)

    def spots(self, page, angle, width, height):
        gap = 0.1 * min(page.rect.width, page.rect.height)
        step, row = width + gap, height + gap
        reach = math.hypot(page.rect.width, page.rect.height) / 2
        columns, rows = math.ceil(reach / step) + 1, math.ceil(reach / row) + 1
        places = [((column + (line % 2) / 2) * step, line * row)
                  for line in range(-rows, rows + 1) for column in range(-columns, columns + 1)]
        return [place for place in places if self._shows(page, angle, place, math.hypot(width, height) / 2)]

    @staticmethod
    def _shows(page, angle, place, radius):
        """Whether any of a watermark at place can be on the page."""
        x, y = _turned(place, angle)
        return abs(x) < page.rect.width / 2 + radius and abs(y) < page.rect.height / 2 + radius


def _turned(place, angle):
    """(along, below) a slanted line as (right, down) on the page."""
    along, below = place
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    return along * cos + below * sin, below * cos - along * sin


@dataclass
class Stamp(ABC):
    """A watermark: what it looks like. The layout says where it goes."""
    share: float = 0.7      # how large it is, from 0 to 1 of what the layout allows
    angle: float = 45.0     # degrees, counter-clockwise
    opacity: float = 0.25
    layout: Layout = field(default_factory=Once)

    tallest = 0.8           # when it stands alone: at most this much of the height of the page
    small = 0.18            # when it is repeated: at most this much of the shorter side of the page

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

    tallest = 1 / 3
    small = 0.06

    def _runs(self, size):
        return [Run(self.text, self.family, size, self.color, bold=self.layout.bold)]

    def lacking(self) -> str:
        """The characters of the text that no font on this computer can draw."""
        return missing_glyphs(self.catalogue, self._runs(100.0))

    def draw(self, page):
        width = max(1.0, measure(self.catalogue, self._runs(100.0)))
        size = 100.0 * self.layout.scale(self, page, width, 100.0)
        width = width * size / 100.0
        drop = 0.3 * size  # from the middle of the letters down to the baseline
        lines = []
        for along, below in self.layout.spots(page, self.angle, width, size):
            right, down = _turned((along - width / 2, below + drop), self.angle)
            lines.append(((page.rect.width / 2 + right, page.rect.height / 2 + down), self._runs(size), 0.0))
        write_lines(self.catalogue, page, lines, _turned((1.0, 0.0), self.angle))
        _fade(page, self.opacity)


@dataclass
class PictureStamp(Stamp):
    picture: bytes = b""

    def draw(self, page):
        with pymupdf.open(stream=self.picture) as opened:
            width, height = opened[0].rect.width, opened[0].rect.height
        # Slanted pictures are drawn flat on a sheet of their own, and the sheet is turned about its middle.
        scale = self.layout.scale(self, page, width, height)
        width, height = width * scale, height * scale
        middle_x, middle_y = page.rect.width / 2, page.rect.height / 2
        source = {"stream": self.picture}
        for along, below in self.layout.spots(page, self.angle, width, height):
            left, top = middle_x + along - width / 2, middle_y + below - height / 2
            stored = page.insert_image((left, top, left + width, top + height), keep_proportion=False, **source)
            source = {"xref": stored}
        cos, sin = math.cos(math.radians(self.angle)), math.sin(math.radians(self.angle))
        x = middle_x - (middle_x * cos - middle_y * sin)
        y = middle_y - (middle_x * sin + middle_y * cos)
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
