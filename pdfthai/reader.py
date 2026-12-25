"""Text of a page as a reader needs it: selecting, copying and searching."""
import re

import pymupdf

from . import thai

_DIGITS = {0x0E50 + i: str(i) for i in range(10)}


def _dependent(ch):
    n = ord(ch)
    return 0x0E30 < n < 0x0E3B or 0x0E46 < n < 0x0E4F or 0xF701 <= n <= 0xF71A and n != 0xF70F


def _is_thai(ch):
    return "\u0e01" <= ch <= "\u0e5b" or "\uf700" <= ch <= "\uf71a"


class PageText:
    """Characters of one page in reading order.

    rows: [(direction, block number, [(character, bbox, size), ...]), ...]
    Positions count characters through all the lines; a selection is a pair of positions.
    """

    def __init__(self, rows):
        self.lines, self.chars = [], []
        for direction, block, chars in _reading_order(rows):
            start = len(self.chars)
            self.chars += chars
            box = pymupdf.Rect(chars[0][1])
            for _, b, _ in chars:
                box = pymupdf.Rect(min(box.x0, b[0]), min(box.y0, b[1]), max(box.x1, b[2]), max(box.y1, b[3]))
            self.lines.append((start, len(self.chars), direction, block, box))
        self._index = None

    def __len__(self):
        return len(self.chars)

    def _snap(self, i, a, b):
        """Never separate a vowel or tone mark from its consonant."""
        while a < i < b and _dependent(self.chars[i][0]):
            i += 1
        return i

    def position(self, x, y):
        """The gap between characters that is nearest to a point."""
        if not self.lines:
            return 0

        def away(line):
            box = line[4]
            across = max(box.x0 - x, 0, x - box.x1)
            down = max(box.y0 - y, 0, y - box.y1)
            middle = abs(y - (box.y0 + box.y1) / 2) if abs(line[2][0]) > 0.5 else abs(x - (box.x0 + box.x1) / 2)
            return (across + 3 * down, middle)
        a, b, (dx, dy), _, _ = min(self.lines, key=away)
        want = x * dx + y * dy
        for i in range(a, b):
            box = self.chars[i][1]
            if want < ((box[0] + box[2]) * dx + (box[1] + box[3]) * dy) / 2:
                return self._snap(i, a, b)
        return b

    def on_text(self, x, y):
        return any(b.x0 <= x <= b.x1 and b.y0 <= y <= b.y1 for *_, b in self.lines)

    def word_at(self, x, y):
        if not self.on_text(x, y):
            return None
        def middle(line):
            box = line[4]
            return abs(y - (box.y0 + box.y1) / 2) if abs(line[2][0]) > 0.5 else abs(x - (box.x0 + box.x1) / 2)
        line = min((ln for ln in self.lines if ln[4].x0 <= x <= ln[4].x1 and ln[4].y0 <= y <= ln[4].y1), key=middle)
        text = "".join(c[0] for c in self.chars[line[0]:line[1]])
        dx, dy = line[2]
        want, under = x * dx + y * dy, line[0]
        for i in range(line[0], line[1]):
            box = self.chars[i][1]
            if min(box[0] * dx + box[1] * dy, box[2] * dx + box[3] * dy) <= want:
                under = i
        at = line[0]
        for piece in thai.segments(text):
            if at <= under < at + len(piece):
                return at, at + len(piece)
            at += len(piece)
        return None

    def rects(self, a, b):
        """One box for each line touched by the characters a..b."""
        out = []
        for start, end, (dx, dy), _, box in self.lines:
            i, j = max(a, start), min(b, end)
            if i >= j:
                continue
            boxes = [self.chars[k][1] for k in range(i, j)]
            r = [min(q[0] for q in boxes), min(q[1] for q in boxes), max(q[2] for q in boxes), max(q[3] for q in boxes)]
            if abs(dx) > 0.99:  # an even height along the line
                r[1], r[3] = box.y0, box.y1
            elif abs(dy) > 0.99:
                r[0], r[2] = box.x0, box.x1
            out.append(tuple(r))
        return out

    def text(self, a, b):
        out, before = [], None
        for line in self.lines:
            i, j = max(a, line[0]), min(b, line[1])
            if i >= j:
                continue
            piece = thai.normalize("".join(c[0] for c in self.chars[i:j])).rstrip()
            if before is not None:
                # Cells of one table row are parted by tabs, ready for a spreadsheet.
                out.append("\t" if _same_row(before, line) else "\n")
            out.append(piece)
            before = line
        return "".join(out)

    # -- searching -------------------------------------------------------

    def _searchable(self):
        if self._index is None:
            letters, places = [], []

            def add(raw, a, b):
                for ch in thai.normalize(raw).translate(_DIGITS):
                    low = ch.lower()
                    letters.append(low if len(low) == 1 else ch)
                    places.append((a, b))
            before = None
            for line in self.lines:
                start, end = line[0], line[1]
                if before is not None:
                    a, b = self.chars[start - 1][0], self.chars[start][0]
                    # Thai runs on from line to line without a space; English does not,
                    # except after a hyphen.
                    if not ((_is_thai(a) and _is_thai(b) or a == "-") and _next_line(before, line)):
                        add(" ", start - 1, start)
                i = start
                while i < end:
                    j = i + 1
                    while j < end and (_dependent(self.chars[j][0]) or self.chars[j][0] == "\u0e32"
                                       and any(c[0] in "\u0e4d\uf711" for c in self.chars[i:j])):
                        j += 1
                    add("".join(c[0] for c in self.chars[i:j]), i, j)
                    i = j
                before = line
            self._index = "".join(letters), places
        return self._index

    def find(self, pattern):
        """Every match as a pair of positions."""
        text, places = self._searchable()
        return [(places[m.start()][0], places[m.end() - 1][1]) for m in pattern.finditer(text) if m.end() > m.start()]


def search_pattern(query):
    """Match regardless of upper/lower case, Thai/Arabic digits and amount of space."""
    words = thai.normalize(query).translate(_DIGITS).lower().split()
    if not words:
        return None
    pattern = re.escape(words[0])
    for a, b in zip(words, words[1:]):
        # Spaces between Thai words are optional; without one, "in form" would find "inform".
        pattern += (r"\s*" if _is_thai(a[-1]) or _is_thai(b[0]) else r"\s+") + re.escape(b)
    return re.compile(pattern)


def _next_line(a, b):
    """Whether line b directly continues below line a."""
    if a[2] != b[2] or _same_row(a, b):
        return False
    (dx, dy), p, q = a[2], a[4], b[4]
    if abs(dx) > 0.5:
        step, height, apart = ((q.y0 + q.y1) - (p.y0 + p.y1)) / 2 * dx, p.y1 - p.y0, max(p.x0, q.x0) - min(p.x1, q.x1)
    else:
        step, height, apart = -((q.x0 + q.x1) - (p.x0 + p.x1)) / 2 * dy, p.x1 - p.x0, max(p.y0, q.y0) - min(p.y1, q.y1)
    return 0 < step < 1.8 * height and apart < 0


def _same_row(a, b):
    if a[2] != b[2]:
        return False
    flat = abs(a[2][0]) > 0.5
    p, q = ((a[4].y0, a[4].y1), (b[4].y0, b[4].y1)) if flat else ((a[4].x0, a[4].x1), (b[4].x0, b[4].x1))
    return min(p[1], q[1]) - max(p[0], q[0]) > 0.6 * min(p[1] - p[0], q[1] - q[0])


def _reading_order(rows):
    """Put text that was added to the file last (edited text) back in its place.

    A block moves up only when it lies wholly above an earlier block that it shares
    a column with, so the order of ordinary files, columns included, is kept.
    """
    blocks = []
    for direction, number, chars in rows:
        if not blocks or blocks[-1][0] != number:
            blocks.append((number, [], [1e9, 1e9, -1e9, -1e9]))
        blocks[-1][1].append((direction, number, chars))
        r = blocks[-1][2]
        for _, b, size in chars:
            mid = (b[1] + b[3]) / 2
            r[0], r[2] = min(r[0], b[0]), max(r[2], b[2])
            r[1], r[3] = min(r[1], mid - 0.2 * size), max(r[3], mid + 0.2 * size)
    out = []
    for block in blocks:
        r = block[2]
        at = len(out)
        if len(blocks) < 800:
            at = next((i for i, (_, _, q) in enumerate(out) if r[3] <= q[1] and r[0] < q[2] and q[0] < r[2]), at)
        out.insert(at, block)
    return [row for _, members, _ in out for row in members]
