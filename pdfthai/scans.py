"""Letters that are read from the picture of a page: where they are, and how they become text that can be chosen."""
import json
import math
from dataclasses import dataclass, replace
from functools import partial

import pymupdf

from . import thai
from .textitem import TextItem, Unit, around
from .writer import Run

DPI = 300               # what the reader of letters likes best
MOST_DOTS = 30_000_000
USUAL_SHEET, LONGEST_SHEET = 842, 1300  # points; the long sides of A4, and of a little more than A3
LEVEL = 0.003           # a slope that small is none
EDGE = 60               # a step in brightness, of 255, that belongs to a letter or a line
SHADE_SCALE = 1.5       # how finely it is checked whether read letters are still there


def is_scan(document, pno) -> bool:
    """Whether the page is one large picture, in which text, lines and watermarks cannot be told apart."""
    page = document.doc[pno]
    sheet = page.rect
    return any(abs(pymupdf.Rect(i["bbox"]) * page.rotation_matrix & sheet) > 0.7 * abs(sheet) for i in page.get_image_info())


@dataclass
class Sheet:
    """The picture of a page in grey, and the way from its dots to places on the page."""
    width: int
    height: int
    dpi: float
    dots: bytes
    to_page: pymupdf.Matrix     # to the coordinates of the page before it is rotated

    def as_file(self) -> bytes:
        """What the reader of letters expects."""
        head = {"width": self.width, "height": self.height, "dpi": self.dpi}
        return json.dumps(head).encode("ascii") + b"\n" + self.dots

    def dot_at(self, point) -> tuple:
        return tuple(pymupdf.Point(point) * ~self.to_page)

    def line(self, told) -> "ReadLine":
        """A line of text from what the reader of letters says about it."""
        slope = told["slope"] if abs(told["slope"]) > LEVEL else 0.0
        base_x, base_y = told["base"]
        a, b = self.to_page.a, self.to_page.b
        c, d = self.to_page.c, self.to_page.d
        along = a + slope * c, b + slope * d
        length = math.hypot(*along)
        direction = tuple(round(part / length, 6) + 0.0 for part in along)
        words = []
        for text, x0, y0, x1, y1, spaced in told["words"]:
            box = pymupdf.Rect(x0, y0, x1, y1) * self.to_page
            origin = pymupdf.Point(x0, base_y + (x0 - base_x) * told["slope"]) * self.to_page
            words.append(ReadWord(text, tuple(box.normalize()), tuple(origin), spaced))
        size = round(told["size"] * math.hypot(self.to_page.a, self.to_page.b), 1)
        return ReadLine(words, direction, Run("", told["family"], max(2.0, size), bold=told["bold"]))


def enlarged(sheet) -> float:
    """How many times larger than A4 a page is that can't be paper. It is a picture for which each dot was made a point."""
    longest = max(sheet.width, sheet.height)
    return longest / USUAL_SHEET if longest > LONGEST_SHEET else 1.0


def take_picture(page, known) -> Sheet:
    """The page as it is shown. The places in known, whose text needs no reading, stay empty."""
    times = enlarged(page.rect)
    scale = min(DPI / 72 / times, math.sqrt(MOST_DOTS / max(1.0, page.rect.width * page.rect.height)))
    grey = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), colorspace=pymupdf.csGRAY, alpha=False)
    dots = bytearray(grey.samples)
    to_dots = page.rotation_matrix * pymupdf.Matrix(scale, scale)
    for box in known:
        area = (pymupdf.Rect(box) * to_dots).normalize().irect & pymupdf.IRect(0, 0, grey.width, grey.height)
        for y in range(area.y0, area.y1):
            dots[y * grey.width + area.x0:y * grey.width + area.x1] = b"\xff" * max(0, area.x1 - area.x0)
    return Sheet(grey.width, grey.height, 72 * scale * times, bytes(dots), ~to_dots)


@dataclass(frozen=True)
class ReadWord:
    text: str
    box: tuple          # around its ink
    origin: tuple       # where its first letter stands on the line
    spaced: bool        # whether there is a space before it
    shade: bytes = b""  # how its place looked when it was read


@dataclass(frozen=True)
class ReadLine:
    """A line of text that was read from a picture."""
    words_read: list
    direction: tuple
    style: Run

    def noted(self, shades) -> "ReadLine":
        """The same line, knowing how it looks now."""
        return replace(self, words_read=[replace(word, shade=shades.at(word.box)) for word in self.words_read])

    def still_seen(self, shades) -> "ReadLine | None":
        """The words that are still on the page."""
        left = [word for word in self.words_read if _is_alike(word.shade, shades.at(word.box))]
        if len(left) == len(self.words_read):
            return self
        return replace(self, words_read=left) if left else None

    def has(self, item) -> bool:
        return any(word.box in item.places for word in self.words_read)

    def place(self) -> tuple:
        """(origin, direction, size, where nothing reaches below the letters)"""
        return self.words_read[0].origin, self.direction, self.style.size, flat_below((word.text, word.box) for word in self.words_read)

    def item(self) -> TextItem:
        return self._item(self.words_read, Unit.LINE)

    def words(self) -> list[TextItem]:
        out = [self._item([word], Unit.WORD) for word in self.words_read]
        for n, item in enumerate(out[:-1]):
            item.rest = partial(self._item, self.words_read[n + 1:], Unit.LINE)
        return out

    def within(self, holds) -> TextItem | None:
        """The words whose middle is where holds says yes, as one item."""
        words = [word for word in self.words_read if holds((word.box[0] + word.box[2]) / 2, (word.box[1] + word.box[3]) / 2)]
        return self._item(words, Unit.LINE) if words else None

    def _item(self, words, unit) -> TextItem:
        text = words[0].text + "".join(" " * word.spaced + word.text for word in words[1:])
        boxes, runs = [word.box for word in words], [replace(self.style, text=text)]
        box = around(boxes)
        return TextItem(box, words[0].origin, self.direction, [runs], [], leading=self.style.size * 1.4, paragraphs=[runs],
                        hidden=True, seen=box, unit=unit, places=boxes, read=partial(self._moved, words))

    def _moved(self, words, shift) -> "ReadLine":
        """These words of the line after they were moved."""
        dx, dy = shift
        moved = [replace(word, box=(word.box[0] + dx, word.box[1] + dy, word.box[2] + dx, word.box[3] + dy),
                         origin=(word.origin[0] + dx, word.origin[1] + dy)) for word in words]
        return replace(self, words_read=moved)


class Shades:
    """How a page looks, coarsely, to see later whether something has changed."""

    def __init__(self, document, pno):
        self.scale = SHADE_SCALE / enlarged(document.doc[pno].rect)
        self.width, self.height, self.stride, self.dots = document.render(pno, self.scale, highlights=False)

    def at(self, box) -> bytes:
        x0, y0, x1, y1 = (int(v * self.scale) for v in box)
        x0, x1 = max(0, x0), min(self.width, x1 + 1)
        return b"".join(self.dots[y * self.stride + 3 * x0:y * self.stride + 3 * x1]
                        for y in range(max(0, y0), min(self.height, y1 + 1)))

    def is_plain(self, box) -> bool:
        """Whether there is nothing in a box but its colour, which may change slowly."""
        x0, y0, x1, y1 = (int(v * self.scale) for v in box)
        rows = [self.dots[y * self.stride + 3 * x0 + 1:y * self.stride + 3 * x1:3] for y in range(max(0, y0), min(self.height, y1))]
        return not any(abs(a - b) > EDGE for row in rows for a, b in zip(row, row[1:]))


def flat_below(words) -> list:
    """The stretches (x0, x1) of the words, (text, box), in which no letter reaches below the line."""
    return [(box[0], box[2]) for text, box in words if thai.ends_at_the_line(text)]


def _is_alike(before, now) -> bool:
    if len(before) != len(now):
        return False
    return before == now or sum(abs(a - b) > 60 for a, b in zip(before, now)) < 0.03 * len(before)
