"""Finding the font that looks most like the letters in a picture."""
from collections import Counter
from functools import lru_cache
from itertools import accumulate

import pymupdf

from .fonts import Catalogue
from .writer import Run, measure, shape

# Shapes found in most documents: with and without loops, with and without feet.
FAMILIES = ("Sarabun", "Kinnari", "Norasi", "Loma", "Garuda", "Prompt", "Kanit")
SMALLER = 3        # the pictures are compared at this part of their size
SURE_AFTER = 4     # lines of text
TELLING = 8        # letters; shorter lines don't tell much
JUDGED = 4         # letters; shorter lines are taken for regular
# Weights: 0 is as heavy as the regular letters of the font, 1 as its bold ones.
USUAL_WEIGHT = 1.9
BOLD_WEIGHT = 2.2
HEAVIER = 0.5
ALIKE = 1.25


class Lookalikes:
    """Tells the look of one line after another. A page mostly has one font, so the first lines help the later ones."""

    def __init__(self):
        self._catalogue = Catalogue()
        self._differences, self._lines = Counter(), 0
        self._weights = []  # how heavy the lines so far were

    def look(self, picture, words, base) -> dict:
        """The family, weight and size, in dots, of words, [(text, box), …], that stand on the row base."""
        chosen = [_Sample(self._catalogue, picture, text, box, base) for text, box in
                  sorted(words, key=lambda word: word[1].x0 - word[1].x1)[:2]]
        letters = sum(len(text) for text, _ in words)
        if letters >= TELLING and self._lines < SURE_AFTER:
            self._vote(chosen, letters)
        family = self._usual()
        bold = self._is_bold(chosen, family, letters)
        return {"family": family, "bold": bold, "size": self._size(words, family, bold)}

    def _size(self, words, family, bold) -> float:
        """The size of most letters, by the width and the height of their words. Where the two differ much, something else
        was taken for letters, such as a row of dots."""
        sizes = [((box.x1 - box.x0) / max(0.1, _width(self._catalogue, text, family, bold)),
                  (box.y1 - box.y0) / _height(self._catalogue, text, family, bold), len(text)) for text, box in words]
        sure = [(by_width, letters) for by_width, by_height, letters in sizes if 1 / ALIKE < by_width / by_height < ALIKE]
        return _middle(sure or [(by_height, letters) for _, by_height, letters in sizes])

    def _vote(self, samples, letters):
        self._lines += 1
        for family in FAMILIES:
            self._differences[family] += letters * min(sum(sample.difference(family, bold) for sample in samples)
                                                       for bold in (False, True))

    def _is_bold(self, samples, family, letters) -> bool:
        """Scanning makes all letters heavier, so bold is what is clearly heavier than the other lines."""
        if letters < JUDGED:
            return False
        weight = sum(sample.weight(family) for sample in samples) / len(samples)
        self._weights.append(weight)
        usual = min(sorted(self._weights)[len(self._weights) // 2], USUAL_WEIGHT)
        return weight > max(BOLD_WEIGHT, usual + HEAVIER)

    def _usual(self) -> str:
        """The family that has differed the least so far."""
        return min(FAMILIES, key=self._differences.__getitem__)


class _Sample:
    """A word in a picture, to be compared with the same word in a font."""

    def __init__(self, catalogue, picture, text, box, base):
        self._catalogue, self._text, self._base = catalogue, text, base - box.y0
        self._width, self._height = box.x1 - box.x0, box.y1 - box.y0
        self._small = max(1, self._width // SMALLER), max(1, self._height // SMALLER)
        self._dots = _smaller(picture.cut(box), self._width, self._height, *self._small)

    def _in_font(self, family, bold) -> bytes:
        size = self._width / max(0.1, _width(self._catalogue, self._text, family, bold))
        glyphs, _ = shape(self._catalogue, [Run(self._text, family, size, bold=bold)])
        return _drawn(glyphs, self._base, self._width, self._height, *self._small)

    def difference(self, family, bold) -> float:
        """How much it differs from the font, from 0 to 255."""
        return sum(abs(a - b) for a, b in zip(self._in_font(family, bold), self._dots)) / len(self._dots)

    def weight(self, family) -> float:
        """How much ink it has: 0 is as much as the regular weight, 1 as much as bold."""
        regular, bold = (_ink(self._in_font(family, bold)) for bold in (False, True))
        return (_ink(self._dots) - regular) / max(1, bold - regular)


def _ink(dots) -> int:
    return 255 * len(dots) - sum(dots)


def _width(catalogue, text, family, bold) -> float:
    """The width of text at size 1."""
    return measure(catalogue, [Run(text, family, 100, bold=bold)]) / 100


@lru_cache(maxsize=1024)
def _height(catalogue, text, family, bold) -> float:
    """The height of the ink of text at size 1."""
    dots = 24
    wide = max(1, round(dots * _width(catalogue, text, family, bold)))
    glyphs, _ = shape(catalogue, [Run(text, family, dots, bold=bold)])
    drawn = _drawn(glyphs, 2 * dots, wide, 3 * dots, wide, 3 * dots)
    inked = [y for y in range(3 * dots) if min(drawn[y * wide:(y + 1) * wide]) < 128]
    return (inked[-1] + 1 - inked[0]) / dots if inked else 1.0


def _middle(weighted) -> float:
    """The value with as much weight below as above it."""
    weighted = sorted(weighted)
    half = sum(weight for _, weight in weighted) / 2
    sums = accumulate(weight for _, weight in weighted)
    return next(value for (value, _), below in zip(weighted, sums) if below >= half)


def _drawn(parts, base, width, height, wide, high) -> bytes:
    """Letters that stand on the row base of a white picture. It is made smaller at once, to wide and high."""
    mupdf = pymupdf.mupdf
    picture = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, wide, high), False)
    picture.clear_with(255)
    device = mupdf.fz_new_draw_device(mupdf.FzMatrix(wide / width, 0, 0, high / height, 0, 0), picture.this)
    for part in parts:
        text, font = mupdf.fz_new_text(), _font(part.face.path, part.face.index)
        for glyph in part.glyphs:
            place = mupdf.FzMatrix(part.size, 0, 0, -part.size, glyph.x, base - glyph.y)
            mupdf.fz_show_glyph(text, font, place, glyph.gid, 0, 0, 0, mupdf.FZ_BIDI_LTR, mupdf.FZ_LANG_UNSET)
        mupdf.fz_fill_text(device, text, mupdf.FzMatrix(), mupdf.fz_device_gray(), [0.0], 1.0, mupdf.FzColorParams())
    mupdf.fz_close_device(device)
    return bytes(picture.samples)


@lru_cache(maxsize=64)
def _font(path, index):
    return pymupdf.mupdf.fz_new_font_from_file(None, path, index, 0)


def _smaller(dots, width, height, wide, high) -> bytes:
    grey = pymupdf.Pixmap(pymupdf.csGRAY, width, height, dots, False)
    dots = bytes(pymupdf.Pixmap(grey, wide, high).samples)
    dark, light = min(dots), max(dots)
    return dots.translate(_stretched(dark, light))


@lru_cache(maxsize=256)
def _stretched(dark, light) -> bytes:
    """Makes the darkest dot black and the lightest white, for ink and paper of any colour."""
    span = max(1, light - dark)
    return bytes(min(255, max(0, (level - dark) * 255 // span)) for level in range(256))
