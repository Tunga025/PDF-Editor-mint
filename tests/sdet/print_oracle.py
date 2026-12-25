"""Reads printed paper back: which page of the document lies where on every side. Knows nothing about the program's own layout.

Page n of the test document carries its number as 6 black or white squares near the top left, inside a red frame
that marks its edges, so a page can be found, measured and named on any sheet, at any size and turned in any way.
"""
from dataclasses import dataclass

import numpy as np
import pymupdf
import pypdfium2

RED, BITS = (1, 0, 0), 6


def paint(page, number):
    r = page.rect
    page.draw_rect(r + (4, 4, -4, -4), color=RED, width=8)
    page.insert_text((r.width / 3, r.height / 2), f"หน้า {number}", fontsize=30)
    w, h = r.width / 12, r.height / 12
    for bit in range(BITS):
        box = pymupdf.Rect(w * (2 + bit), h * 2, w * (3 + bit), h * 3)
        page.draw_rect(box, color=None, fill=(0, 0, 0) if number >> bit & 1 else (.7, .7, .7))


def document(path, sizes, rotations=()):
    d = pymupdf.open()
    for n, (w, h) in enumerate(sizes, 1):
        paint(d.new_page(width=w, height=h), n)
    for n, turn in enumerate(rotations):
        d[n].set_rotation(turn)
    d.save(path)
    return str(path)


@dataclass(frozen=True)
class Placed:
    number: int
    box: tuple    # x0, y0, x1, y1 in points on the paper
    turned: int   # clockwise


def _runs(line):
    edges = np.flatnonzero(np.diff(np.r_[0, line.astype(int), 0]))
    return list(zip(edges[::2], edges[1::2]))


def _name(cell):
    """The number in the squares, reading the cell upright; None when the squares are not where they belong."""
    h, w = cell.shape
    row = [cell[int(h * 2.5 / 12), int(w * (2.5 + bit) / 12)] for bit in range(BITS)]
    if any(90 < v < 150 or v > 210 for v in row):
        return None
    return sum(1 << bit for bit, v in enumerate(row) if v < 90)


def side(page, scale=3.0):
    """Every whole page on one side of paper, in reading order."""
    return read(page.render(scale=scale).to_pil(), scale)


def read(picture, scale=1.0):
    """Every whole page in a picture, in reading order."""
    picture = np.asarray(picture.convert("RGB")).astype(int)
    red = (picture[..., 0] > 200) & (picture[..., 1] < 110) & (picture[..., 2] < 110)
    gray, found = picture.mean(2), []
    left = red.copy()
    while left.any():
        y, x = np.argwhere(left)[0]
        seen, todo = np.zeros_like(left), [(y, x)]
        seen[y, x] = True
        while todo:   # the frame that this dot belongs to
            a, b = todo.pop()
            for c, e in ((a + 1, b), (a - 1, b), (a, b + 1), (a, b - 1)):
                if 0 <= c < left.shape[0] and 0 <= e < left.shape[1] and left[c, e] and not seen[c, e]:
                    seen[c, e] = True
                    todo.append((c, e))
        left &= ~seen
        rows, columns = np.flatnonzero(seen.any(1)), np.flatnonzero(seen.any(0))
        y0, y1, x0, x1 = rows[0], rows[-1] + 1, columns[0], columns[-1] + 1
        if min(y1 - y0, x1 - x0) < 20:
            continue
        cell = gray[y0:y1, x0:x1]
        for turn in range(4):   # turned back counter-clockwise until the squares can be read
            number = _name(np.rot90(cell, turn))
            if number:
                found.append(Placed(number, tuple(float(v / scale) for v in (x0, y0, x1, y1)), turn * 90))
                break
    return sorted(found, key=lambda p: (round(p.box[1] / 40), p.box[0]))


def paper(path):
    """[(width, height, [Placed, ...]), ...] for every side that was printed."""
    return [(*page.get_size(), side(page)) for page in pypdfium2.PdfDocument(path)]


def numbers(path):
    return [[p.number for p in row] for _, _, row in paper(path)]


# What must come out, worked out by hand from the approved design. () is an empty side.
BOOKLET = {   # (pages, bound on): the sides in the order front, back, front, back
    (8, "left"): [(8, 1), (2, 7), (6, 3), (4, 5)],
    (8, "right"): [(1, 8), (7, 2), (3, 6), (5, 4)],
    (5, "left"): [(1,), (2,), (3,), (4, 5)],
    (4, "left"): [(4, 1), (2, 3)],
    (1, "left"): [(1,), ()],
}
SEVERAL = {   # pages on a side: (columns, rows) on portrait and on landscape paper
    2: ((1, 2), (2, 1)), 4: ((2, 2), (2, 2)), 6: ((2, 3), (3, 2)), 9: ((3, 3), (3, 3)),
}
SETS = {   # 3 pages, 2 sets, on both sides or not, set by set or not
    (True, True): [(1,), (2,), (3,), (), (1,), (2,), (3,)],
    (True, False): [(1,), (2,), (1,), (2,), (3,), (), (3,)],
    (False, True): [(1,), (2,), (3,), (1,), (2,), (3,)],
    (False, False): [(1,), (1,), (2,), (2,), (3,), (3,)],
}
BACKWARDS = {True: [(3,), (), (1,), (2,)], False: [(3,), (2,), (1,)]}   # 3 pages from the last, on both sides or not
