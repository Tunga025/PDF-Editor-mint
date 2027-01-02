"""Joins the pieces of a line that an edit has left apart: a new word is drawn after everything else on its page."""
import re

import pymupdf

OWN_TAG = "PEM"                 # begins the names of the fonts that this program puts into a file
_OWN_FONT = re.compile(OWN_TAG + r"[A-Z]{3}\+")
SPACED, UNSPACED = 0.6, 0.3     # ems; the widest gap inside a line, with and without a space beside it
OVERLAP = -0.3

pymupdf.TOOLS.set_subset_fontnames(True)  # else MuPDF leaves the tags out


def mended(rows) -> list:
    """rows, each {"dir": …, "spans": [...], …}, with the pieces of a line in one row, where the older part of it was."""
    rows = list(rows)
    for piece in [row for row in rows if _is_own(row)]:
        if not any(row is piece for row in rows):
            continue  # it has been joined to another one
        for before in (True, False):
            other = _neighbour(piece, rows, before)
            if other is not None:
                piece = _join(rows, other, piece) if before else _join(rows, piece, other)
    return rows


def extent(spans, dx, dy) -> tuple:
    """Where spans begin and end along the writing direction."""
    ends = [x * dx + y * dy for s in spans for c in s["chars"] if c["bbox"]
            for x in (c["bbox"][0], c["bbox"][2]) for y in (c["bbox"][1], c["bbox"][3])]
    return min(ends), max(ends)


def is_own(font) -> bool:
    """Whether this program has put the font of this name into the file."""
    return bool(_OWN_FONT.match(font))


def _is_own(row) -> bool:
    return any(is_own(span["font"]) for span in row["spans"])


def _neighbour(piece, rows, before):
    """The row that continues piece, nearest before or after it."""
    gaps = []
    for row in rows:
        if row is piece or row["dir"] != piece["dir"] or row.get("note") != piece.get("note"):
            continue
        gap = _gap(row, piece) if before else _gap(piece, row)
        if gap is not None:
            gaps.append((abs(gap), len(gaps), row))
    return min(gaps)[2] if gaps else None


def _gap(first, second) -> float | None:
    """The distance between two rows when they read as one line, else None."""
    dx, dy = first["dir"]
    if abs(abs(dx) + abs(dy) - 1) > 0.01:
        return None
    last, following = _written(first)[-1], _written(second)[0]
    size = max(last["size"], following["size"])
    drop = (following["origin"][0] - last["origin"][0]) * -dy + (following["origin"][1] - last["origin"][1]) * dx
    if abs(drop) > 0.15 * size or min(last["size"], following["size"]) < 0.5 * size:
        return None
    gap = extent(second["spans"], dx, dy)[0] - extent(first["spans"], dx, dy)[1]
    return gap if OVERLAP * size < gap < (SPACED if _has_space(last, following) else UNSPACED) * size else None


def _written(row) -> list:
    return [span for span in row["spans"] if any(char["bbox"] for char in span["chars"])]


def _has_space(last, following) -> bool:
    return last["chars"][-1]["c"].isspace() or following["chars"][0]["c"].isspace()


def _join(rows, first, second) -> dict:
    last, following = _written(first)[-1], _written(second)[0]
    apart = _gap(first, second) > 0.15 * following["size"] and not _has_space(last, following)
    between = [{**following, "chars": [{"c": " ", "bbox": None}]}] if apart else []
    stays, goes = (second, first) if _is_own(first) and not _is_own(second) else (first, second)
    joined = {**stays, "spans": [*first["spans"], *between, *second["spans"]]}
    rows[next(n for n, row in enumerate(rows) if row is stays)] = joined
    del rows[next(n for n, row in enumerate(rows) if row is goes)]
    return joined
