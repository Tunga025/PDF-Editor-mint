"""Finding the font that looks most like the letters in a picture."""
from collections import Counter
from functools import lru_cache

import pymupdf

from .fonts import Catalogue
from .writer import Run, measure, write_lines

# Shapes found in most documents: with and without loops, with and without feet.
FAMILIES = ("Sarabun", "Kinnari", "Norasi", "Loma", "Garuda", "Prompt", "Kanit")
SMALLER = 3        # the pictures are compared at this part of their size
SURE_AFTER = 4     # lines of text
TELLING = 8        # letters; shorter lines don't tell much


class Lookalikes:
    """Tells the look of one line after another. A page mostly has one font, so the first lines help the later ones."""

    def __init__(self):
        self._catalogue = Catalogue()
        self._differences, self._lines = Counter(), 0

    def look(self, picture, words, base) -> dict:
        """The family, weight and size, in dots, of words, [(text, box), …], that stand on the row base."""
        chosen = sorted(words, key=lambda word: word[1].x0 - word[1].x1)[:2]
        letters = sum(len(text) for text, _ in words)
        families = (self._usual(),) if self._lines >= SURE_AFTER or self._lines and letters < TELLING else FAMILIES
        found = {(family, bold): sum(self._difference(picture, word, base, family, bold) for word in chosen)
                 for family in families for bold in (False, True)}
        if len(families) > 1:
            self._lines += letters >= TELLING
            for family in families:
                self._differences[family] += letters * min(found[family, False], found[family, True])
        family = self._usual()
        bold = found[family, True] < found[family, False]
        inked = sum(box.x1 - box.x0 for _, box in words)
        return {"family": family, "bold": bold,
                "size": inked / max(0.1, sum(self._width(text, family, bold) for text, _ in words))}

    def _usual(self) -> str:
        """The family that has differed the least so far."""
        return min(FAMILIES, key=self._differences.__getitem__)

    def _width(self, text, family, bold):
        return measure(self._catalogue, [Run(text, family, 100, bold=bold)]) / 100

    def _difference(self, picture, word, base, family, bold) -> float:
        """How much a word in this font differs from its picture, from 0 to 255."""
        text, box = word
        wide, high = max(1, (box.x1 - box.x0) // SMALLER), max(1, (box.y1 - box.y0) // SMALLER)
        size = (box.x1 - box.x0) / max(0.1, self._width(text, family, bold))
        theirs = _smaller(picture.cut(box), box.x1 - box.x0, box.y1 - box.y0, wide, high)
        with pymupdf.open() as doc:
            page = doc.new_page(width=box.x1 - box.x0, height=box.y1 - box.y0)
            write_lines(self._catalogue, page, [((0, base - box.y0), [Run(text, family, size, bold=bold)], 0)])
            scale = pymupdf.Matrix(wide / page.rect.width, high / page.rect.height)
            ours = page.get_pixmap(matrix=scale, colorspace=pymupdf.csGRAY, alpha=False)
        if len(ours.samples) != len(theirs):
            return 255.0
        return sum(abs(a - b) for a, b in zip(ours.samples, theirs)) / len(theirs)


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
