"""Clearing letters that belong to a picture, and covering text that can't be removed. Ruled lines beside them stay whole."""
import math
import re

import pymupdf

from . import inkparts, ruling

AROUND = 32         # points looked at around the letters, enough to tell a ruled line from a letter
LONGEST = 20        # points; no straight stroke of a letter is longer, except in headlines:
LONGEST_PART = 0.7  # there it is no longer than this part of their height
THICKEST = 3        # points
CLEAR = 1.5         # points left free before something else on the page
EDGE = 0.45         # points; letters in pictures have soft edges
SOFT = 0.75         # points kept around the marks of other lines; a coarse picture loses whole dots of its own
ABOVE = 0.9         # points of soft edge above and below, if no letter of another line is that near
PAPER_LIKE = 24     # differences from the colour of the paper up to this are none
FULL_INK = 90       # from this difference on a dot is all ink
LOW = 0.35          # how far below the letters an underline lies, as a part of their height
FINE = 4            # dots for each point
MOST_DOTS = 6_000_000
_KEPT = re.compile(b"\1+")


def clear(document, pno, boxes, read, text_too=False, lines=()):
    """Remove the letters in boxes from the pictures and shapes of a page, and with text_too also from its text.

    read are the boxes that lie close around their ink. lines are the lines of text there, the one with the boxes
    first, each as scans.ReadLine.place tells it: what belongs to the others stays.
    """
    colored = {}
    for area, keep in _what_to_keep(document, pno, boxes, read, lines):
        color = tuple(v / 255 for v in document.background(pno, area))
        colored.setdefault(color, []).extend(_outside(area, keep))
    from .document import redact
    for color, parts in colored.items():
        with document.flat(pno) as page:
            redact(page, parts, color, images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                   graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=pymupdf.PDF_REDACT_TEXT_REMOVE if text_too else pymupdf.PDF_REDACT_TEXT_NONE)


def _what_to_keep(document, pno, boxes, read, lines) -> list:
    """[(area, the parts of it that have to stay), …] for letters inside boxes, and for the line drawn under them."""
    areas = [_with_edge(document, pno, box) if box in read else box for box in boxes]
    ruled = list(_with_rules(document, pno, areas))
    under = {rule for _, rules in ruled for rule in rules if _is_underline(rule, _union(boxes))} if read else set()
    out = [(area, [rule for rule in rules if rule not in under] + _ink_of_others(document, pno, area, lines))
           for area, rules in ruled]
    return out + [(rule, []) for rule in _whole_underlines(document, pno, boxes)] if read else out


def _whole_underlines(document, pno, boxes) -> list:
    x0, y0, x1, y1 = _union(boxes)
    low = x0 - CLEAR, y0, x1 + CLEAR, y1 + LOW * (y1 - y0)
    return [rule for _, rules in _with_rules(document, pno, [low]) for rule in rules if _is_underline(rule, (x0, y0, x1, y1))
            and rule[0] > low[0] + 0.1 and rule[2] < low[2] - 0.1]


def _is_underline(rule, letters) -> bool:
    """Whether a ruled line belongs to the letters above it: those of tables are wider."""
    x0, y0, x1, y1 = letters
    flat = rule[2] - rule[0] > rule[3] - rule[1]
    return flat and x0 - CLEAR < rule[0] and rule[2] < x1 + CLEAR and (y0 + y1) / 2 < rule[1] < y1 + LOW * (y1 - y0)


def _ink_of_others(document, pno, area, lines) -> list:
    """The places in an area that hold marks of the lines above and below."""
    cores = [_core(line, (area[0] + area[2]) / 2) for line in lines]
    near = [n for n, core in enumerate(cores) if n and _is_other_row(core, cores[0])
            and core[0] - inkparts.OVER * core[2] < area[3] and core[1] + inkparts.UNDER * core[2] > area[1]]
    if not near:
        return []
    flat = [lines[n][3] for n in (0, *near)]
    near = [cores[n] for n in near]
    wide, high, _ = document.geometry(pno)
    seen = (max(0, area[0] - cores[0][2]), max(0, min(area[1], *(core[0] for core in near))),
            min(wide, area[2] + cores[0][2]), min(high, max(area[3], *(core[1] for core in near))))
    scale = _scale(seen, FINE)
    width, height, stride, dots = document.render(pno, scale, seen, highlights=False)
    grey = b"".join(dots[y * stride + 1:y * stride + 3 * width:3] for y in range(height))
    dark = ruling.ink(grey, ruling.dark_level(grey))
    left, top = math.floor(seen[0] * scale), math.floor(seen[1] * scale)
    pieces = inkparts.parts(dark, width, ruling.Box(0, 0, width, height))
    rows = [(first * scale - top, end * scale - top, size * scale) for first, end, size in (cores[0], *near)]

    def reaches_below(n, box):
        middle = (left + (box.x0 + box.x1) / 2) / scale
        return not any(x0 < middle < x1 for x0, x1 in flat[n])

    owners = inkparts.share(pieces, rows, reaches_below=reaches_below)
    kept = [piece for piece, owner in zip(pieces, owners) if owner and _overlap(_in_points(piece.box, left, top, scale), area)]
    own = [piece for piece, owner in zip(pieces, owners) if not owner]
    return [_in_points(ruling.Box(a, y, b, y + 1), left, top, scale)
            for y, a, b in _with_soft_edges(kept, own, width, height, math.ceil(SOFT * scale))]


def _with_soft_edges(kept, own, width, height, edge) -> list:
    """The runs (row, first, end) of the kept pieces and of the dots around them that aren't ink of the own ones."""
    rows = {}
    for y, a, b in (run for piece in kept for run in piece.runs):
        for row in range(max(0, y - edge), min(height, y + edge + 1)):
            aside = edge - abs(row - y)
            start, end = max(0, a - aside), min(width, b + aside)
            rows.setdefault(row, bytearray(width))[start:end] = b"\1" * (end - start)
    for y, a, b in (run for piece in own for run in piece.runs):
        if y in rows:
            rows[y][a:b] = bytes(b - a)
    return [(y, *found.span()) for y, dots in rows.items() for found in _KEPT.finditer(dots)]


def _overlap(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _is_other_row(core, own) -> bool:
    """A line may have been read in several pieces, which stand beside each other."""
    return abs(core[1] - own[1]) > 0.5 * min(core[2], own[2])


def _core(line, x) -> tuple:
    """(top, bottom, size) of the small letters of a line at a place along it."""
    (x0, y0), (dx, dy), size, _ = line
    base = y0 + (x - x0) * dy / dx if abs(dx) > 0.9 else math.inf
    return base - 0.5 * size, base, size


def cover(document, pno, boxes):
    """Draw over boxes in the colour of the paper. What was there stays in the file."""
    for area, rules in _with_rules(document, pno, boxes):
        color = tuple(v / 255 for v in document.background(pno, area))
        with document.flat(pno) as page:
            page.wrap_contents()
            for part in _outside(area, rules):
                page.draw_rect(pymupdf.Rect(part), color=None, fill=color)


def slide(document, pno, boxes, shift, lines=()):
    """Move the letters inside boxes, which lie in pictures. Only their ink moves, so nothing near them is covered."""
    parts = _with_gaps(boxes)
    pieces = [_cut_out(document, pno, area, keep) for area, keep in _what_to_keep(document, pno, parts, parts, lines)]
    clear(document, pno, parts, parts, lines=lines)
    with document.flat(pno) as page:
        for place, ink, mask in pieces:
            page.insert_image(place + (*shift, *shift), stream=ink, mask=mask, keep_proportion=False)


def _with_gaps(boxes) -> list:
    """The boxes of words side by side, and what lies between them, where there may be ink that wasn't read."""
    gaps = [(a[2], max(a[1], b[1]), b[0], min(a[3], b[3])) for a, b in zip(boxes, boxes[1:])]
    return [*boxes, *(gap for gap in gaps if gap[2] - gap[0] > 2 * EDGE and gap[3] - gap[1] > 2 * ABOVE)]


def _cut_out(document, pno, area, keep) -> tuple:
    """(place, picture of an area, mask that leaves out the paper and what has to stay where it is)"""
    scale = _scale(area, FINE)
    width, height, stride, dots = document.render(pno, scale, area, highlights=False)
    paper = document.background(pno, area)
    far = [bytes(min(255, max(0, abs(value - part) - PAPER_LIKE) * 255 // (FULL_INK - PAPER_LIKE)) for value in range(256)) for part in paper]
    rows = [dots[y * stride:y * stride + 3 * width] for y in range(height)]
    mask = bytearray(b"".join(bytes(map(max, *(row[n::3].translate(far[n]) for n in range(3)))) for row in rows))
    left, top = math.floor(area[0] * scale), math.floor(area[1] * scale)
    for box in keep:
        part = _in_dots(box, left, top, scale)
        first, last = min(width, max(0, part.x0)), min(width, max(0, part.x1))
        for y in range(max(0, part.y0), min(height, part.y1)):
            mask[y * width + first:y * width + last] = bytes(last - first)
    x0, y0 = left / scale, top / scale
    ink = pymupdf.Pixmap(pymupdf.csRGB, width, height, b"".join(rows), False)
    return (pymupdf.Rect(x0, y0, x0 + width / scale, y0 + height / scale), ink.tobytes("png"),
            pymupdf.Pixmap(pymupdf.csGRAY, width, height, bytes(mask), False).tobytes("png"))


def free_room(document, pno, item, wanted) -> float:
    """How far item can grow along its line, up to wanted, before it meets the edge of the page or something drawn there."""
    dx, dy = item.direction
    if abs(dx) + abs(dy) > 1.01:
        return wanted
    wide, high, _ = document.geometry(pno)
    x0, y0, x1, y1 = item.places and _union(item.places) or item.bbox
    inset = 0.2 * (y1 - y0 if dx else x1 - x0)  # the marks of the lines above and below don't count
    reach = wanted + CLEAR
    strip = {(1, 0): (x1, y0 + inset, x1 + reach, y1 - inset), (-1, 0): (x0 - reach, y0 + inset, x0, y1 - inset),
             (0, 1): (x0 + inset, y1, x1 - inset, y1 + reach), (0, -1): (x0 + inset, y0 - reach, x1 - inset, y0)}[round(dx), round(dy)]
    seen = max(0, strip[0]), max(0, strip[1]), min(wide, strip[2]), min(high, strip[3])
    if seen[2] - seen[0] < 1 or seen[3] - seen[1] < 1:
        return 0.0
    paper = document.background(pno, item.bbox)
    scale = 2
    width, height, stride, dots = document.render(pno, scale, seen)
    slices = ([dots[y * stride + 3 * x:y * stride + 3 * x + 3] for y in range(height)] for x in range(width)) if dx else (
        [dots[y * stride + 3 * x:y * stride + 3 * x + 3] for x in range(width)] for y in range(height))
    slices = list(slices) if dx + dy > 0 else list(slices)[::-1]
    first = next((n for n, line in enumerate(slices) if n >= scale and any(_far(dot, paper) for dot in line)), len(slices))
    return max(0.0, min(wanted, first / scale - CLEAR))


def _far(color, other) -> bool:
    return sum(abs(a - b) for a, b in zip(color, other)) > 180


def ink_color(document, pno, box) -> tuple:
    """The colour of the letters in a box, each part from 0 to 1."""
    paper = document.background(pno, box)
    width, height, _, dots = document.render(pno, _scale(box, 3), box)
    pairs = [(abs(r - paper[0]) + abs(g - paper[1]) + abs(b - paper[2]), (r, g, b))
             for r, g, b in zip(dots[::3], dots[1::3], dots[2::3])]
    strongest = max((far for far, _ in pairs), default=0)
    if strongest < 60:
        return 0.0, 0.0, 0.0
    inked = [color for far, color in pairs if far > 0.8 * strongest]
    return tuple(sorted(color[n] for color in inked)[len(inked) // 2] / 255 for n in range(3))


def _scale(area, wanted) -> float:
    return min(wanted, math.sqrt(MOST_DOTS / max(1.0, (area[2] - area[0]) * (area[3] - area[1]))))


def _wider(box, by) -> tuple:
    return box[0] - by, box[1] - by, box[2] + by, box[3] + by


def _with_edge(document, pno, box) -> tuple:
    """A box around ink with the soft edges of its letters, but without the ink of the lines above and below."""
    wide, high, _ = document.geometry(pno)
    x0, y0, x1, y1 = box[0] - EDGE, box[1], box[2] + EDGE, box[3]
    seen = max(0, x0), max(0, y0 - ABOVE), min(wide, x1), min(high, y1 + ABOVE)
    if seen[2] - seen[0] < 0.5 or seen[3] - seen[1] < 0.5:
        return x0, y0, x1, y1
    scale = _scale(seen, 2 * FINE)
    width, height, stride, dots = document.render(pno, scale, seen, highlights=False)
    darkest = [min(dots[y * stride + 1:y * stride + 3 * width:3]) for y in range(height)]
    first, last = min(height, round((y0 - seen[1]) * scale)), max(0, round((y1 - seen[1]) * scale))
    return x0, y0 - _fading(darkest[:first][::-1]) / scale, x1, y1 + _fading(darkest[last:]) / scale


def _fading(rows) -> int:
    """How many rows, away from the letters, only get lighter. When it gets darker again, another line begins."""
    return next((n for n, (row, after) in enumerate(zip(rows, rows[1:]), 1) if after < row - PAPER_LIKE), len(rows))


def _union(boxes) -> tuple:
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _with_rules(document, pno, areas):
    """Yield each area with the ruled lines that touch it, all in points."""
    wide, high, _ = document.geometry(pno)
    longest = max(LONGEST, *(LONGEST_PART * min(area[2] - area[0], area[3] - area[1]) for area in areas))
    x0, y0, x1, y1 = _wider(_union(areas), max(AROUND, 1.2 * longest))
    region = max(0, x0), max(0, y0), min(wide, x1), min(high, y1)
    scale = _scale(region, FINE)
    width, height, stride, dots = document.render(pno, scale, region)
    grey = dots[1::3]  # green is close to what the eye takes for brightness
    dark = ruling.ink(grey, ruling.dark_level(grey))
    left, top = math.floor(region[0] * scale), math.floor(region[1] * scale)
    strokes = ruling.ruled_lines(dark, width, height, round(longest * scale), math.ceil(THICKEST * scale))
    for area in areas:
        yield area, [_in_points(box, left, top, scale) for box in ruling.joined(strokes, _in_dots(area, left, top, scale))]


def _in_dots(area, left, top, scale) -> ruling.Box:
    return ruling.Box(math.floor(area[0] * scale) - left, math.floor(area[1] * scale) - top,
                      math.ceil(area[2] * scale) - left, math.ceil(area[3] * scale) - top)


def _in_points(box, left, top, scale) -> tuple:
    """A ruled line with its soft edges."""
    return (box.x0 + left - 1) / scale, (box.y0 + top - 1) / scale, (box.x1 + left + 1) / scale, (box.y1 + top + 1) / scale


def _outside(area, rules) -> list:
    """What is left of an area without the ruled lines."""
    parts = [area]
    for rule in rules:
        parts = [piece for part in parts for piece in _without(part, rule)]
    return [part for part in parts if part[2] - part[0] > 0.2 and part[3] - part[1] > 0.2]


def _without(part, rule) -> list:
    x0, y0, x1, y1 = part
    a, b, c, d = max(x0, rule[0]), max(y0, rule[1]), min(x1, rule[2]), min(y1, rule[3])
    if a >= c or b >= d:
        return [part]
    pieces = [(x0, y0, x1, b), (x0, d, x1, y1), (x0, b, a, d), (c, b, x1, d)]
    return [piece for piece in pieces if piece[2] > piece[0] and piece[3] > piece[1]]
