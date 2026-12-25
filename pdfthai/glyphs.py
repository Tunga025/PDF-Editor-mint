"""Taking single letters out of a page's drawing, or moving them, while all else stays as the file has it."""
import re

import pymupdf

from .contentfilter import filter_page

ENOUGH = 0.4    # part of the letters that has to be found; some files draw one letter with several glyphs, or the reverse


class _GlyphFilter(pymupdf.mupdf.PdfSanitizeFilterOptions2):
    """Drops the glyphs of some strips from a page, wherever they are drawn, and nothing else."""

    def __init__(self, strips, to_page):
        super().__init__()
        self.use_virtual_text_filter()
        self.strips, self.to_page, self.found = strips, to_page, 0

    def text_filter(self, _ctx, _ucs, _count, trm, ctm, *_):
        return int(self._is_chosen(trm, ctm))

    def _is_chosen(self, trm, ctm) -> bool:
        m = (pymupdf.Matrix(trm.a, trm.b, trm.c, trm.d, trm.e, trm.f)
             * pymupdf.Matrix(ctm.a, ctm.b, ctm.c, ctm.d, ctm.e, ctm.f) * self.to_page)
        size, along = abs(m.a * m.d - m.b * m.c) ** 0.5, (m.a * m.a + m.b * m.b) ** 0.5
        if not along or not any(s.owns(m.e, m.f, m.a / along, m.b / along, size) for s in self.strips):
            return False
        self.found += 1
        return True

    def found_enough(self) -> bool:
        return self.found >= ENOUGH * sum(len(s.origins) for s in self.strips)


class _GlyphFinder(_GlyphFilter):
    """Drops nothing, but notes for each glyph of the page whether it belongs to the strips."""

    def __init__(self, strips, to_page):
        super().__init__(strips, to_page)
        self.chosen = []

    def text_filter(self, _ctx, _ucs, _count, trm, ctm, *_):
        self.chosen.append(self._is_chosen(trm, ctm))
        return 0


class _OnlyGlyphs(pymupdf.mupdf.PdfSanitizeFilterOptions2):
    """Drops everything but some glyphs, and what clips them.

    It goes by what a finder noted, because MuPDF reports wrong places for glyphs that come after dropped ones.
    """

    def __init__(self, chosen):
        super().__init__()
        self.use_virtual_text_filter()
        self.use_virtual_culler()
        self._chosen = iter(chosen)
        mupdf = pymupdf.mupdf
        self._spared = {mupdf.FZ_CULL_GLYPH, mupdf.FZ_CULL_CLIP_PATH_DROP, mupdf.FZ_CULL_CLIP_PATH_FILL,
                        mupdf.FZ_CULL_CLIP_PATH_STROKE, mupdf.FZ_CULL_CLIP_PATH_FILL_STROKE}

    def text_filter(self, *_):
        return int(not next(self._chosen, False))

    def culler(self, _ctx, _box, kind):
        return int(kind not in self._spared)


def drop(doc, page, strips) -> bool:
    """Remove exactly the glyphs of strips. False when they were not found.

    Unlike redaction this spares other text that crosses them, such as a watermark.
    """
    chosen = _GlyphFilter(strips, page.transformation_matrix)
    filter_page(doc, page, chosen)
    return chosen.found_enough()


def move(doc, page, strips, shift) -> bool:
    """Move the glyphs of strips by shift, in points of the page as it is shown. False when they were not found."""
    with pymupdf.open() as other:  # the filter also changes patterns and masks, which other parts of the page may use
        other.insert_pdf(doc, from_page=page.number, to_page=page.number, links=False, annots=False, widgets=False)
        alone = other[0]
        alone.set_rotation(0)
        if alone.rect != page.rect:  # the file gives no proper size, and what is moved would be cut off
            return False
        finder = _GlyphFinder(strips, alone.transformation_matrix)
        drawn_letters = {xref: other.xref_stream(xref) for font in _fonts(alone) for xref in _drawings_of(other, font)}
        filter_page(other, alone, finder)
        filter_page(other, alone, _OnlyGlyphs(finder.chosen))
        for xref, drawing in drawn_letters.items():  # the filter takes the lines of these letters for lines of the page
            other.update_stream(xref, drawing)
        if not finder.found_enough() or not drop(doc, page, strips):
            return False
        known = doc.xref_length()
        page.show_pdf_page(page.rect + (*shift, *shift), other, 0)
    _share_font_files(doc, page, known)
    return True


def _fonts(page) -> list[int]:
    """The xrefs of the fonts of a page. Those that are written inside another object have none."""
    return [font[0] for font in page.get_fonts(full=True) if font[0]]


def _drawings_of(doc, font) -> list[int]:
    """The xrefs of the letters of a font that are little drawings of their own."""
    kind, value = doc.xref_get_key(font, "CharProcs")
    return [int(n) for n in re.findall(r"(\d+) 0 R", doc.xref_object(int(value.split()[0])) if kind == "xref" else value)]


def _share_font_files(doc, page, known):
    """Let the fonts that came in with moved glyphs, numbered from known on, use the font files that were there before."""
    files = [found for font in _fonts(page) for found in _font_files(doc, font)]
    old = {doc.xref_stream_raw(file): file for _, _, file in files if file < known}
    for owner, key, file in files:
        if file >= known and doc.xref_stream_raw(file) in old:
            doc.xref_set_key(owner, key, f"{old[doc.xref_stream_raw(file)]} 0 R")


def _font_files(doc, font):
    """Yield (xref of the descriptor, key, xref of the file) for a font."""
    kind, value = doc.xref_get_key(font, "DescendantFonts")
    inner = re.search(r"(\d+) 0 R", doc.xref_object(int(value.split()[0])) if kind == "xref" else value)
    descriptor = doc.xref_get_key(int(inner[1]) if inner else font, "FontDescriptor")
    for key in ("FontFile", "FontFile2", "FontFile3") if descriptor[0] == "xref" else ():
        owner = int(descriptor[1].split()[0])
        kind, value = doc.xref_get_key(owner, key)
        if kind == "xref":
            yield owner, key, int(value.split()[0])
