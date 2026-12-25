"""Clearing letters that belong to a picture, and covering text that can't be removed. Ruled lines beside them stay whole."""
import math

import pymupdf

from . import ruling

AROUND = 32         # points looked at around the letters, enough to tell a ruled line from a letter
LONGEST = 20        # points; no straight stroke of a letter is longer, except in headlines
THICKEST = 3        # points
CLEAR = 1.5         # points left free before something else on the page
EDGE = 0.45         # points; letters in pictures have soft edges
ABOVE = 0.9         # points of soft edge above and below, where no letter of the same line is near
FINE = 4            # dots for each point
MOST_DOTS = 6_000_000


def clear(document, pno, boxes, read, text_too=False):
    """Remove the letters in boxes from the pictures and shapes of a page, and with text_too also from its text.

    read are the boxes that lie close around their ink.
    """
    areas = [_with_edge(box) if box in read else box for box in boxes]
    colored = {}
    for area, rules in _with_rules(document, pno, areas):
        color = tuple(v / 255 for v in document.background(pno, area))
        colored.setdefault(color, []).extend(_outside(area, rules))
    from .document import redact
    for color, parts in colored.items():
        with document.flat(pno) as page:
            redact(page, parts, color, images=pymupdf.PDF_REDACT_IMAGE_PIXELS,
                   graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED, text=pymupdf.PDF_REDACT_TEXT_REMOVE if text_too else pymupdf.PDF_REDACT_TEXT_NONE)


def cover(document, pno, boxes):
    """Draw over boxes in the colour of the paper. What was there stays in the file."""
    for area, rules in _with_rules(document, pno, boxes):
        color = tuple(v / 255 for v in document.background(pno, area))
        with document.flat(pno) as page:
            page.wrap_contents()
            for part in _outside(area, rules):
                page.draw_rect(pymupdf.Rect(part), color=None, fill=color)


def slide(document, pno, boxes, shift):
    """Move the part of a picture inside boxes."""
    area = _with_edge(_union(boxes))
    scale = _scale(area, FINE)
    width, height, _, dots = document.render(pno, scale, area, highlights=False)
    x0, y0 = math.floor(area[0] * scale) / scale, math.floor(area[1] * scale) / scale
    place = pymupdf.Rect(x0, y0, x0 + width / scale, y0 + height / scale) + (*shift, *shift)
    clear(document, pno, boxes, boxes)
    with document.flat(pno) as page:
        page.insert_image(place, pixmap=pymupdf.Pixmap(pymupdf.csRGB, width, height, dots, False), keep_proportion=False)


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


def _with_edge(box) -> tuple:
    return box[0] - EDGE, box[1] - ABOVE, box[2] + EDGE, box[3] + ABOVE


def _union(boxes) -> tuple:
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)


def _with_rules(document, pno, areas):
    """Yield each area with the ruled lines that touch it, all in points."""
    wide, high, _ = document.geometry(pno)
    x0, y0, x1, y1 = _wider(_union(areas), AROUND)
    region = max(0, x0), max(0, y0), min(wide, x1), min(high, y1)
    scale = _scale(region, FINE)
    width, height, stride, dots = document.render(pno, scale, region)
    grey = dots[1::3]  # green is close to what the eye takes for brightness
    dark = ruling.ink(grey, ruling.dark_level(grey))
    left, top = math.floor(region[0] * scale), math.floor(region[1] * scale)
    strokes = ruling.ruled_lines(dark, width, height, round(LONGEST * scale), math.ceil(THICKEST * scale))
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
