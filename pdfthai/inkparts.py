"""Pieces of ink that hang together, and the line of text that each belongs to when lines lie close to each other.

A picture is width * height bytes, each either ruling.DARK or ruling.LIGHT.
"""
import re
from bisect import bisect_left
from dataclasses import dataclass
from functools import cached_property
from heapq import heappop, heappush

from .ruling import Box

UNDER, OVER = 0.35, 0.75    # how far marks reach below and above the small letters of a line, as parts of its size
LOWEST = 0.45               # below this no mark is found, only those above the letters of the next line
_INK = re.compile(b"\x00+")


@dataclass
class Part:
    """Dots that touch each other, as runs of a row: (row, first, end)."""
    runs: list

    @cached_property
    def box(self) -> Box:
        return Box(min(run[1] for run in self.runs), self.runs[0][0], max(run[2] for run in self.runs), self.runs[-1][0] + 1)

    def share(self) -> float:
        """How much of its box is ink, from 0 to 1."""
        box = self.box
        return sum(end - first for _, first, end in self.runs) / ((box.x1 - box.x0) * (box.y1 - box.y0))

    def moved(self, x, y) -> "Part":
        return Part([(row + y, first + x, end + x) for row, first, end in self.runs])

    def cut(self, row) -> list["Part"]:
        """What lies above a row and what lies from there on."""
        halves = [run for run in self.runs if run[0] < row], [run for run in self.runs if run[0] >= row]
        return [Part(half) for half in halves if half]


def parts(dark, width, box) -> list[Part]:
    """The parts of the ink inside box."""
    runs, leaders, above = [], [], []

    def leader(n):
        while leaders[n] != n:
            leaders[n] = leaders[leaders[n]]
            n = leaders[n]
        return n

    for y in range(box.y0, box.y1):
        row = y * width
        here = []
        for found in _INK.finditer(dark, row + box.x0, row + box.x1):
            n = len(runs)
            runs.append((y, found.start() - row, found.end() - row))
            leaders.append(n)
            here.append(n)
        for upper, lower in _touching(runs, above, here):
            leaders[leader(lower)] = leader(upper)
        above = here
    groups = {}
    for n, run in enumerate(runs):
        groups.setdefault(leader(n), []).append(run)
    return [Part(group) for group in groups.values()]


def _touching(runs, above, here):
    """The pairs of runs in two rows that touch, also at a corner."""
    a = b = 0
    while a < len(above) and b < len(here):
        (_, start, end), (_, first, last) = runs[above[a]], runs[here[b]]
        if start <= last and first <= end:
            yield above[a], here[b]
        if end < last:
            a += 1
        else:
            b += 1


def _always(n, box) -> bool:
    return True


def share(pieces, lines, may_have=_always, reaches_below=_always) -> list[int]:
    """The number of the line that each piece belongs to.

    lines are (top, bottom of the small letters, size). What reaches into the small letters of a line is part of it. A mark
    goes with the piece above or below it that is nearest, and so do marks on marks, but none lies far below its line.
    may_have(n, box) says whether line n lies above, below or around a box at all, and reaches_below(n, box) whether
    there may be a mark of line n in a box below its letters.
    """
    def may_own(n, box):
        _, bottom, size = lines[n]
        is_mark_below = (box.y0 + box.y1) / 2 > bottom and box.x1 - box.x0 < size
        return may_have(n, box) and (not is_mark_below or reaches_below(n, box))

    owners = [_line_through(piece.box, lines, may_have) for piece in pieces]
    marks = sorted((piece.box.x0, n) for n, piece in enumerate(pieces) if owners[n] is None)
    widest = max((pieces[n].box.x1 - x for x, n in marks), default=0)
    heap = []

    def look_around(n):
        box, (_, bottom, size) = pieces[n].box, lines[owners[n]]
        for x, k in marks[bisect_left(marks, (box.x0 - widest, 0)):bisect_left(marks, (box.x1, 0))]:
            gap = _gap(box, pieces[k].box)
            if owners[k] is None and may_own(owners[n], pieces[k].box) and pieces[k].box.x1 > box.x0 and gap < OVER * size and pieces[k].box.y1 < bottom + LOWEST * size:
                heappush(heap, (_may_lie_below(pieces[k].box, lines), gap, k, owners[n]))

    for n, owner in enumerate(owners):
        if owner is not None:
            look_around(n)
    while heap:
        *_, n, owner = heappop(heap)
        if owners[n] is None:
            owners[n] = owner
            look_around(n)
    return [_nearest_line(piece.box, lines, may_own) if owner is None else owner for piece, owner in zip(pieces, owners)]


def _may_lie_below(box, lines) -> bool:
    """Whether a mark lies where it could also be one below the letters of a line. The others are sure, and come first."""
    return any(bottom <= box.y1 < bottom + LOWEST * size for _, bottom, size in lines)


def _gap(a, b) -> int:
    """How many empty rows lie between two boxes."""
    return max(0, b.y0 - a.y1, a.y0 - b.y1)


def _line_through(box, lines, may_have) -> int | None:
    """The line whose small letters a box shares the most rows with."""
    shared = [(min(box.y1, bottom) - max(box.y0, top), -n) for n, (top, bottom, _) in enumerate(lines)
              if top < box.y1 and box.y0 < bottom and may_have(n, box)]
    return -max(shared)[1] if shared else None


def _nearest_line(box, lines, may_have) -> int:
    middle = (box.y0 + box.y1) / 2

    def distance(n):
        top, bottom, size = lines[n]
        return (top - middle) / (OVER * size) if middle < top else (middle - bottom) / (UNDER * size)

    return min([n for n in range(len(lines)) if may_have(n, box)] or range(len(lines)), key=distance)
