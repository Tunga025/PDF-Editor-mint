"""The text in a cell of a table: how it lies there, and new text laid out in its place without leaving the cell."""
import math
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from . import thai
from .tables import Cell
from .writer import Run, ink, measure, wrap

LEFT, CENTER, RIGHT = "left", "center", "right"
ABOVE, BELOW = 0.9, 0.28    # how far letters with their marks reach from the baseline, as parts of their size
LEADING = 1.4               # from one baseline to the next, as a part of the size
SIDE = 3                    # points between a border and the text in a table without any text
LEAST_SIDE = 1
WORD_GAP = 1.2              # parts of the size; texts on one line that are farther apart don't belong together
SAME_LINE = 0.25            # parts of the size between the baselines of parts of one line
MOST_LINES = 12             # a cell with more is a part of the page's layout
CLEAR = 0.3                 # points between the letters and the border
CLEAR_FOR_LARGE = 0.025     # the same as a part of the size, for large letters
SMALLEST_WHOLE = 0.6        # text that would have to be smaller than this to keep its words whole breaks them
CLOSER_BELOW = 0.8          # text that is made smaller than this also gets less space between its lines
BETWEEN = 0.06              # parts of the size that stay free between the ink of two lines then
TINY = 0.5                  # text that had to become smaller than this is hard to read
SMALLER, SMALLEST = 0.95, 0.08  # the steps in which text shrinks until it fits, and where that ends
EMPTY_SIZE = 0.6            # the size of letters in a table without any, as a part of the height of the cell


class Layout(NamedTuple):
    """How text goes into a cell."""
    scale: float        # what its size is multiplied by
    first: float        # where the first baseline is
    leading: float      # from one baseline to the next
    lines: list         # [[Run, ...], ...]


@dataclass
class CellText:
    """What stands in a cell. Places are (along, down) as someone sees them who reads in this direction."""
    cell: Cell
    direction: tuple
    pieces: list                # TextItem for each line
    paragraphs: list            # [[Run, ...], ...]
    style: Run
    align: str = LEFT
    start: float = 0.0          # where lines may start and end
    end: float = 0.0
    baselines: list = field(default_factory=list)
    leading: float = 0.0
    reach: tuple = (0.0, 0.0)   # how far the old letters reach above the first and below the last baseline

    beside: float | None = None     # the baseline of a single line in the same row, for text of several lines

    @property
    def width(self) -> float:
        return self.end - self.start

    def point(self, along, down) -> tuple:
        """The same place on the page."""
        dx, dy = self.direction
        return along * dx - down * dy, along * dy + down * dx

    def layout(self, cat, paragraphs) -> "Layout":
        """Break new text into lines, and make it smaller if it has to be to stay in the cell.

        It also becomes a little smaller before a word is broken in the middle.
        """
        _, top, _, bottom = self.cell.along(self.direction)
        room = max(bottom - top - 2 * self.clear, sum(self.reach) + self.high)
        scale = 1.0
        while True:
            smaller = [[replace(run, size=run.size * scale) for run in runs if run.text] for runs in paragraphs]
            lines = [_without_end(line) for runs in smaller for line in (wrap(cat, runs, self.width) if runs else [[]])]
            size = max((run.size for line in lines for run in line), default=self.style.size * scale)
            leading = (self.leading or self.style.size * LEADING) * size / self.style.size
            above, below = ink(cat, lines[0])[0], ink(cat, lines[-1])[1]
            if scale < CLOSER_BELOW and len(lines) > 1:
                leading = min(leading, max(_closest(cat, lines, size), (room - above - below) / (len(lines) - 1)))
            fits = (above + below + (len(lines) - 1) * leading <= room + 0.01
                    and max(measure(cat, line) for line in lines) <= self.width + 0.1
                    and (scale < SMALLEST_WHOLE or not self._breaks_words(cat, smaller)))
            if fits or scale <= SMALLEST:
                break
            scale *= SMALLER
        return Layout(scale, self._first_baseline(size, above, below, len(lines), leading), leading, lines)

    def _breaks_words(self, cat, paragraphs) -> bool:
        return any(measure(cat, [replace(run, text=word)]) > self.width for runs in paragraphs for run in runs
                   for word in thai.segments(run.text))

    @property
    def clear(self) -> float:
        """What stays free between the letters and the border."""
        return max(CLEAR, CLEAR_FOR_LARGE * self.style.size)

    @property
    def high(self) -> float:
        """From the first baseline of the old text to the last."""
        return self.baselines[-1] - self.baselines[0] if self.baselines else 0.0

    def _first_baseline(self, size, above, below, count, leading) -> float:
        """Where the first line stands: the text keeps to the top, the middle or the bottom of the cell."""
        _, top, _, bottom = self.cell.along(self.direction)
        wanted = self._wanted_baseline(size, count, (count - 1) * leading)
        highest, lowest = top + self.clear + above, bottom - self.clear - below - (count - 1) * leading
        return max(min(highest, lowest), min(wanted, max(highest, lowest)))

    def _wanted_baseline(self, size, count, high) -> float:
        _, top, _, bottom = self.cell.along(self.direction)
        if not self.baselines:
            return (top + bottom - high) / 2 + (ABOVE - BELOW) / 2 * size
        first, last = self.baselines[0], self.baselines[-1]
        if count == len(self.baselines):
            return first
        above, below = first - ABOVE * self.style.size - top, bottom - last - BELOW * self.style.size
        if self.beside is not None:  # text that fills its cell doesn't tell by itself
            above, below = abs(self.beside - first), abs(self.beside - last)
        share = 0.5 if abs(above - below) < 0.4 * self.style.size else 0 if above < below else 1
        return first - (high - self.high) * share

    def becomes_tiny(self, cat, paragraphs) -> bool:
        """Whether new text is so long for the cell that it can hardly be read."""
        return self.layout(cat, paragraphs).scale < TINY

    def lines(self, cat, paragraphs) -> list:
        """New text as [((x, y) of the start, runs), …], ready to be written on the page."""
        made = self.layout(cat, paragraphs)
        return [(self.point(self._start_of(measure(cat, line)), made.first + n * made.leading), line)
                for n, line in enumerate(made.lines) if any(run.text.strip() for run in line)]

    def _start_of(self, width) -> float:
        return self.start + (self.width - width) * {LEFT: 0, CENTER: 0.5, RIGHT: 1}[self.align]


def _closest(cat, lines, size) -> float:
    """The least distance between baselines at which no line touches the next."""
    inks = [ink(cat, line) for line in lines]
    return max(below + above for (_, below), (above, _) in zip(inks, inks[1:])) + BETWEEN * size


def _without_end(line) -> list:
    """A line without the space at its end."""
    return [*line[:-1], replace(line[-1], text=line[-1].text.rstrip(" "))] if line else line


def read(document, pno, table, cell, otherwise: Run) -> CellText | None:
    """What stands in a cell, or None when it holds a picture, or more than one text, which has to be edited word by word.

    An empty cell takes the looks of the nearest cell with text in its column, else in its row; otherwise is the style when
    the whole table is empty.
    """
    text = _filled(document, pno, table, cell)
    if text is None:
        return None
    if text.pieces:
        return text if len(text.baselines) == 1 else replace(text, beside=_baseline_of_row(document, pno, table, cell))
    mates = table.column(cell), table.row(cell)
    model = next((found for cells in mates for other in cells if (found := _filled(document, pno, table, other)) and found.pieces), None)
    return _like(text, model, [_filled(document, pno, table, other) for other in mates[1]], otherwise)


def _baseline_of_row(document, pno, table, cell) -> float | None:
    """The baseline of a neighbour in the row with a single line, which shows where text stands when there is little of it."""
    mates = (_filled(document, pno, table, other) for other in table.row(cell))
    return next((mate.baselines[0] for mate in mates if mate and len(mate.baselines) == 1), None)


def _like(text, model, row, otherwise) -> CellText:
    """An empty cell with the looks of another one."""
    start, top, end, bottom = text.cell.along(text.direction)
    if model is None:
        style = replace(otherwise, text="", size=min(otherwise.size, max(4, EMPTY_SIZE * (bottom - top))))
        return replace(text, style=style, start=start + SIDE, end=end - SIDE)
    left, _, right, _ = model.cell.along(model.direction)
    left, right = model.start - left, right - model.end
    if left + right > (end - start) / 2:
        left = right = SIDE
    mate = next((other for other in row if other and len(other.pieces) == 1), None)
    return replace(text, style=replace(model.style, text=""), align=model.align, start=start + left, end=end - right,
                   baselines=mate.baselines if mate else [], leading=model.leading)


class _Line(NamedTuple):
    """One line in a cell, put together from the parts that the file has for it."""
    runs: list
    start: float
    end: float
    down: float     # where its baseline is

    @classmethod
    def of(cls, piece, direction):
        dx, dy = direction
        start, _, end, _ = Cell(*(piece.seen or piece.bbox)).along(direction)
        return cls(list(piece.lines[0]), start, end, piece.origin[1] * dx - piece.origin[0] * dy)

    @property
    def size(self) -> float:
        return max(run.size for run in self.runs)

    def joined(self, other):
        """This line with a part that follows on it."""
        runs = [*self.runs[:-1], _spaced(self.runs[-1])] if other.start - self.end > 0.12 * self.size else self.runs
        return _Line([*runs, *other.runs], self.start, max(self.end, other.end), self.down)


def _spaced(run) -> Run:
    return run if run.text.endswith(" ") else replace(run, text=run.text + " ")


def _lines(pieces, direction) -> list | None:
    """The lines from top to bottom, or None when there are texts side by side."""
    parts = sorted((_Line.of(piece, direction) for piece in pieces), key=lambda part: part.down)
    rows = []
    for part in parts:
        if rows and part.down - rows[-1][0].down < SAME_LINE * part.size:
            rows[-1].append(part)
        else:
            rows.append([part])
    lines = []
    for row in rows:
        row.sort(key=lambda part: part.start)
        line = row[0]
        for part in row[1:]:
            if part.start - line.end > WORD_GAP * line.size:
                return None
            line = line.joined(part)
        lines.append(line)
    return lines


def _filled(document, pno, table, cell) -> CellText | None:
    """What stands in a cell; pieces is empty when that is nothing."""
    inner = [other for other in document.cells(pno) if other.lies_in(cell)]
    pieces = document.pieces_in(pno, cell, inner)
    direction = table.direction
    empty = CellText(cell, direction, [], [], Run(""))
    if not pieces:  # a picture, or letters in one that are not read yet, can't be typed over
        return empty if document.shades(pno).is_plain(cell.inside()) else None
    if (len(pieces) > MOST_LINES or any(piece.is_unreadable for piece in pieces)
            or any(math.dist(piece.direction, direction) > 0.03 for piece in pieces)):
        return None
    lines = _lines(pieces, direction)
    if not lines:
        return None
    baselines = [line.down for line in lines]
    style = max((run for line in lines for run in line.runs), key=lambda run: run.size)
    steps = [b - a for a, b in zip(baselines, baselines[1:])]
    if any(step < 0.5 * style.size for step in steps):
        return None  # texts that overlap
    extents = [(line.start, line.end) for line in lines]
    align = _alignment(cell.along(direction)[::2], extents, style.size) or _alignment_of_column(document, pno, table, cell)
    start, end = _sides(cell.along(direction)[::2], extents, align)
    leading = sorted(steps)[len(steps) // 2] if steps else 0.0
    return replace(empty, pieces=pieces, paragraphs=_paragraphs(document.cat, lines, end), style=replace(style, text=""),
                   align=align, start=start, end=end, baselines=baselines, leading=leading,
                   reach=(ink(document.cat, lines[0].runs)[0], ink(document.cat, lines[-1].runs)[1]))


def _alignment(sides, extents, size) -> str | None:
    """How lines lie between the sides of their cell, or None when they fill it so far that it can't be told."""
    lefts, rights = [a - sides[0] for a, _ in extents], [sides[1] - b for _, b in extents]
    if len(extents) > 1 and max(rights) - min(rights) > size / 2 and max(lefts) - min(lefts) < 1:
        return LEFT
    if len(extents) > 1 and max(lefts) - min(lefts) > size / 2 and max(rights) - min(rights) < 1:
        return RIGHT
    left, right = min(lefts), min(rights)
    if left + right < 2 * size:
        return None
    if abs(left - right) < max(1.5, 0.08 * (left + right)):
        return CENTER
    return LEFT if left < right else RIGHT


def _alignment_of_column(document, pno, table, cell) -> str:
    for other in table.column(cell):
        pieces = document.pieces_in(pno, other)
        extents = [Cell(*(piece.seen or piece.bbox)).along(table.direction)[::2] for piece in pieces]
        found = extents and _alignment(other.along(table.direction)[::2], extents, pieces[0].lines[0][0].size)
        if found:
            return found
    return LEFT


def _sides(cell, extents, align) -> tuple:
    """Where lines of the cell start and end at most, so that text in the place of the old one lies just as that did."""
    left, right = min(a for a, _ in extents), max(b for _, b in extents)
    if align == CENTER:
        middle = (left + right) / 2
        half = max(right - middle, min(middle - cell[0], cell[1] - middle) - SIDE)
        return middle - half, middle + half
    if align == RIGHT:
        side = min(SIDE, max(LEAST_SIDE, cell[1] - right))
        return min(left, cell[0] + side), right
    side = min(SIDE, max(LEAST_SIDE, left - cell[0]))
    return left, max(left + LEAST_SIDE, min(max(right, cell[1] - side), cell[1] - LEAST_SIDE))


def _paragraphs(cat, lines, end) -> list:
    """The lines, with those made one that were broken only because the cell ends."""
    out = [list(lines[0].runs)]
    for before, line in zip(lines, lines[1:]):
        runs = line.runs
        word = replace(runs[0], text=next(iter(thai.segments(runs[0].text)), ""))
        last, first = out[-1][-1].text[-1:], runs[0].text[:1]
        if before.end + measure(cat, [word]) <= end + 0.5:
            out.append(list(runs))
            continue
        if not last.isspace() and last != "-" and not (_is_thai(last) and _is_thai(first)):
            out[-1][-1] = _spaced(out[-1][-1])
        out[-1] += runs
    return [_joined(runs) for runs in out]


def _joined(runs) -> list:
    """Neighbouring runs of the same looks made one."""
    out = []
    for run in runs:
        if out and replace(out[-1], text="") == replace(run, text=""):
            out[-1] = replace(out[-1], text=out[-1].text + run.text)
        else:
            out.append(run)
    return out


def _is_thai(letter) -> bool:
    return "ก" <= letter <= "๛"
