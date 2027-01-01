"""Lines under text. PDF knows no underlined letters: these are thin bars in the page's drawing.

This program names its own bars, so that it finds them again when the text above them changes.
"""
import re
from dataclasses import dataclass, replace

import pymupdf

NAME = b"MintLine"
_BAR = re.compile(rb"/" + NAME + rb"\s*<<\s*/R\s*\[([-+.\d\s]+)\]\s*>>\s*BDC\b.*?\bEMC\b", re.S)
DEPTH, THICKNESS = 0.13, 0.055   # below the baseline, and how thick, as parts of the size
FARTHEST = 0.45                  # a bar farther below a baseline belongs to other text
SHORTEST = 0.5                   # points


@dataclass(frozen=True)
class Bar:
    start: tuple     # on the page before it is rotated
    end: tuple
    thickness: float
    color: tuple

    def moved(self, shift):
        dx, dy = shift
        return replace(self, start=(self.start[0] + dx, self.start[1] + dy), end=(self.end[0] + dx, self.end[1] + dy))

    def stretch(self, direction) -> tuple:
        """Where it starts and ends along a writing direction."""
        dx, dy = direction
        return self.start[0] * dx + self.start[1] * dy, self.end[0] * dx + self.end[1] * dy

    def part(self, direction, first, last):
        dx, dy = direction
        begin = self.stretch(direction)[0]
        at = [(self.start[0] + (place - begin) * dx, self.start[1] + (place - begin) * dy) for place in (first, last)]
        return replace(self, start=at[0], end=at[1])


def below(origin, direction, start, end, size, color) -> Bar:
    """The bar for letters from start to end along a line that begins at origin."""
    (x, y), (dx, dy) = origin, direction
    down = DEPTH * size
    places = [(x + along * dx - down * dy, y + along * dy + down * dx) for along in (start, end)]
    return Bar(*places, THICKNESS * size, tuple(color))


def drawing(page, bars) -> bytes:
    """The PDF operators that draw the bars."""
    to_paper, out = ~page.transformation_matrix, []
    for bar in bars:
        a, b = pymupdf.Point(bar.start) * to_paper, pymupdf.Point(bar.end) * to_paper
        length = abs(b - a)
        if length < SHORTEST:
            continue
        across = pymupdf.Point(-(b.y - a.y), b.x - a.x) * (bar.thickness / 2 / length)
        corners = (a + across, b + across, b - across, a - across)
        values = " ".join(f"{value:.4f}" for value in (*a, *b, bar.thickness, *bar.color))
        path = " ".join(f"{corner.x:.4f} {corner.y:.4f} {'l' if n else 'm'}" for n, corner in enumerate(corners))
        color = " ".join(f"{part:.4f}" for part in bar.color)
        out.append(f"/{NAME.decode()} <</R [{values}]>> BDC q {color} rg {path} h f Q EMC\n")
    return "".join(out).encode("ascii")


def read(page) -> list[Bar]:
    """The bars of this program on a page."""
    to_page, bars = page.transformation_matrix, []
    for match in _BAR.finditer(_contents(page)):
        values = [float(value) for value in match[1].split()]
        if len(values) == 8:
            a, b = pymupdf.Point(values[:2]) * to_page, pymupdf.Point(values[2:4]) * to_page
            bars.append(Bar(tuple(a), tuple(b), values[4], tuple(values[5:])))
    return bars


def _contents(page) -> bytes:
    try:
        return page.read_contents()
    except Exception:  # MuPDF has many kinds of errors for damaged files
        return b""


def cut(page, strips):
    """Take the bars away below the letters of strips."""
    _change(page, strips, lambda _: ())


def slide(page, strips, shift):
    """Move the bars below the letters of strips along with them."""
    _change(page, strips, lambda part: (part.moved(shift),))


def _change(page, strips, instead):
    """Cut the parts below strips out of the bars, and put in what instead() gives for each part."""
    bars = read(page)
    left, put_in = bars, []
    for strip in strips:
        rest = []
        for bar in left:
            kept, taken = _divided(bar, strip)
            rest += kept
            put_in += [new for part in taken for new in instead(part)]
        left = rest
    if put_in or left != bars:
        _write(page, left + put_in)


def _divided(bar, strip) -> tuple[list, list]:
    """(what stays of a bar, what lies below the letters of strip)."""
    if not _belongs(bar, strip):
        return [bar], []
    first, last = bar.stretch(strip.direction)
    start, end = max(first, strip.start), min(last, strip.end)
    if end - start < SHORTEST:
        return [bar], []
    pieces = [(first, start), (end, last)]
    kept = [bar.part(strip.direction, a, b) for a, b in pieces if b - a > SHORTEST]
    return kept, [bar.part(strip.direction, start, end)]


def _belongs(bar, strip) -> bool:
    return -FARTHEST * strip.size < strip.above(*bar.start) < 0.1 * strip.size


def _write(page, bars):
    pdf, xref = page.parent, page.parent.get_new_xref()
    pdf.update_object(xref, "<<>>")
    pdf.update_stream(xref, _BAR.sub(b" ", _contents(page)) + b"\n" + drawing(page, bars), new=True)
    page.set_contents(xref)


def note_underlined(rows, bars):
    """Tell each letter of rows, as Document reads them, whether a bar runs below it. Spans are split where that changes."""
    if not bars:
        return
    for row in rows:
        row["spans"] = [part for span in row["spans"] for part in _split(span, row["dir"], bars)]


def _split(span, direction, bars) -> list:
    parts, before = [], None
    for char in span["chars"]:
        underlined = before if not char["bbox"] else _is_above(char, span["size"], direction, bars)
        if not parts or underlined != before:
            parts.append({**span, "chars": [], "underline": bool(underlined), "origin": char.get("origin", span.get("origin"))})
        parts[-1]["chars"].append(char)
        before = underlined
    return parts


def _is_above(char, size, direction, bars) -> bool:
    (x, y), (dx, dy) = char["origin"], direction
    along, across = x * dx + y * dy + 0.05 * size, y * dx - x * dy
    return any(bar.stretch(direction)[0] <= along <= bar.stretch(direction)[1]
               and -0.1 * size < bar.start[1] * dx - bar.start[0] * dy - across < FARTHEST * size for bar in bars)
