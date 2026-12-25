"""Reading the letters in a picture of a page: python main.py --read-letters PICTURE LANGUAGES X Y

This runs as a program of its own beside the window. Reading takes seconds and nothing else
can run in the meantime, and whatever goes wrong here can't take the window down.

PICTURE holds one line of JSON, {"width": …, "height": …, "dpi": …}, and then one byte of grey for
each dot. LANGUAGES holds language files of Tesseract, joined by "|". The answer goes to standard
output, one line of JSON for each line of text, those nearest to the dot X, Y first.
"""
import json
import math
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import pymupdf

from . import inkparts, languagefile, ruling, thai
from .alignment import Alignment
from .lookalike import Lookalikes
from .ruling import DARK, Box

FLAG = "--read-letters"
STEEPEST = 4.0          # degrees that a page may lie crooked
STRAIGHT = 0.12         # degrees that do not matter
PAPER = 255
THAI = "tha"
ROOMS = 4, 2            # points of paper around a line, the best first
LONGEST_MISTAKE = 12    # letters
DOT = 2.6               # points; the highest dot of a row to write on
SHORTEST_DOTS = 14      # points; shorter rows are part of the text
_THAI_LETTER = re.compile("[\u0e01-\u0e4e]")
_MISTAKEN = re.compile("[|\u0e50-\u0e59].*[\u0e01-\u0e4e]|[\u0e01-\u0e4e].*[|\u0e50-\u0e59]")
_NUMBER = re.compile("[\u0e50-\u0e59]{2}")
# The circle of SARA AM is often missed where a tone mark stands on top of it.
_MISREAD = "\u0e49\u0e49\u0e32"


@dataclass
class Picture:
    """A grey picture of a page, and the same with every dot either ink or paper."""
    dots: bytes
    width: int
    height: int
    dpi: float
    dark: bytes = b""
    rules: list = field(default_factory=list)   # the ruled lines that were taken out

    def without(self, pieces) -> "Picture":
        """The same picture without some pieces of ink and their soft edges."""
        if not pieces:
            return self
        dots, dark = bytearray(self.dots), bytearray(self.dark)
        for y, first, end in (run for piece in pieces for run in piece.runs):
            start, stop = y * self.width + max(0, first - 1), y * self.width + min(self.width, end + 1)
            dots[start:stop] = dark[start:stop] = b"\xff" * (stop - start)
        return Picture(bytes(dots), self.width, self.height, self.dpi, bytes(dark))

    def points(self, size) -> int:
        """How many dots a length in points has."""
        return max(1, round(size * self.dpi / 72))

    def rows(self, box):
        return (self.dark[y * self.width + box.x0:y * self.width + box.x1] for y in range(box.y0, box.y1))

    def columns(self, box):
        end = box.y1 * self.width
        return (self.dark[box.y0 * self.width + x:end:self.width] for x in range(box.x0, box.x1))

    def cut(self, box) -> bytes:
        return b"".join(self.dots[y * self.width + box.x0:y * self.width + box.x1] for y in range(box.y0, box.y1))


def main(arguments) -> int:
    path, languages, x, y = arguments
    with open(path, "rb") as file:
        head = json.loads(file.readline())
        picture = Picture(file.read(), head["width"], head["height"], head["dpi"])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        names = _prepare_languages(languages.split("|"), Path(folder))
        # Tesseract can't open a folder whose name has letters outside the code page of Windows.
        home = os.getcwd()
        os.chdir(folder)
        try:
            for line in read(picture, names, (float(x), float(y))):
                print(json.dumps(line), flush=True)
        finally:
            os.chdir(home)
    return 0


def _prepare_languages(files, folder) -> str:
    """Put the language files into one folder, set to read one line at a time."""
    names = []
    for file in map(Path, files):
        data = languagefile.with_setting(file.read_bytes(), "tessedit_pageseg_mode", "7")
        (folder / file.name).write_bytes(data)
        names.append(file.stem)
    return "+".join(names)


def read(picture, languages, near):
    """Yield {"base": height of the baseline, "slope": …, "words": [[text, x0, y0, x1, y1, whether there is a space before it], …],
    "family": …, "bold": …, "size": …} for each line. All lengths are in dots."""
    slope = crookedness(picture)
    straight, back = _turned(picture, slope) if slope else (picture, _Back())
    lines = [(part, source, others) for box, source, others in find_lines(straight)
             for part in _beside_dots(source.without(others), box)]
    looks = Lookalikes()
    lines.sort(key=lambda found: _distance(back.box(found[0]), near))
    for box, source, others in lines:
        page = source.without(others)
        words = _second_look(page, _words(page, box, _recognise(page, box, languages)), languages)
        if words:
            base = _baseline(page, box)
            yield {**back.line(words, base, box, slope), **looks.look(page, [word[:2] for word in words], base)}


def _distance(box, point):
    x, y = point
    return math.hypot(max(box[0] - x, 0, x - box[2]), 3 * max(box[1] - y, 0, y - box[3]))


# -- a page that lies crooked on the scanner -------------------------------------

def crookedness(picture) -> float:
    """The slope of the lines of text, 0 when they are level: the one at which the rows differ the most."""
    dark = ruling.ink(picture.dots, ruling.dark_level(picture.dots))
    count, step = 24, max(1, picture.height // 1700)
    wide = picture.width // count
    if wide < 8:
        return 0.0
    strips = [[dark.count(DARK, y * picture.width + n * wide, y * picture.width + (n + 1) * wide)
               for y in range(0, picture.height, step)] for n in range(count)]
    strips = [strip if sum(strip) < 0.4 * wide * len(strip) else [0] * len(strip) for strip in strips]

    def contrast(degrees):
        rise = math.tan(math.radians(degrees)) * wide / step
        moved = [strip[round(rise * (n - count / 2)) + 100:][:len(strip) - 200] for n, strip in enumerate(strips)]
        return sum(total * total for total in map(sum, zip(*moved)))

    if picture.height // step < 400:
        return 0.0
    rough = max((n * 0.25 for n in range(round(-STEEPEST * 4), round(STEEPEST * 4) + 1)), key=lambda d: (contrast(d), -abs(d)))
    fine = max((rough + n * 0.05 for n in range(-4, 5)), key=lambda d: (contrast(d), -abs(d)))
    return math.tan(math.radians(fine)) if STRAIGHT < abs(fine) < STEEPEST else 0.0


def _turned(picture, slope) -> tuple:
    """The picture turned so that the lines are level, and what leads from its dots back to those of picture."""
    angle = math.atan(slope)
    turn = pymupdf.Matrix(math.cos(angle), -math.sin(angle), math.sin(angle), math.cos(angle), 0, 0)
    with pymupdf.open() as doc:
        page = doc.new_page(width=picture.width, height=picture.height)
        page.insert_image(page.rect, pixmap=pymupdf.Pixmap(pymupdf.csGRAY, picture.width, picture.height, picture.dots, False))
        grey = page.get_pixmap(matrix=turn, colorspace=pymupdf.csGRAY, alpha=False)
    straight = Picture(bytes(grey.samples), grey.width, grey.height, picture.dpi)
    return straight, _Back(~turn, grey.x, grey.y)


class _Back:
    """Leads from the dots of the straightened picture to those of the picture as it came."""

    def __init__(self, turn=pymupdf.Identity, x=0, y=0):
        self.turn, self.x, self.y = turn, x, y

    def point(self, x, y) -> tuple:
        return tuple(pymupdf.Point(x + self.x, y + self.y) * self.turn)

    def box(self, box) -> tuple:
        """A box of the same size around the same middle."""
        x, y = self.point((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
        wide, high = (box[2] - box[0]) / 2, (box[3] - box[1]) / 2
        return x - wide, y - high, x + wide, y + high

    def line(self, words, base, box, slope) -> dict:
        return {"base": self.point(box.x0, base), "slope": slope,
                "words": [[text, *self.box(place), spaced] for text, place, spaced in words]}


# -- finding the lines -----------------------------------------------------------

def find_lines(picture) -> list:
    """[(box, picture that it lies in, ink in that box that belongs to other lines), …]

    Letters lighter than what is around them are in a second picture, a negative.
    """
    _darken(picture)
    lines, filled = _cut_up(picture, Box(0, 0, picture.width, picture.height))
    if filled:
        negative = Picture(picture.dots.translate(bytes(range(255, -1, -1))), picture.width, picture.height, picture.dpi)
        for box in filled:
            lines += _light_on_dark(negative, box)
    return lines


def _darken(picture):
    """Tell ink from paper, and take the ruled lines out of the picture."""
    level = ruling.dark_level(picture.dots)
    dark = ruling.ink(picture.dots, level)
    rules = ruling.ruled_lines(dark, picture.width, picture.height, picture.points(28), picture.points(3))
    if rules:
        picture.dots = bytes(ruling.erase(picture.dots, picture.width, picture.height, rules, 2, PAPER))
        dark = ruling.ink(picture.dots, level)
    picture.dark, picture.rules = dark, rules


def _light_on_dark(negative, box) -> list:
    """The lines in an area that is filled with a dark colour."""
    part = Picture(negative.cut(box), box.x1 - box.x0, box.y1 - box.y0, negative.dpi)
    _darken(part)
    _clear_outside(part)
    lines, _ = _cut_up(part, Box(0, 0, part.width, part.height))
    moved = _Moved(part, box)
    return [(Box(b.x0 + box.x0, b.y0 + box.y0, b.x1 + box.x0, b.y1 + box.y0), moved.picture(negative),
             [piece.moved(box.x0, box.y0) for piece in others]) for b, _, others in lines]


def _clear_outside(part):
    """Take away what lies around a filled shape that isn't a rectangle, such as the corners beside a circle."""
    wide = part.width
    dots, dark = bytearray(part.dots), bytearray(part.dark)
    for start in range(0, len(dark), wide):
        row = bytes(dark[start:start + wide])
        left, right = wide - len(row.lstrip(DARK)), len(row.rstrip(DARK))
        for a, b in ((start, start + left), (start + max(left, right), start + wide)):
            dots[a:b] = dark[a:b] = b"\xff" * (b - a)
    part.dots, part.dark = bytes(dots), bytes(dark)


class _Moved:
    """Puts a part of a picture back into a picture of full size."""

    def __init__(self, part, box):
        self.part, self.box, self.whole = part, box, None

    def picture(self, like):
        if self.whole is None:
            dots, dark = bytearray(b"\xff" * len(like.dots)), bytearray(b"\xff" * len(like.dots))
            wide = self.part.width
            for y in range(self.part.height):
                start = (y + self.box.y0) * like.width + self.box.x0
                dots[start:start + wide] = self.part.dots[y * wide:(y + 1) * wide]
                dark[start:start + wide] = self.part.dark[y * wide:(y + 1) * wide]
            self.whole = Picture(bytes(dots), like.width, like.height, like.dpi, bytes(dark))
        return self.whole


def _cut_up(picture, whole):
    """Cut an area along its empty rows and columns into lines. Answers (lines as find_lines does, areas filled with ink)."""
    lines, filled, todo = [], [], [whole]
    while todo:
        box = todo.pop()
        parts = _cells(picture, box) or _stripes(picture, box)
        if len(parts) == 1:
            parts = _side_by_side(picture, parts[0])
        if len(parts) > 1 or parts and _take_out_stamp(picture, parts[0]):
            todo += parts
        elif parts:
            _sort_in(picture, parts[0], lines, filled)
    return [(line, picture, others) for line, others in _with_own_marks(picture, lines)], filled


def _cells(picture, box) -> list[Box]:
    """Cut an area in two at a ruled line that runs through it. Empty when there is none."""
    room = picture.points(1)
    for rule in picture.rules:
        across = rule.x1 - rule.x0 > rule.y1 - rule.y0
        if across and box.y0 + room < rule.y0 < box.y1 - room and _shared(rule.x0, rule.x1, box.x0, box.x1) > 0.8:
            return [Box(box.x0, box.y0, box.x1, rule.y0), Box(box.x0, rule.y1, box.x1, box.y1)]
        if not across and box.x0 + room < rule.x0 < box.x1 - room and _shared(rule.y0, rule.y1, box.y0, box.y1) > 0.8:
            return [Box(box.x0, box.y0, rule.x0, box.y1), Box(rule.x1, box.y0, box.x1, box.y1)]
    return []


def _shared(a, b, start, end) -> float:
    """How much of the stretch from start to end lies between a and b, from 0 to 1."""
    return max(0, min(b, end) - max(a, start)) / max(1, end - start)


def _sort_in(picture, box, lines, filled):
    """Decide what an area without gaps is."""
    wide, high = box.x1 - box.x0, box.y1 - box.y0
    if _share_of_ink(picture, box) > 0.5 and wide > picture.points(20) and high > picture.points(8):
        filled.append(box)
    elif picture.points(3) < high < picture.points(90) and wide > picture.points(1.5):
        lines += _rows_of_text(picture, box)


def _take_out_stamp(picture, box) -> bool:
    """Remove a frame that lies over lines of text, and large letters in it. Whether there was one.

    It would hide the gaps between the lines. Letters that touch the frame are lost with it, the others can be read.
    """
    large = picture.points(30)
    if min(box.y1 - box.y0, box.x1 - box.x0) < large or _share_of_ink(picture, box) > 0.25:
        return False
    pieces = inkparts.parts(picture.dark, picture.width, box)
    frames = [piece for piece in pieces if min(piece.box.y1 - piece.box.y0, piece.box.x1 - piece.box.x0) > large and piece.share() < 0.25]
    if not frames:
        return False
    heights = sorted(piece.box.y1 - piece.box.y0 for piece in pieces if piece.box.y1 - piece.box.y0 > picture.points(3))
    usual = heights[len(heights) // 2]
    letters = [piece for piece in pieces if 2 * usual < piece.box.y1 - piece.box.y0 <= large]
    around = [_with_room_for_marks(piece.box) for piece in letters]
    cleared = picture.without([*frames, *(piece for piece in pieces if any(_holds(box, piece.box) for box in around))])
    picture.dots, picture.dark = cleared.dots, cleared.dark
    return True


def _with_room_for_marks(box) -> Box:
    side, above = (box.x1 - box.x0) // 2, box.y1 - box.y0
    return Box(box.x0 - side, box.y0 - above, box.x1 + side, box.y1 + above // 4)


def _holds(outer, inner) -> bool:
    return outer.x0 <= inner.x0 and inner.x1 <= outer.x1 and outer.y0 <= inner.y0 and inner.y1 <= outer.y1


def _share_of_ink(picture, box) -> float:
    return sum(row.count(DARK) for row in picture.rows(box)) / max(1, (box.x1 - box.x0) * (box.y1 - box.y0))


def _stretches(slices, least_gap, start) -> list:
    """[(first, end), …] of the slices with ink in them. Gaps smaller than least_gap are passed over."""
    out = []
    for n, dots in enumerate(slices, start):
        if DARK not in dots:
            continue
        if out and n - out[-1][1] < least_gap:
            out[-1][1] = n + 1
        else:
            out.append([n, n + 1])
    return out


def _stripes(picture, box) -> list[Box]:
    """Cut at empty rows. Marks that float above or below their line stay with it."""
    found = _stretches(picture.rows(box), 1, box.y0)
    joined, line = [], None     # line: the last one without the marks that joined it, or it would take in ever more
    for n, (a, b) in enumerate(found):
        above, below = joined[-1] if joined else None, found[n + 1] if n + 1 < len(found) else None
        if joined and joined[-1][1] > a:  # taken in already by the marks above it
            continue
        up = a - above[1] if above and _is_mark(b - a, a - above[1], line) else math.inf
        body = _letters_below(picture, box, found[n + 1:n + 3])
        down = below[0] - b if below and _is_mark(b - a, below[0] - b, body) else math.inf
        if min(up, down) < math.inf and _is_full_line(picture, Box(box.x0, a, box.x1, b)):
            up = down = math.inf
        if down < up:
            joined.append([a, body[1]])
            line = body
        elif up < math.inf:
            above[1] = b
        else:
            joined.append([a, b])
            line = a, b
    return [Box(box.x0, a, box.x1, b) for a, b in joined]


def _letters_below(picture, box, following) -> tuple | None:
    """The stripe that follows, or the one after it when there are only marks in between, as below a tone mark."""
    if len(following) == 2:
        (first, end), (start, last) = following
        if _is_mark(end - first, start - end, (start, last)) and not _is_full_line(picture, Box(box.x0, first, box.x1, end)):
            return start, last
    return following[0] if following else None


def _is_mark(high, gap, line) -> bool:
    """Whether a stripe of ink is small enough and close enough to belong to a line."""
    body = line[1] - line[0]
    return high < 0.6 * body and gap < 0.3 * body


def _is_full_line(picture, box) -> bool:
    """Whether a low stripe holds small letters side by side. Marks stand apart, with room for letters between them."""
    inked = _stretches(picture.columns(box), 1, box.x0)
    wide = inked[-1][1] - inked[0][0]
    return len(inked) > 3 and wide > 5 * (box.y1 - box.y0) and sum(b - a for a, b in inked) > 0.6 * wide


def _side_by_side(picture, box) -> list[Box]:
    """Cut at wide empty columns, as between the cells of a table. A narrower one is enough beside several lines,
    as between a logo and the address next to it."""
    high = box.y1 - box.y0
    if high > picture.points(32):
        parts = _cut_at_columns(picture, box, picture.points(6))
        if len(parts) > 1 and any(len(_stripes(picture, part)) > 1 for part in parts):
            return parts
    return _cut_at_columns(picture, box, max(picture.points(5), min(high, picture.points(12))))


def _cut_at_columns(picture, box, gap) -> list[Box]:
    return [Box(a, box.y0, b, box.y1) for a, b in _stretches(picture.columns(box), gap, box.x0)]


def _rows_of_text(picture, box) -> list[Box]:
    """Lines so close together that no row between them is empty are cut where there is the least ink."""
    counts = [row.count(DARK) for row in picture.rows(box)]
    crests = _crests(picture, counts)
    if len(crests) < 2 or len(counts) < 1.7 * picture.points(9):
        return [box]
    cuts, tallest = [0], max(b - a for a, b in crests)
    for (_, end), (start, _) in zip(crests, crests[1:]):
        if start - end > 0.5 * tallest:
            cuts.append(min(range(end, start), key=counts.__getitem__))
    cuts.append(len(counts))
    return [Box(box.x0, box.y0 + a, box.x1, box.y0 + b) for a, b in zip(cuts, cuts[1:])]


def _crests(picture, counts) -> list:
    """The rows of small letters, which have the most ink."""
    full = max(counts, default=0)
    crests = _stretches((DARK if n > 0.45 * full else b"" for n in counts), max(2, picture.points(1.5)), 0)
    return [c for c in crests if c[1] - c[0] >= picture.points(1.5)]


# -- marks between two lines ------------------------------------------------------

def _with_own_marks(picture, lines) -> list:
    """[(line, ink in its box that belongs to other lines), …]. Lines were cut at straight rows, but marks above a line
    may stand as high as those below the line before."""
    rows = [_small_letters(picture, line) for line in lines]
    out, left = [], set(range(len(lines)))
    while left:
        group = _close_by(picture, lines, rows, left)
        left -= set(group)
        out += _share_marks(picture, [lines[n] for n in group], [rows[n] for n in group]) if len(group) > 1 else [(lines[group[0]], [])]
    return out


def _small_letters(picture, line) -> tuple:
    """(first, end) of the rows of small letters."""
    counts = [row.count(DARK) for row in picture.rows(line)]
    first, end = max(_crests(picture, counts), key=lambda crest: sum(counts[slice(*crest)]), default=(0, len(counts)))
    return line.y0 + first, line.y0 + end


def _close_by(picture, lines, rows, left) -> list[int]:
    """The numbers of a line and all that lie close above or below it or each other."""
    group, todo = [], [min(left)]
    seen = set(todo)
    while todo:
        n = todo.pop()
        group.append(n)
        near = [k for k in left - seen if _are_close(picture, lines[n], rows[n], lines[k], rows[k])]
        seen.update(near)
        todo += near
    return group


def _are_close(picture, line, row, other, other_row) -> bool:
    if min(line.x1, other.x1) <= max(line.x0, other.x0):
        return False
    (_, above), (below, _) = sorted((row, other_row))
    size = 2 * max(row[1] - row[0], other_row[1] - other_row[0], picture.points(3))
    return below - above < 1.3 * size and not any(
        above <= rule.y0 <= below and rule.x0 < min(line.x1, other.x1) and rule.x1 > max(line.x0, other.x0) for rule in picture.rules)


def _share_marks(picture, lines, rows) -> list:
    """Give each line of a group its own ink."""
    area = Box(min(b.x0 for b in lines), min(b.y0 for b in lines), max(b.x1 for b in lines), max(b.y1 for b in lines))
    usual = sorted(end - first for first, end in rows)[len(rows) // 2]  # a line of dots has nothing but its baseline
    kept = [n for n, line in enumerate(lines) if not _is_loose(line, lines, usual)]
    lines, rows = [lines[n] for n in kept], [(min(rows[n][0], rows[n][1] - usual), rows[n][1], 2 * usual) for n in kept]
    pieces = [piece for piece in inkparts.parts(picture.dark, picture.width, area)
              if any(_overlap(piece.box, line) for line in lines)]  # there may be drawings between the lines
    for line in lines:
        pieces = [half for piece in pieces for half in (piece.cut(line.y0) if _joins_lines(piece, line.y0, rows) else [piece])]
    own = [[] for _ in lines]
    for piece, n in zip(pieces, inkparts.share(pieces, rows, lambda n, box: box.x0 < lines[n].x1 and lines[n].x0 < box.x1)):
        own[n].append(piece)
    return [(_around(mine), _reaching_into(_around(mine), own, n)) for n, mine in enumerate(own) if mine]


def _is_loose(line, lines, usual) -> bool:
    """Whether this is only a row of marks that was cut off from the line that it almost touches."""
    return line.y1 - line.y0 < 0.6 * usual and any(
        other.y1 - other.y0 > usual and min(abs(other.y0 - line.y1), abs(line.y0 - other.y1)) < 0.1 * usual for other in lines)


def _around(pieces) -> Box:
    boxes = [piece.box for piece in pieces]
    return Box(min(b.x0 for b in boxes), min(b.y0 for b in boxes), max(b.x1 for b in boxes), max(b.y1 for b in boxes))


def _reaching_into(box, own, n) -> list:
    """The pieces of other lines that lie partly in a box."""
    return [piece for k, pieces in enumerate(own) if k != n for piece in pieces if _overlap(piece.box, box)]


def _overlap(a, b) -> bool:
    return a.x0 < b.x1 and b.x0 < a.x1 and a.y0 < b.y1 and b.y0 < a.y1


def _joins_lines(piece, row, rows) -> bool:
    """Whether a piece of ink reaches from the letters above a row to those below it."""
    top, bottom = piece.runs[0][0], piece.runs[-1][0]
    return top < row <= bottom and any(top < end <= row for _, end, _ in rows) and any(row <= first <= bottom for first, _, _ in rows)


def _baseline(picture, box) -> int:
    """The row on which the letters stand: below it there is suddenly less ink."""
    counts = [row.count(DARK) for row in picture.rows(box)] + [0, 0, 0]
    lowest_half = range(len(counts) // 3, len(counts) - 3)
    row = max(lowest_half, key=lambda y: counts[y] - counts[y + 2], default=len(counts) - 4)
    return box.y0 + row + 1


# -- reading one line -------------------------------------------------------------

def _recognise(picture, box, languages) -> list:
    """The characters in reading order. Tesseract tells their places only roughly, so these are left out.

    How much paper is around a line decides now and then whether Tesseract sees it at all.
    """
    tries = (_recognise_within(picture, box, languages, picture.points(room)) for room in ROOMS)
    return next(filter(None, tries), [])


def _recognise_within(picture, box, languages, room) -> list:
    wide, high = box.x1 - box.x0 + 2 * room, box.y1 - box.y0 + 2 * room
    side, dots = bytes([PAPER]) * room, picture.cut(box)
    inner = box.x1 - box.x0
    rows = [side + dots[y:y + inner] + side for y in range(0, len(dots), inner)]
    edge = [bytes([PAPER]) * wide] * room
    grey = pymupdf.Pixmap(pymupdf.csGRAY, wide, high, b"".join([*edge, *rows, *edge]), False)
    colour = pymupdf.Pixmap(pymupdf.csRGB, grey)  # MuPDF reads no letters in grey pictures
    colour.set_dpi(72, 72)
    with pymupdf.open("pdf", colour.pdfocr_tobytes(language=languages, tessdata=".")) as doc:
        # Not "rawdict", which leaves out marks that have no width.
        text = "".join(doc[0].get_text(flags=pymupdf.TEXT_PRESERVE_WHITESPACE).split())
    return list(thai.with_sara_am(text.replace(_MISREAD, "\u0e49\u0e33")))


def _second_look(picture, words, languages) -> list:
    """Read parts again that look like a foreign word taken for Thai, such as "1\u0e50\u0e25|" for "Total"."""
    others = "+".join(name for name in languages.split("+") if name != THAI)
    if not others or others == languages or not words:
        return words
    starts = [n for n, (_, _, spaced) in enumerate(words) if spaced and n]
    parts = [words[a:b] for a, b in zip([0, *starts], [*starts, len(words)])]
    return [word for part in parts if part[0][0] != "|" or len(part) > 1 for word in _as_foreign(picture, part, others)]


def _as_foreign(picture, part, others) -> list:
    text = "".join(word for word, _, _ in part)
    if len(text) > LONGEST_MISTAKE or not _MISTAKEN.search(text) or len(_THAI_LETTER.findall(text)) > 2 or _NUMBER.search(text):
        return part
    box = Box(part[0][1].x0, min(place.y0 for _, place, _ in part), part[-1][1].x1, max(place.y1 for _, place, _ in part))
    chars = _recognise(picture, box, others)
    letters = sum(char.isalpha() for char in chars)
    if letters < 3 or letters < len(chars) or not 0.5 < len(chars) / len(text) < 2:
        return part
    return _words(picture, box, chars) or part


def _beside_dots(picture, box) -> list[Box]:
    """The parts of a line between rows of dots to write on. Dots would be read as letters and put the others out of place."""
    pieces = [piece.box for piece in inkparts.parts(picture.dark, picture.width, box)]
    letters = _merged((piece.x0, piece.x1) for piece in pieces if not _is_low(picture, piece))
    low = sorted(piece for piece in pieces if _is_low(picture, piece))
    ends = [box.x0, *(x for stretch in letters for x in stretch), box.x1]
    rows = [[dot for dot in low if start <= dot.x0 and dot.x1 <= end] for start, end in zip(ends[::2], ends[1::2])]
    dotted = [(row[0].x0, row[-1].x1) for row in map(partial(_on_one_level, picture), rows) if _is_dotted(picture, row)]
    if not dotted:
        return [box]
    edges = [box.x0, *(x for stretch in dotted for x in stretch), box.x1]
    parts = (_around_ink(picture, Box(start, box.y0, end, box.y1)) for start, end in zip(edges[::2], edges[1::2]))
    return [part for part in parts if part]


def _is_low(picture, piece) -> bool:
    return piece.y1 - piece.y0 <= picture.points(DOT)


def _on_one_level(picture, dots) -> list:
    """Those that lie as low as most of them."""
    level = sorted(dot.y1 for dot in dots)[len(dots) // 2] if dots else 0
    return [dot for dot in dots if abs(dot.y1 - level) <= picture.points(DOT / 2)]


def _is_dotted(picture, dots) -> bool:
    """Whether they are many and close to each other, or so blurred that they hang together."""
    if not dots or dots[-1].x1 - dots[0].x0 < picture.points(SHORTEST_DOTS):
        return False
    gaps = [b.x0 - a.x1 for a, b in zip(dots, dots[1:])]
    return max(gaps, default=0) < picture.points(3 * DOT)


def _merged(stretches) -> list:
    """Stretches that overlap become one."""
    out = []
    for start, end in sorted(stretches):
        if out and start <= out[-1][1]:
            out[-1] = out[-1][0], max(end, out[-1][1])
        else:
            out.append((start, end))
    return out


def _words(picture, box, chars) -> list:
    """[(word, box around its ink, whether there is a space before it), …]"""
    clusters = [text for text, *_ in thai.clusters(chars)]
    if not any(text.isalnum() or len(text) > 1 for text in clusters):
        return []
    edges, spaces = Alignment(clusters, _stretches(picture.columns(box), 1, box.x0)).edges()
    out = []
    for first, end in zip([0, *spaces], [*spaces, len(clusters)]):
        for a, b in thai.words(clusters[first:end]):
            place = _around_ink(picture, Box(edges[first + a], box.y0, edges[first + b], box.y1))
            if place:
                out.append(("".join(clusters[first + a:first + b]), place, a == 0))
    return out


def _around_ink(picture, box) -> Box | None:
    rows, columns = _stretches(picture.rows(box), box.y1, box.y0), _stretches(picture.columns(box), box.x1, box.x0)
    if box.x1 <= box.x0 or not rows or not columns:
        return None
    return Box(columns[0][0], rows[0][0], columns[-1][1], rows[-1][1])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
