"""The open PDF: reading text, editing it, arranging pages, undo and saving."""
import math
import os
import re
import tempfile
import unicodedata
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path

import pymupdf

from . import celltext, erasing, glyphs, highlights, misread, pagelinks, pagenotes, scans, signatures, tables, thai, underlines
from .additions import Additions
from .signatures import SIGNATURE
from .contentfilter import differs_outside, prepare, separate_annotations
from .language import tr
from .mending import extent, is_own, mended
from .reader import PageText, search_pattern
from .textitem import UNREADABLE, TextItem, Unit, around
from .writer import Run, measure, wrap, write_lines

IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp")
UNDO_BYTES = 400 * 1024 * 1024
HUGE_PICTURE = 100_000_000  # dots
SMALL_VIEW = 1500           # dots; a page with such a picture is never drawn with a shorter long side
RAISED = 0.4     # in ems; how far marks may stand from the baseline of their letters
LETTER = 0.7     # in ems; about the width of a wide letter
CELL_GAP = 0.22  # in ems; wider gaps without a space separate table cells
ENOUGH_TO_TELL = 40    # widths of text in ems after which the size of a font with a known name is clear
OTHER_EDITION = 0.15   # how much wider or narrower letters have to be to come from another edition of a font

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)


class PasswordNeeded(Exception):
    pass


class NotAllowed(Exception):
    pass


class UnknownLetters(Exception):
    """The file does not say what some letters are, so they can't be written again."""

    def __init__(self):
        super().__init__(tr("ไฟล์นี้ไม่ได้บอกว่าบางตัวอักษรตรงนี้คืออะไร จึงแก้เฉพาะบางส่วนไม่ได้ พิมพ์ข้อความใหม่แทนทั้งหมดได้เลย"))


def _refuse_unknown(item, paragraphs):
    """Keep the letters that the file has drawn rather than put � in their place."""
    if item and item.is_unreadable and any(UNREADABLE in run.text for runs in paragraphs for run in runs):
        raise UnknownLetters


def open_pdf(path, password=None) -> pymupdf.Document:
    path = Path(path)
    # Read into memory so that Windows does not lock the file while it is open.
    if path.suffix.lower() in IMAGE_TYPES:
        with pymupdf.open(stream=path.read_bytes(), filetype=path.suffix[1:].lower()) as img:
            return pymupdf.open("pdf", img.convert_to_pdf())
    doc = pymupdf.open(stream=path.read_bytes(), filetype="pdf")
    if doc.needs_pass and not (password and doc.authenticate(password)):
        doc.close()
        raise PasswordNeeded(path.name)
    if not doc.page_count:
        doc.close()
        raise ValueError(tr("ไฟล์นี้ไม่มีหน้าเลย"))
    return doc


def _least_view(longest) -> float:
    """How long to draw the long side of a picture with so many dots at least: a little more than a half, a quarter, …

    MuPDF unpacks a picture once for all the sizes between two of these.
    """
    view = longest
    while view >= 2 * SMALL_VIEW:
        view /= 2
    return 1.01 * view


def whole(doc) -> bytes:
    """Everything in doc as a file. Damaged parts that nothing uses are left out when they stand in the way."""
    try:
        return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE)
    except Exception:  # MuPDF has many kinds of errors for damaged files
        return doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE, garbage=1)


def open_source(path, password=None):
    """Open a file whose pages are going to be copied into another one."""
    doc = open_pdf(path, password)
    if not doc.permissions & (pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ASSEMBLE):
        doc.close()
        raise NotAllowed(str(path))
    return doc


def parse_ranges(text: str, count: int) -> list[int]:
    """'1-3, 5' -> [0, 1, 2, 4]. Empty means every page. Raises ValueError."""
    text = text.translate({0x0E50 + i: str(i) for i in range(10)}).strip()
    if not text:
        return list(range(count))
    out = []
    for part in re.split(r"[,\s]+(?!-)(?<!-)", re.sub(r"\s*-\s*", "-", text)):
        if not part:
            continue
        m = re.fullmatch(r"(\d+)(?:-(\d*))?", part)
        if not m:
            raise ValueError(part)
        a = int(m[1])
        b = a if m[2] is None else int(m[2] or count)
        if not (1 <= a <= count and 1 <= b <= count):
            raise ValueError(part)
        out += range(a - 1, b) if a <= b else range(a - 1, b - 2, -1)
    if not out:
        raise ValueError(text)
    return out


def merge(sources, target):
    """Join [(path, ranges text, password), ...] into the PDF file target."""
    out, toc = pymupdf.open(), []
    for path, ranges, password in sources:
        with open_source(path, password) as src:
            pages = parse_ranges(ranges, src.page_count)
            start = out.page_count
            if pages == list(range(src.page_count)):
                out.insert_pdf(src)
            else:
                for p in pages:
                    out.insert_pdf(src, from_page=p, to_page=p)
            toc.append([1, Path(path).stem, start + 1])
            place = {p: start + i + 1 for i, p in reversed(list(enumerate(pages)))}
            level = 1
            for lvl, title, page, *_ in src.get_toc():
                if page - 1 in place:
                    level = min(lvl + 1, level + 1)
                    toc.append([level, title, place[page - 1]])
    if len(sources) > 1:
        out.set_toc(toc)
    save_atomically(out, target)
    out.close()


def save_atomically(doc, target):
    """Write doc, a PDF or its bytes, beside the target first, so a failed save never damages the old file."""
    target = Path(target)
    fd, tmp = tempfile.mkstemp(suffix=".tmp", dir=target.parent)
    os.close(fd)
    try:
        if isinstance(doc, bytes):
            Path(tmp).write_bytes(doc)
        else:
            doc.save(tmp, garbage=3, deflate=True, encryption=pymupdf.PDF_ENCRYPT_NONE)
        os.replace(tmp, target)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


class Document:
    def __init__(self, catalogue, path=None, password=None):
        self.cat = catalogue
        self.path = Path(path) if path else None
        self.doc = open_pdf(path, password) if path else pymupdf.open()
        # What the owner of a protected file allows; such files still open for reading.
        allowed = self.doc.permissions
        self.can_edit = bool(allowed & pymupdf.PDF_PERM_MODIFY)
        self.can_copy = bool(allowed & pymupdf.PDF_PERM_COPY)
        self.can_print = bool(allowed & pymupdf.PDF_PERM_PRINT)
        if not path:
            self.doc.new_page(width=595.28, height=841.89)
        elif self.path.suffix.lower() in IMAGE_TYPES:
            self.path = None
        self._undo, self._redo = [], []
        self._saved = self._stamp = 0
        self._next = 1
        self._cache = {}
        self._warning = None
        self.additions = Additions(self)
        self.arranged = []   # [(page number, [where a line starts, ...])]: lines set as one paragraph
        self._read = {}  # {xref of a page: lines read from its pictures}
        self._read_whole = {}   # {page xref: how the page looked when all of it was read}

    # -- change tracking -------------------------------------------------

    @property
    def cache(self) -> dict:
        """What has been read from the pages as they are now. Every change empties it."""
        return self._cache

    @property
    def dirty(self):
        return self._stamp != self._saved

    @property
    def can_undo(self):
        return bool(self._undo)

    @property
    def can_redo(self):
        return bool(self._redo)

    def _snapshot(self):
        return self._stamp, whole(self.doc)

    def _restore(self, snap):
        self._stamp, data = snap
        self.doc.close()
        self.doc = pymupdf.open("pdf", data)
        self._cache.clear()

    @contextmanager
    def change(self):
        if not self.can_edit:
            raise NotAllowed(str(self.path))
        before = self._snapshot()
        try:
            yield before
        except BaseException:
            self._restore(before)
            raise
        self._undo.append(before)
        while len(self._undo) > 1 and sum(len(d) for _, d in self._undo) > UNDO_BYTES:
            self._undo.pop(0)
        self._redo.clear()
        self._stamp, self._next = self._next, self._next + 1
        self._cache.clear()

    def page_order(self) -> list[int]:
        """The number of each page inside the file, which stays with the page when it moves."""
        return [self.doc.page_xref(number) for number in range(self.page_count)]

    def undo(self):
        if self._undo:
            self._redo.append(self._snapshot())
            self._restore(self._undo.pop())

    def redo(self):
        if self._redo:
            self._undo.append(self._snapshot())
            self._restore(self._redo.pop())

    def to_bytes(self, **options) -> bytes:
        """The document as a file, with the changes that are not saved yet."""
        return self.doc.tobytes(garbage=3, deflate=True, **{"encryption": pymupdf.PDF_ENCRYPT_NONE, **options})

    def copy(self) -> pymupdf.Document:
        """A separate PDF to work on; this document does not change."""
        return pymupdf.open("pdf", whole(self.doc))

    @contextmanager
    def single_page(self, pno):
        """A small separate Document with a copy of one page, to try things on."""
        sheet = Document(self.cat)
        sheet.doc.insert_pdf(self.doc, from_page=pno, to_page=pno)
        sheet.doc.delete_page(0)
        try:
            yield sheet
        finally:
            sheet.doc.close()

    def save(self, path=None):
        if not self.can_edit:
            raise NotAllowed(str(self.path))
        save_atomically(self.doc, path or self.path)
        self.path = Path(path or self.path)
        self._saved = self._stamp

    # -- viewing ---------------------------------------------------------

    @property
    def page_count(self):
        return self.doc.page_count

    @contextmanager
    def flat(self, pno):
        """A page with its rotation switched off; all coordinates here are unrotated."""
        page = self.doc[pno]
        separate_annotations(page)
        rotation = page.rotation
        if rotation:
            page.set_rotation(0)
        try:
            yield page
        finally:
            if rotation:
                page.set_rotation(rotation)

    def check_pages(self):
        """Raise an error now when a page cannot be read, before the document is shown."""
        for number in range(self.page_count):
            self.geometry(number)

    def geometry(self, pno):
        """(width, height, rotation) with width and height before rotation."""
        with self.flat(pno) as page:
            size = page.rect
        return size.width, size.height, self.doc[pno].rotation

    def render(self, pno, scale, clip=None, without=None, highlights=True):
        """Draw a page, if wanted without one signature or without the highlights."""
        hidden = [without.xref] if without else []
        if not highlights:
            hidden += [mark.xref for mark in self.highlights(pno)]
        with self.flat(pno) as page, self._hidden(hidden):
            pix = self._draw(page, scale, pymupdf.csRGB, pymupdf.Rect(clip) if clip else None)
        return pix.width, pix.height, pix.stride, bytes(pix.samples)

    def gray(self, pno, scale):
        """Draw a page in shades of grey: (width, height, stride, a byte for each dot)."""
        with self.flat(pno) as page:
            pix = self._draw(page, scale, pymupdf.csGRAY)
        return pix.width, pix.height, pix.stride, bytes(pix.samples)

    def _draw(self, page, scale, colors, clip=None) -> pymupdf.Pixmap:
        """The picture of a page. Small ones of pages with a huge picture are made from a larger one.

        MuPDF unpacks a picture again for every new range of sizes, which takes many seconds when it is that large.
        """
        least = 0 if clip else self._least_scale(page)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(max(scale, least), max(scale, least)), alpha=False, colorspace=colors, clip=clip)
        if scale >= least:
            return pix
        return pymupdf.Pixmap(pix, max(1, round(page.rect.width * scale)), max(1, round(page.rect.height * scale)), None)

    def _least_scale(self, page) -> float:
        key = (page.number, "least scale")
        if key not in self._cache:
            sizes = [(picture["width"], picture["height"]) for picture in page.get_image_info()]
            longest = max((max(size) for size in sizes if math.prod(size) > HUGE_PICTURE), default=0)
            self._cache[key] = _least_view(longest) / max(page.rect.width, page.rect.height)
        return self._cache[key]

    @contextmanager
    def _hidden(self, annotations):
        """Leave annotations out of what is drawn in the meantime. The document stays as it is."""
        flags = {xref: self.doc.xref_get_key(xref, "F")[1] for xref in annotations}
        for xref in flags:
            self.doc.xref_set_key(xref, "F", str(signatures.HIDDEN))
        try:
            yield
        finally:
            for xref, before in flags.items():
                self.doc.xref_set_key(xref, "F", before)

    # -- reading text ----------------------------------------------------

    def text_items(self, pno, unit=Unit.LINE) -> list[TextItem]:
        """What a click can choose on a page: the texts of the file, and those that were read from its pictures."""
        key = (pno, Unit(unit))
        if key not in self._cache:
            lines = self.text_rows(pno)
            read = self._read_in_pictures(pno)
            self._cache[pno, Unit.LINE] = [self._item([ln]) for ln in lines] + [line.item() for line in read]
            self._cache[pno, Unit.PARAGRAPH] = [self._item(g) for g in _group_paragraphs(lines)] + [line.item() for line in read]
            self._cache[pno, Unit.WORD] = ([word for ln in lines for word in self._words(ln)]
                                           + [word for line in read for word in line.words()])
        return self._cache[key]

    def _words(self, row) -> list[TextItem]:
        """The words of one line of the file."""
        chars = [(span, char) for span in row["spans"] for char in span["chars"]]
        clusters = thai.clusters([char["c"] for _, char in chars])
        out = []
        for first, end in thai.words([text for text, *_ in clusters]):
            word = self._part(row, chars, clusters[first][1], clusters[end - 1][2])
            if word:
                out.append(word)
        for word, after in zip(out, out[1:]):
            word.rest = partial(self._rest_of_line, row, chars, after)
        return out

    def _part(self, row, chars, first, end) -> TextItem | None:
        """The characters from first to end of a line as an item of their own."""
        spans = []
        for span, char in chars[first:end]:
            if not spans or spans[-1]["of"] is not span:
                spans.append({**span, "of": span, "chars": [], "origin": char.get("origin", span["origin"])})
            spans[-1]["chars"].append(char)
        spans = [span for span in spans if any(char["bbox"] for char in span["chars"])]
        runs, missing = self._runs(spans, row["ratios"])
        if not spans or not any(run.text.strip() for run in runs):
            return None
        part = {**row, "spans": spans, "runs": runs, "missing": missing, "space": False, "origin": tuple(spans[0]["origin"])}
        item = self._item([part])
        item.unit = Unit.WORD
        self._stop_before(item, next((char for _, char in chars[end:] if char["bbox"] and char["c"].strip()), None))
        return item

    @staticmethod
    def _stop_before(item, following):
        """Letters often reach a little into the next one, which must not be taken for a part of this word."""
        if following is None or not item.strips:
            return
        dx, dy = item.direction
        x, y = following["origin"]
        last = item.strips[-1]
        last.end = max(last.start, min(last.end, x * dx + y * dy - 0.001 + 0.03 * last.size))

    def _rest_of_line(self, row, chars, after) -> TextItem:
        """What stands in a line from the word after on."""
        first = next(n for n, (_, char) in enumerate(chars) if char["bbox"] and tuple(char["origin"]) == tuple(after.origin))
        return self._part(row, chars, first, len(chars))

    # -- tables ----------------------------------------------------------

    def tables_on(self, pno) -> list[tables.Table]:
        key = (pno, "tables")
        if key not in self._cache:
            turn = math.radians(-self.doc[pno].rotation)
            upright = (round(math.cos(turn)) + 0.0, round(math.sin(turn)) + 0.0)
            self._cache[key] = [replace(table, direction=self._reading_direction(pno, table) or upright)
                                for table in tables.find(self, pno, upright)]
        return self._cache[key]

    def _reading_direction(self, pno, table) -> tuple | None:
        """The way most text in a table runs, None when it has no text that runs straight."""
        ways = Counter()
        for row in self.text_rows(pno):
            if any(cell.holds(*row["origin"]) for cell in table.cells):
                ways[tuple(round(part, 2) + 0.0 for part in row["dir"])] += 1
        straight = [way for way, _ in ways.most_common(1) if 0 in way]
        return straight[0] if straight else None

    def cells(self, pno) -> list[tables.Cell]:
        return [cell for table in self.tables_on(pno) for cell in table.cells]

    def cell_at(self, pno, point) -> tuple | None:
        """(table, cell) under a point. In a table inside a cell that is the inner one."""
        found = [(table, cell) for table in self.tables_on(pno) for cell in table.cells if cell.holds(*point)]
        return min(found, key=lambda pair: pair[1].area, default=None)

    def cell_text(self, pno, table, cell, style) -> celltext.CellText | None:
        """What stands in a cell, see celltext.read."""
        known = self._cache.setdefault((pno, "cells"), {})
        if (cell, style) not in known:
            is_signed = self.is_digital_signature(pno, ((cell.x0 + cell.x1) / 2, (cell.y0 + cell.y1) / 2))
            known[cell, style] = text = None if is_signed else celltext.read(self, pno, table, cell, style)
            for piece in text.pieces if text else ():
                self.note_ink(pno, piece)
        return known[cell, style]

    def pieces_in(self, pno, cell, without=()) -> list[TextItem]:
        """The lines of text in a cell, except what lies in the cells of without."""
        def holds(x, y):
            return cell.holds(x, y) and not any(other.holds(x, y) for other in without)

        pieces = [self._piece(row, holds) for row in self.text_rows(pno)]
        pieces += [line.within(holds) for line in self._read_in_pictures(pno)]
        return [piece for piece in pieces if piece]

    def _piece(self, row, holds) -> TextItem | None:
        """The words of a line whose middle is where holds says yes. What is cut off goes with the letters before it."""
        chars = [(span, char) for span in row["spans"] for char in span["chars"]]
        words, end = [], None
        for n, (span, char) in enumerate(chars):
            if not char["bbox"] or not char["c"].strip():
                end = None
                continue
            a, b = extent([{"chars": [char]}], *row["dir"])
            if end is None or a - end > 0.25 * span["size"]:
                words.append([])
            words[-1].append(n)
            end = b
        own = []
        is_own = False
        for word in words:
            seen = [chars[n][1]["bbox"] for n in word if chars[n][1].get("seen", True)]
            if seen:
                x0, y0, x1, y1 = around(seen)
                is_own = holds((x0 + x1) / 2, (y0 + y1) / 2)
            own += word if is_own else []
        return self._part(row, chars, own[0], own[-1] + 1) if own else None

    def set_cell(self, pno, text, paragraphs):
        """Replace what stands in a cell with paragraphs of runs."""
        with self.change():
            for piece in text.pieces:
                self._remove(pno, piece, self._snapshot())
            lines = text.lines(self.cat, paragraphs) if any(run.text.strip() for runs in paragraphs for run in runs) else []
            if lines:
                with self.flat(pno) as page:
                    for field in pagenotes.in_box(page, text.cell):
                        pagenotes.join_to_page(page, field)
                    write_lines(self.cat, page, [(origin, runs, 0.0) for origin, runs in lines], text.direction)

    def forget_text(self):
        """Read the text again next time, for instance because more fonts are known now."""
        self._cache.clear()

    def has_text(self, pno):
        return bool(self.text_items(pno))

    def text_rows(self, pno) -> list[dict]:
        """The lines of text as the file has them, with every letter."""
        key = (pno, "lines")
        if key not in self._cache:
            self._cache[key] = self._lines_of_file(pno)
        return self._cache[key]

    def _lines_of_file(self, pno):
        with self.flat(pno) as page:
            text = _drawn_text(page)
            rows = self._rows(self._readable(text.extractRAWDICT(), page)) + self._rows(_lines_without_width(text))
            _note_what_is_seen(rows, _drawn_text(page, pymupdf.mupdf.FZ_STEXT_CLIP | pymupdf.TEXT_ACCURATE_BBOXES))
            underlines.note_underlined(rows, underlines.read(page))
            for note, text in pagenotes.with_text(page):
                rows += self._rows(text.extractRAWDICT(), note)
        # Fonts that write Thai on this page; the others get a Latin replacement.
        self._thai_fonts = {_font_group(s["font"]) for r in rows for s in r["spans"]
                            if any("ก" <= c["c"] <= "๛" or "\uf700" <= c["c"] <= "\uf71a" for c in s["chars"])}
        ratios = self._size_ratios(rows)
        for row in rows:
            row["ratios"] = ratios
            row["runs"], row["missing"] = self._runs(row["spans"], ratios)
            row["space"] = row["spans"][-1]["chars"][-1]["c"].isspace()
            row["origin"] = tuple(row["spans"][0]["origin"])
        return [r for r in rows if any(x.text.strip() for x in r["runs"])]

    def _readable(self, data, page):
        """data with the right letters where the file names them wrongly or not at all."""
        misread.with_circles(data)
        if misread.has_unnamed(data):
            misread.name_letters(data, self.doc, page, self.cat)
        misread.complete_font_names(data, page)
        return data

    @staticmethod
    def _rows(data, note=0):
        """The lines of the page's drawing, or of one note on it."""
        spaced = _has_spaces(data)
        rows = []
        for bno, block in enumerate(data["blocks"]):
            for direction, spans in _split_cells(block.get("lines", ()), spaced):
                if not any(c["c"].strip() for s in spans for c in s["chars"]):
                    continue
                if rows and rows[-1]["block"] == bno and rows[-1]["dir"] == direction:
                    gap = _gap(rows[-1], spans[0])
                    if gap is not None:
                        if gap > 0.15 * spans[0]["size"]:
                            rows[-1]["spans"].append({**spans[0], "chars": [{"c": " ", "bbox": None}]})
                        rows[-1]["spans"] += spans
                        continue
                rows.append({"block": bno, "dir": direction, "spans": spans, "note": note})
        return mended(rows)

    def _style(self, span):
        family, exact = self.cat.match(span["font"], _font_group(span["font"]) in self._thai_fonts,
                                       bool(span["flags"] & 4), bool(span["flags"] & 8))
        name = span["font"].lower()
        bold = bool(span["flags"] & 16) or "bold" in name
        italic = bool(span["flags"] & 2) or "italic" in name or "oblique" in name
        return family, exact, bold, italic

    def _size_ratios(self, rows):
        """Scale for each font so that the one written in its place takes the same width.

        A font of the same name needs it only when it is another edition: the web edition of TH Sarabun New
        has letters half as large again.
        """
        totals, same_name = {}, set()
        for row in rows:
            dx, dy = row["dir"]
            for s in row["spans"]:
                family, exact, bold, italic = self._style(s)
                if is_own(s["font"]):
                    continue    # it is the very font that is written again
                group = _edition(s["font"], exact)
                if exact:
                    same_name.add(group)
                    if totals.get(group, (0.0, 0.0))[1] > ENOUGH_TO_TELL * s["size"]:
                        continue
                text, real = "", 0.0
                for c in s["chars"]:
                    if c["bbox"] and c["c"].strip() and (not exact or _is_upright(c, s["size"])):
                        x0, y0, x1, y1 = c["bbox"]
                        text += c["c"]
                        real += x1 - x0 if abs(dx) >= abs(dy) else y1 - y0
                text = thai.normalize(text)
                if text:
                    got = totals.setdefault(group, [0.0, 0.0])
                    got[0] += real
                    got[1] += measure(self.cat, [Run(text, family, s["size"], bold=bold, italic=italic)])
        ratios = {f: min(1.6, max(0.5, a / b)) for f, (a, b) in totals.items() if a > 0 and b > 0}
        return {f: ratio for f, ratio in ratios.items() if f not in same_name or abs(ratio - 1) > OTHER_EDITION}

    def _runs(self, spans, ratios):
        runs, missing = [], []
        for s in spans:
            family, exact, bold, italic = self._style(s)
            if not exact and s["font"] not in missing:
                missing.append(s["font"])
            c = s["color"]
            color = ((c >> 16 & 255) / 255, (c >> 8 & 255) / 255, (c & 255) / 255)
            size = round(s["size"] * ratios.get(_edition(s["font"], exact), 1.0), 1)
            run = Run("".join(ch["c"] for ch in s["chars"]), family, size, color, bold, italic, s.get("underline", False))
            if runs and replace(runs[-1], text="") == replace(run, text=""):
                runs[-1] = replace(runs[-1], text=runs[-1].text + run.text)
            else:
                runs.append(run)
        return _normalize_runs(runs), missing

    def _item(self, rows):
        boxes, strips = [], []
        for row in rows:
            box, strip = _boxes(row)
            boxes.append(box)
            strips += strip
        full = pymupdf.Rect(boxes[0])
        for b in boxes[1:]:
            full |= b
        first = rows[0]
        dx, dy = first["dir"]
        item = TextItem(tuple(full), first["origin"], first["dir"], [r["runs"] for r in rows], strips,
                        tuple(dict.fromkeys(f for r in rows for f in r["missing"])))
        size = max(r.size for r in first["runs"])
        item.note = first["note"]
        item.unit = Unit.PARAGRAPH if len(rows) > 1 else Unit.LINE
        item.seen = around([c["bbox"] for r in rows for s in r["spans"] for c in s["chars"]
                             if c["bbox"] and c.get("seen", True)])
        item.leading = size * 1.4
        item.paragraphs = item.lines
        item.justified = self._justified(rows)
        seen = pymupdf.mupdf.FZ_STEXT_FILLED | pymupdf.mupdf.FZ_STEXT_STROKED
        item.hidden = not any(s.get("char_flags", seen) & seen for r in rows for s in r["spans"])
        if len(rows) > 1:
            along = [r["origin"][0] * dx + r["origin"][1] * dy for r in rows]
            down = [-r["origin"][0] * dy + r["origin"][1] * dx for r in rows]
            steps = sorted(b - a for a, b in zip(down, down[1:]))
            item.leading = steps[len(steps) // 2] or item.leading
            item.width = abs(full.width * dx) + abs(full.height * dy) + 1
            left = min(along[1:])
            item.indent = along[0] - left
            shift = left - along[0]
            item.origin = (first["origin"][0] + shift * dx, first["origin"][1] + shift * dy)
            joined = list(rows[0]["runs"])
            for prev, row in zip(rows, rows[1:]):
                a, b = joined[-1].text[-1:], row["runs"][0].text[:1]
                if a and b and not a.isspace() and a != "-" and (prev["space"] or not (_thai(a) and _thai(b))):
                    joined[-1] = replace(joined[-1], text=joined[-1].text + " ")
                joined += row["runs"]
            item.paragraphs = [_join_same(joined)]
        return item

    def _justified(self, rows):
        """The width that the lines were spread to fill, or 0."""
        ends, starts, spread = [], [], False
        for row in rows[:-1] or rows:
            dx, dy = row["dir"]
            inked = [{"chars": [c]} for s in row["spans"] for c in s["chars"] if c["bbox"] and c["c"].strip()]
            a, b = extent(inked, dx, dy)
            starts.append(a)
            ends.append(b)
            spaces = sum(r.text.count(" ") for r in row["runs"])
            spread |= spaces > 0 and b - a - measure(self.cat, row["runs"]) > 1.5
        if not spread or max(ends) - min(ends) > 1.5:
            return 0.0
        return max(ends) - min(starts)

    # -- reading ---------------------------------------------------------

    def page_text(self, pno) -> PageText:
        key = (pno, "text")
        if key not in self._cache:
            with self.flat(pno) as page:
                data = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE | pymupdf.TEXT_MEDIABOX_CLIP)
                data = self._readable(data, page)
            spaced = _has_spaces(data)
            rows = [{"block": bno, "dir": direction, "spans": spans} for bno, block in enumerate(data["blocks"])
                    for direction, spans in _split_cells(block.get("lines", ()), spaced)
                    if any(c["c"].strip() for s in spans for c in s["chars"])]
            rows = [(row["dir"], row["block"], _characters(row)) for row in mended(rows)]
            self._cache[key] = PageText(rows)
        return self._cache[key]

    def find(self, pno, query):
        pattern = search_pattern(query)
        return self.page_text(pno).find(pattern) if pattern else []

    def links(self, pno):
        """[(rectangle, page number or None, web address or None), ...]"""
        key = (pno, "links")
        if key not in self._cache:
            with self.flat(pno) as page:
                found = pagelinks.read(page)
            out = []
            for ln in found:
                to, uri = ln.get("page", -1), ln.get("uri")
                if uri and uri.lower().startswith(("http://", "https://", "mailto:")):
                    out.append((tuple(ln["from"]), None, uri))
                elif isinstance(to, int) and 0 <= to < self.page_count and not uri and not ln.get("file"):
                    out.append((tuple(ln["from"]), to, None))
            self._cache[key] = out
        return self._cache[key]

    def signatures(self, pno) -> list[signatures.Signature]:
        key = (pno, "signatures")
        if key not in self._cache:
            with self.flat(pno) as page:
                self._cache[key] = signatures.read(page)
        return self._cache[key]

    def signature_picture(self, signature) -> tuple[bytes, int]:
        """(PNG, degrees that it lies turned counter-clockwise on the page before that is rotated)."""
        return signatures.picture(self.doc, signature)

    def highlights(self, pno) -> list[highlights.Highlight]:
        key = (pno, "highlights")
        if key not in self._cache:
            with self.flat(pno) as page:
                self._cache[key] = highlights.read(page)
        return self._cache[key]

    def contents(self):
        """[(level, title, page number), ...]"""
        return [(lvl, title, page - 1) for lvl, title, page, *_ in self.doc.get_toc() if 1 <= page <= self.page_count]

    # -- editing text ----------------------------------------------------

    def set_text(self, pno, item, paragraphs, origin, direction=(1.0, 0.0), width=0.0, leading=None,
                 indent=0.0, target=None):
        """Replace item (or add new text when item is None) with paragraphs of runs.

        The text goes to page target when that is given, else it stays on page pno.
        """
        _refuse_unknown(item, paragraphs)
        lines = []
        full = item.justified if item else 0.0
        for i, runs in enumerate(paragraphs):
            runs = [r for r in runs if r.text]
            size = max((r.size for r in runs), default=16.0)
            first = indent if i == 0 else 0.0
            broken = wrap(self.cat, runs, width, first) if width and runs else [runs]
            for n, ln in enumerate(broken):
                last = width and n == len(broken) - 1
                lines.append((size, first, ln, 0.0 if last or not full else full - first))
                first = 0.0
        with self.change() as before:
            stays = item is not None and target is None and tuple(origin) == tuple(item.origin) and len(lines) == 1
            after, fits = self._following(pno, item, lines[0][2]) if stays and item.unit == Unit.WORD else (None, True)
            if item:
                self._remove(pno, item, before)
            if after:
                self._move_along(pno, *after)
            if not fits and not self._warning:
                self._warning = tr("ข้อความใหม่ยาวกว่าที่ว่างในบรรทัด ลองลดขนาดตัวอักษรหรือใช้คำที่สั้นลง")
            down, placed = 0.0, []
            for i, (size, shift, runs, fill) in enumerate(lines):
                if i:
                    down += leading or size * 1.4
                if any(r.text.strip() for r in runs):
                    dx, dy = direction
                    placed.append(((origin[0] + shift * dx - down * dy, origin[1] + shift * dy + down * dx), runs, fill))
            if placed:
                with self.flat(pno if target is None else target) as page:
                    write_lines(self.cat, page, placed, direction)

    def _following(self, pno, item, runs) -> tuple:
        """What has to give way when a word gets new runs, and whether there is room for them.

        The first is (what stands behind the word in its line, how far that has to move), None when it can stay.
        """
        rest = item.rest() if item.rest else None
        size = max((run.size for run in item.lines[0]), default=1)
        step = measure(self.cat, runs) - (_length(item) if item.strips else measure(self.cat, item.lines[0]))
        if abs(step) <= 0.12 * size:
            return None, True
        room = erasing.free_room(self, pno, rest or item, step) if step > 0 else step
        return (rest, room) if rest else None, room > step - 0.12 * size

    def _move_along(self, pno, rest, step):
        """Move the rest of a line along the line."""
        dx, dy = rest.direction
        self.move_line(pno, rest, (step * dx, step * dy))

    def move_line(self, pno, rest, shift):
        """Move one line of text."""
        if rest.places:
            self._slide_picture(pno, rest, shift)
            return
        rest = self._joined(pno, rest) if rest.note else rest
        if not rest.hidden and self._slide_glyphs(pno, rest, shift):
            return
        _refuse_unknown(rest, rest.lines)
        self._remove(pno, rest, self._snapshot())
        origin = rest.origin[0] + shift[0], rest.origin[1] + shift[1]
        with self.flat(pno) as page:
            write_lines(self.cat, page, [(origin, rest.lines[0], rest.justified and _length(rest))], rest.direction)

    def _slide_glyphs(self, pno, item, shift) -> bool:
        """Move the very letters of the file, so that they keep their looks. False, and nothing changed, when that fails."""
        undamaged = self._snapshot()
        strips = self._strips_among_others(pno, item)
        try:
            with self.flat(pno) as page:
                moved = glyphs.move(self.doc, page, strips, shift)
                if moved:
                    underlines.slide(page, strips, shift)
        except Exception:  # MuPDF has many kinds of errors for damaged files
            moved = False
        if not moved:
            self._restore(undamaged)
        self._cache.clear()
        return moved

    def delete_text(self, pno, item):
        with self.change() as before:
            self._remove(pno, item, before)

    def move_text(self, pno, item, target, origin, direction):
        """Move item to another page."""
        self.set_text(pno, item, item.paragraphs, origin, direction, item.width, item.leading, item.indent, target)

    def _remove(self, pno, item, undamaged):
        """Take the text of item off the page, and note when that changed anything else.

        undamaged is what the document can be put back to when the text can't be removed.
        """
        if item.places:
            covers_text = any(other.is_unreadable and _overlap(other.bbox, item.bbox) for other in self.text_items(pno))
            erasing.clear(self, pno, item.places, item.places, covers_text, self._lines_around(pno, item))
            return
        before = self.render(pno, 1.0)
        try:
            item = self._joined(pno, item) if item.note else item
            self._remove_glyphs(pno, item)
            gone = not self._is_still_there(pno, item)
        except Exception:  # MuPDF has many kinds of errors for damaged files
            self._restore(undamaged)
            gone = False
        if not gone:
            erasing.cover(self, pno, [item.seen or item.bbox])
            self._warning = tr("ลบข้อความเดิมออกจากไฟล์ไม่ได้ จึงปิดทับไว้ ข้อความเดิมอาจยังค้นหาหรือคัดลอกได้")
            return
        areas = [pymupdf.Rect(r) for s in item.strips for r in s.areas()] + [pymupdf.Rect(item.bbox)]
        box = (min(r.x0 for r in areas) - 3, min(r.y0 for r in areas) - 3, max(r.x1 for r in areas) + 3, max(r.y1 for r in areas) + 3)
        if differs_outside(before, self.render(pno, 1.0), box):
            self._warning = tr("ส่วนอื่นของหน้านี้อาจเปลี่ยนไปด้วย ตรวจดูก่อนบันทึก")

    def _is_still_there(self, pno, item) -> bool:
        """Whether letters of item can still be read in the page's drawing."""
        wanted = {(round(x), round(y)) for strip in item.strips for x, y in strip.origins}
        with self.flat(pno) as page:
            data = _drawn_text(page).extractRAWDICT()
        dx, dy = item.direction
        left = {_place(char) for block in data["blocks"] for line in block.get("lines", ())
                if abs(line["dir"][0] - dx) + abs(line["dir"][1] - dy) < 0.03
                for span in line["spans"] if any(abs(span["size"] - strip.size) < 0.03 * strip.size for strip in item.strips)
                for char in span["chars"] if char["c"].strip()}
        return len(wanted & left) > 0.4 * len(wanted)

    def _joined(self, pno, item):
        """Make the note that holds item part of the page. Answers the item as it is there."""
        with self.flat(pno) as page:
            for note in pagenotes.with_what_lies_below(page, item.note):
                pagenotes.join_to_page(page, note)
        self._cache.clear()
        same = [other for other in self.text_items(pno, item.unit) if not other.note and other.text == item.text]
        near = min(same, key=lambda other: math.dist(other.origin, item.origin), default=item)
        return near if math.dist(near.origin, item.origin) < 20 else item

    def take_warning(self) -> str | None:
        """Something the person should know about the last change, told once."""
        warning, self._warning = self._warning, None
        return warning

    def _strips_among_others(self, pno, item) -> list:
        """The strips of item, which know the letters of other texts that stand almost on their baselines."""
        own = {tuple(place) for strip in item.strips for place in strip.origins}
        others = {tuple(char["origin"]) for row in self.text_rows(pno) for span in row["spans"] for char in span["chars"]} - own
        return [replace(strip, foreign=[place for place in others if abs(strip.above(*place)) < 0.5 * strip.size])
                for strip in item.strips]

    def _remove_glyphs(self, pno, item):
        strips = self._strips_among_others(pno, item)
        with self.flat(pno) as page:
            if not glyphs.drop(self.doc, page, strips):
                # Drawn in a way that the glyphs could not be told apart: clear the places instead.
                redact(page, [r for s in item.strips for r in s.areas()], images=pymupdf.PDF_REDACT_IMAGE_NONE,
                       graphics=pymupdf.PDF_REDACT_LINE_ART_NONE, text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            underlines.cut(page, strips)
        if item.hidden:
            # The letters that are seen belong to a scanned picture, so clear them there too.
            erasing.clear(self, pno, [item.bbox], [])

    # -- letters in pictures ---------------------------------------------

    def picture_to_read(self, pno) -> scans.Sheet:
        """A picture of a page as it is shown, without the texts that can be edited already.

        What was read before is forgotten, since the picture has it too.
        """
        self._read.pop(self.doc.page_xref(pno), None)
        self._forget_items(pno)
        known = [item.bbox for item in self.text_items(pno) if item.strips and not item.is_unreadable]
        return scans.take_picture(self.doc[pno], known)

    def add_read(self, pno, line, shades=None):
        """Remember a line, a scans.ReadLine, that was read from a picture. The file does not change.

        shades is how the page looked when the picture was taken, if that was not just now.
        """
        self._read.setdefault(self.doc.page_xref(pno), []).append(line.noted(shades or self.shades(pno)))
        self._forget_items(pno)

    def note_read(self, pno, shades):
        """The whole page has been read, as it was in shades."""
        self._read_whole[self.doc.page_xref(pno)] = shades.dots

    def is_read(self, pno) -> bool:
        """Whether the page has been read as it is now."""
        return self._read_whole.get(self.doc.page_xref(pno)) == self.shades(pno).dots

    def forget_read(self):
        """Read pictures again when they are needed, for instance in another language."""
        self._read.clear()
        self._read_whole.clear()
        self._cache.clear()

    def is_blank(self, pno) -> bool:
        dots = self.shades(pno).dots
        return max(dots) - min(dots) < 60

    def _forget_items(self, pno):
        for unit in Unit:
            self._cache.pop((pno, unit), None)
        self._cache.pop((pno, "cells"), None)

    def shades(self, pno) -> scans.Shades:
        """How the page looks now."""
        key = (pno, "shades")
        if key not in self._cache:
            self._cache[key] = scans.Shades(self, pno)
        return self._cache[key]

    def _read_in_pictures(self, pno) -> list:
        """The lines read from the pictures of a page, without the words that are not there any more."""
        lines = [line.still_seen(self.shades(pno)) for line in self._read.get(self.doc.page_xref(pno), ())]
        return [line for line in lines if line]

    def _lines_around(self, pno, item) -> list:
        """What ReadLine.place tells, of the read line that item is part of and then of the other ones."""
        lines = [(line.has(item), line.place()) for line in self._read_in_pictures(pno)]
        flat = [stretch for own, (*_, stretches) in lines if own for stretch in stretches]
        return [(item.origin, item.direction, item.lines[0][0].size, flat), *(place for own, place in lines if not own)]

    def _slide_picture(self, pno, rest, shift):
        """Move a part of a picture that has letters."""
        erasing.slide(self, pno, rest.places, shift, self._lines_around(pno, rest))
        self._cache.clear()
        self.add_read(pno, rest.read(shift))

    def note_ink(self, pno, item):
        """Give text that stands for letters in a picture the colour that these have."""
        if not item.hidden or item.inked:
            return
        color = erasing.ink_color(self, pno, item.bbox)
        item.lines = [[replace(run, color=color) for run in line] for line in item.lines]
        item.paragraphs = [[replace(run, color=color) for run in runs] for runs in item.paragraphs]
        item.inked = True

    def background(self, pno, box, away=3):
        """The page colour (0 to 255) so many points around box, so that covering it does not leave a patch."""
        width, height, _ = self.geometry(pno)
        x0, y0, x1, y1 = box
        clip = (max(0, x0 - away), max(0, y0 - away), min(width, x1 + away), min(height, y1 + away))
        if clip[2] - clip[0] < 1 or clip[3] - clip[1] < 1:
            return 255, 255, 255
        w, h, stride, data = self.render(pno, 1.0, clip)
        if w < 1 or h < 1:
            return 255, 255, 255
        count = {}
        for x, y in [(x, y) for x in range(w) for y in (0, h - 1)] + [(x, y) for x in (0, w - 1) for y in range(h)]:
            c = data[y * stride + x * 3:y * stride + x * 3 + 3]
            count[c] = count.get(c, 0) + 1
        return tuple(max(count, key=count.get))

    def is_digital_signature(self, pno, point) -> bool:
        with self.flat(pno) as page:
            return any(pymupdf.Point(point) in pymupdf.Rect(box) for box in pagenotes.digital_signatures(page))

    def has_ink(self, pno, point) -> bool:
        """Whether something is drawn close around a point."""
        width, height, _ = self.geometry(pno)
        x, y = point
        clip = max(0, x - 6), max(0, y - 4), min(width, x + 6), min(height, y + 4)
        dots = self.render(pno, 1.0, clip)[3]
        return bool(dots) and max(dots) - min(dots) > 60

    def add_highlight(self, places, color):
        """Highlight places, {page number: boxes}, in a colour of (red, green, blue)."""
        with self.change():
            for pno, boxes in places.items():
                with self.flat(pno) as page:
                    highlights.add(page, boxes, color)

    def clear_highlight(self, places):
        """Take highlights off places, {page number: boxes}."""
        with self.change():
            for pno, boxes in places.items():
                with self.flat(pno) as page:
                    highlights.clear(page, boxes)

    def recolor_highlight(self, pno, highlight, color):
        with self.change(), self.flat(pno) as page:
            highlights.recolor(page, highlight.xref, color)

    def remove_highlight(self, pno, highlight):
        with self.change(), self.flat(pno) as page:
            highlights.remove(page, highlight.xref)

    def add_watermark(self, stamp, pages, behind=False):
        """Put a stamps.Stamp on the given pages, over or behind what is there."""
        from .stamps import Stamper
        with self.change(), Stamper(stamp, behind) as stamper:
            for pno in pages:
                rotation = self.doc[pno].rotation
                with self.flat(pno) as page:
                    stamper.apply(page, rotation)

    def add_signature(self, pno, box, picture, rotation=0, kind=SIGNATURE):
        """Put picture (the bytes of a PNG) into box, turned counter-clockwise by rotation."""
        with self.change(), self.flat(pno) as page:
            signatures.put(page, box, picture, rotation, kind)

    def move_signature(self, pno, signature, box):
        with self.change(), self.flat(pno) as page:
            signatures.move(page, signature, box)

    def move_signature_to_page(self, pno, signature, new_pno, box, picture, rotation=0):
        with self.change():
            with self.flat(pno) as page:
                signatures.remove(page, signature)
            with self.flat(new_pno) as page:
                signatures.put(page, box, picture, rotation, signature.kind)

    def remove_signature(self, pno, signature):
        with self.change(), self.flat(pno) as page:
            signatures.remove(page, signature)

    def remove_watermarks(self, marks, pages):
        """Remove watermarks found by watermark.find from the given pages."""
        from .watermark import remove_from_page
        with self.change():
            for pno in pages:
                if any(pno in m.places for m in marks):
                    with self.flat(pno) as page:
                        remove_from_page(self.doc, page, marks, pno)

    # -- pages -----------------------------------------------------------

    def delete_pages(self, pages):
        if len(set(pages)) >= self.page_count:
            raise ValueError("cannot delete every page")
        with self.change():
            self.doc.delete_pages(sorted(set(pages)))

    def rotate_pages(self, pages, degrees):
        with self.change():
            for p in pages:
                page = self.doc[p]
                page.set_rotation((page.rotation + degrees) % 360)

    def reorder(self, order):
        if sorted(order) != list(range(self.page_count)):
            raise ValueError("not a permutation")
        with self.change():
            self.doc.select(order)

    def insert_blank(self, at):
        w, h, rotation = self.geometry(max(0, at - 1))
        with self.change():
            self.doc.new_page(at, width=w, height=h).set_rotation(rotation)

    def insert_file(self, path, at, password=None):
        with open_source(path, password) as src:
            count = src.page_count
            with self.change():
                self.doc.insert_pdf(src, start_at=at)
        return count

    def extract_pages(self, pages, target):
        if not self.can_edit:
            raise NotAllowed(str(self.path))
        with pymupdf.open() as out:
            for p in pages:
                out.insert_pdf(self.doc, from_page=p, to_page=p)
            self._carry_links(out, pages)
            self._carry_contents(out, pages)
            save_atomically(out, target)

    def _carry_links(self, out, pages):
        """Restore the links between different pages that are both in out."""
        place = {old: new for new, old in reversed(list(enumerate(pages)))}
        for new, old in enumerate(pages):
            for link in pagelinks.read(self.doc[old]):
                goal = link.get("page", -1)
                if link["kind"] not in (pymupdf.LINK_GOTO, pymupdf.LINK_NAMED) or goal == old or goal not in place:
                    continue
                spot = pagelinks.target(self.doc[goal], link.get("to") or (0, 0))
                out[new].insert_link({"kind": pymupdf.LINK_GOTO, "from": link["from"], "page": place[goal], "to": spot, "zoom": 0})

    def _carry_contents(self, out, pages):
        """Keep the entries of the table of contents that lead to pages in out."""
        if "contents" not in self._cache:
            self._cache["contents"] = self.contents()
        place = {old: new for new, old in reversed(list(enumerate(pages)))}
        kept, level = [], 0
        for depth, title, page in self._cache["contents"]:
            if page in place:
                level = min(depth, level + 1)
                kept.append([level, title, place[page] + 1])
        if kept:
            out.set_toc(kept)


def _normalize_runs(runs):
    """Normalise Thai across run boundaries: a mark always stays with its base."""
    out = []
    for run in runs:
        text = run.text
        if out:
            n = 0
            while n < len(text) and (0x0E30 < ord(text[n]) < 0x0E3B or 0x0E46 < ord(text[n]) < 0x0E4F
                                     or 0xF700 <= ord(text[n]) <= 0xF71A and text[n] not in "\uf700\uf70f"):
                n += 1
            if n:
                out[-1] = replace(out[-1], text=out[-1].text + text[:n])
                text = text[n:]
        if text:
            out.append(replace(run, text=text))
    out = [replace(r, text=thai.normalize(r.text)) for r in out]
    while out and not out[-1].text.strip():
        out.pop()
    if out:
        out[-1] = replace(out[-1], text=out[-1].text.rstrip())
    while out and not out[0].text:
        out.pop(0)
    return out


def _characters(row) -> list:
    """[(character, box, size), …] of a row. A space that is not in the file gets the box between its neighbours."""
    chars = [(char["c"], char["bbox"], span["size"]) for span in row["spans"] for char in span["chars"]]
    out = []
    for n, (char, box, size) in enumerate(chars):
        if box is None:
            before, after = chars[n - 1][1], chars[n + 1][1]
            box = around([(before[2], before[1], before[2], before[3]), (after[0], after[1], after[0], after[3])])
        out.append((char, tuple(box), size))
    return out


def _gap(row, span):
    """Distance from row to span if span continues the same line, else None."""
    dx, dy = row["dir"]
    last = next(s for s in reversed(row["spans"]) if s["chars"][0]["bbox"])
    size = max(last["size"], span["size"])
    drop = (span["origin"][0] - last["origin"][0]) * -dy + (span["origin"][1] - last["origin"][1]) * dx
    if abs(drop) > 0.15 * size or abs(abs(dx) + abs(dy) - 1) > 0.01:
        return None
    gap = extent([span], dx, dy)[0] - extent(row["spans"], dx, dy)[1]
    return gap if -0.3 * size < gap < CELL_GAP * size else None


@dataclass
class Strip:
    """What is needed to recognise the glyphs of one stretch of text in the page's drawing."""
    direction: tuple
    size: float
    base: float        # position of the baseline, measured across the writing direction
    start: float       # extent along the writing direction
    end: float
    origins: list      # where each character starts
    foreign: list | None = None  # where letters of other texts close to the baseline start, if that is known

    def owns(self, x, y, dx, dy, size):
        """Whether a glyph at (x, y), written towards (dx, dy), belongs to this text."""
        if abs(size - self.size) > 0.03 * self.size:
            return False
        near = 0.03 * self.size

        def is_one_of(places):
            return any(abs(x - a) < near and abs(y - b) < near for a, b in places)

        if is_one_of(self.origins):
            return True
        # Glyphs that the file gives no text for, such as the second half of SARA AM.
        ux, uy = self.direction
        along, away = x * ux + y * uy, abs(self.above(x, y))
        if abs(dx - ux) + abs(dy - uy) >= 0.03 or along < self.start - near:
            return False
        if away < 0.1 * self.size and along < self.end - near:
            return True
        # Marks that are raised, or stand behind the last letter.
        return (self.foreign is not None and away < RAISED * self.size and along < self.end + 0.1 * self.size
                and not is_one_of(self.foreign))

    def above(self, x, y) -> float:
        """How far a place is from the baseline."""
        ux, uy = self.direction
        return self.base - (y * ux - x * uy)

    def areas(self):
        """Thin areas through the body of the letters, so that tight neighbouring lines are left alone."""
        dx, dy = self.direction
        if abs(abs(dx) + abs(dy) - 1) < 0.01:
            corners = [(u * dx - v * dy, u * dy + v * dx) for u in (self.start, self.end)
                       for v in (self.base - 0.3 * self.size, self.base - 0.2 * self.size)]
            xs, ys = [p[0] for p in corners], [p[1] for p in corners]
            return [(min(xs), min(ys), max(xs), max(ys))]
        t = 0.04 * self.size
        middles = [(x + (dy * 0.25 + dx * 0.1) * self.size, y + (dy * 0.1 - dx * 0.25) * self.size) for x, y in self.origins]
        return [(x - t, y - t, x + t, y + t) for x, y in middles]


def _drawn_text(page, options=0) -> pymupdf.TextPage:
    """The text of the page's drawing, also what runs off the paper."""
    mupdf = pymupdf.mupdf
    text = mupdf.FzStextPage(mupdf.FzRect(mupdf.FzRect.Fixed_INFINITE))
    device = mupdf.fz_new_stext_device(text, mupdf.FzStextOptions(pymupdf.TEXT_PRESERVE_WHITESPACE | options))
    mupdf.fz_run_page_contents(page.this if isinstance(page.this, mupdf.FzPage) else page.this.super(), device,
                               mupdf.FzMatrix(), mupdf.FzCookie())
    mupdf.fz_close_device(device)
    return pymupdf.TextPage(text)


def _is_upright(char, size) -> bool:
    """Whether the letter is neither turned nor slanted, which would make its box wider than the letter."""
    return abs(char["bbox"][0] - char["origin"][0]) < 0.02 * size


def _place(char) -> tuple:
    return tuple(round(v) for v in char["origin"])


def _lines_without_width(text) -> dict:
    """The lines that PyMuPDF passes over because the file gives their letters no width, in the form of its "rawdict"."""
    blocks = []
    for block in _members(text.this):
        if block.m_internal.type == pymupdf.mupdf.FZ_STEXT_BLOCK_TEXT:
            lines = [line for line in _members(block) if pymupdf.mupdf.FzRect(line.m_internal.bbox).fz_is_empty_rect()]
            blocks.append({"lines": [{"dir": (line.m_internal.dir.x, line.m_internal.dir.y),
                                      "spans": [_one_letter(char.m_internal) for char in _members(line)]} for line in lines]})
    return {"blocks": blocks}


def _members(container):
    """What a list of MuPDF holds. Its own iterator only works in a plain loop."""
    for member in container:
        yield member


def _one_letter(char) -> dict:
    """A character of MuPDF as a span of its own."""
    font = pymupdf.mupdf.FzFont(pymupdf.mupdf.ll_fz_keep_font(char.font))
    origin = char.origin.x, char.origin.y
    flags = 2 * font.fz_font_is_italic() + 4 * font.fz_font_is_serif() + 8 * font.fz_font_is_monospaced() + 16 * font.fz_font_is_bold()
    corners = char.quad
    box = min(corners.ul.x, corners.ll.x), min(corners.ul.y, corners.ur.y), max(corners.ur.x, corners.lr.x), max(corners.ll.y, corners.lr.y)
    return {"font": font.fz_font_name(), "size": char.size, "flags": flags, "color": char.argb & 0xFFFFFF, "origin": origin,
            "char_flags": char.flags, "chars": [{"c": chr(char.c), "origin": origin, "bbox": box, "synthetic": False}]}


def _note_what_is_seen(rows, unclipped):
    """Mark the characters that are not in the text page unclipped, which holds only what no clipping cuts off."""
    seen = {_place(c) for block in unclipped.extractRAWDICT()["blocks"] for line in block.get("lines", ())
            for span in line["spans"] for c in span["chars"]}
    for row in rows:
        for span in row["spans"]:
            for c in span["chars"]:
                c["seen"] = not c["bbox"] or _place(c) in seen


def _overlap(a, b) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _length(item) -> float:
    """How long a line is, measured along the writing direction."""
    return max(strip.end for strip in item.strips) - min(strip.start for strip in item.strips)


def redact(page, areas, fill=False, **what):
    """Apply redactions but keep the links, which MuPDF would remove as well."""
    prepare(page.parent, page)
    links = pagelinks.read(page)
    for r in areas:
        page.add_redact_annot(pymupdf.Rect(r), fill=fill, cross_out=False)
    page.apply_redactions(**what)
    left = [tuple(ln["from"]) for ln in pagelinks.read(page)]
    for ln in links:
        if tuple(ln["from"]) not in left:
            ln.pop("xref", None)
            ln.pop("id", None)
            page.insert_link(ln)


def _is_too_thin(char, size, dx, dy) -> bool:
    """Whether the file gives a letter no width. Marks that stand on another letter never have any."""
    a, b = extent([{"chars": [char]}], dx, dy)
    return b - a < 0.05 * size and unicodedata.category(char["c"][:1] or " ")[0] in "LN"


def _boxes(row):
    """The visible box of a line and the strips used to pick out its characters."""
    dx, dy = row["dir"]
    full, strips = None, []
    for s in row["spans"]:
        chars = [c for c in s["chars"] if c["bbox"]]
        if not chars:
            continue
        for c in chars:
            r = pymupdf.Rect(c["bbox"])
            if _is_too_thin(c, s["size"], dx, dy):
                r |= pymupdf.Point(r.x0 + LETTER * s["size"] * dx, r.y0 + LETTER * s["size"] * dy)
            full = r if full is None else pymupdf.Rect(min(full.x0, r.x0), min(full.y0, r.y0),
                                                       max(full.x1, r.x1), max(full.y1, r.y1))
        a, b = extent([{"chars": chars}], dx, dy)
        places = dict.fromkeys(tuple(c["origin"]) for c in chars if c["c"].strip() and not c.get("synthetic"))
        strips.append(Strip((dx, dy), s["size"], s["origin"][1] * dx - s["origin"][0] * dy, a, b, list(places)))
    return full, strips


def _thai(ch):
    return "ก" <= ch <= "๛"


def _font_group(name):
    # Some programs scatter one typeface over many small, nameless Type 3 fonts.
    return "Type3" if name.startswith("Type3") else name.split("+")[-1]


def _edition(name, exact) -> str:
    """What fonts share one scale. Two of one name may be different editions, which their tags keep apart."""
    return name if exact else _font_group(name)


def _widen_sara_am(spans, dx, dy):
    """Give SARA AM its real width.

    Many programs draw it as two glyphs and name only the first, which has no width.
    Without this the second glyph would be left behind when the text is removed.
    """
    chars = [(c, s["size"]) for s in spans for c in s["chars"]]
    for i, (c, size) in enumerate(chars):
        if c["c"] != "ำ":
            continue
        a, b = extent([{"chars": [c]}], dx, dy)
        if b - a > 0.2 * size:
            continue
        grow = 0.45 * size
        if i + 1 < len(chars):
            gap = extent([{"chars": [chars[i + 1][0]]}], dx, dy)[0] - b
            if 0.2 * size < gap < 0.8 * size:
                grow = gap
        x0, y0, x1, y1 = c["bbox"]
        gx, gy = grow * dx, grow * dy
        c["bbox"] = (x0 + min(gx, 0), y0 + min(gy, 0), x1 + max(gx, 0), y1 + max(gy, 0))


def _has_spaces(data):
    """Whether the file contains real space characters.

    Some programs (TeX, for one) only move to the next word. MuPDF fills in spaces
    there, but also between table cells, so those mean words only in such files.
    """
    return any(c["c"] == " " and not c.get("synthetic") for b in data["blocks"] for ln in b.get("lines", ())
               for s in ln["spans"] for c in s["chars"])


def _split_cells(lines, spaced=True):
    """Yield (direction, spans), cutting where a gap without a space marks a new cell."""
    for line in lines:
        dx, dy = (round(v, 4) for v in line["dir"])
        _widen_sara_am(line["spans"], dx, dy)
        spans, end = [], None
        for s in line["spans"]:
            part = None
            for c in s["chars"]:
                a, b = extent([{"chars": [c]}], dx, dy)
                blank = not c["c"].strip()
                if blank and c.get("synthetic") and end is not None:
                    if spaced and b - a > CELL_GAP * s["size"] or b - a > 0.9 * s["size"]:
                        continue  # leaves the gap, which starts a new cell below
                if end is not None and not blank and a - end > CELL_GAP * s["size"]:
                    yield (dx, dy), spans
                    spans, part = [], None
                if part is None:
                    part = {**s, "chars": [], "origin": c["origin"]}
                    spans.append(part)
                part["chars"].append(c)
                end = max(b, end) if end is not None and spans[0]["chars"][0] is not c else b
        if spans:
            yield (dx, dy), spans


def _join_same(runs):
    out = []
    for r in runs:
        if out and replace(out[-1], text="") == replace(r, text=""):
            out[-1] = replace(out[-1], text=out[-1].text + r.text)
        else:
            out.append(r)
    return out


def _group_paragraphs(rows):
    """Collect lines that belong to one paragraph, judged by their layout."""
    groups = []
    for row in rows:
        dx, dy = row["dir"]
        row["start"], row["end"] = extent(row["spans"], dx, dy)
        row["down"] = -row["origin"][0] * dy + row["origin"][1] * dx
        row["size"] = max(r.size for r in row["runs"])
        row["bold"] = all(r.bold for r in row["runs"])
    for row in rows:
        row["cell"] = any(o is not row and o["dir"] == row["dir"] and abs(o["down"] - row["down"]) < 0.3 * row["size"]
                          for o in rows)
        for g in reversed(groups):
            last = g[-1]
            size = row["size"]
            step = row["down"] - last["down"]
            steady = len(g) < 2 or abs(step - (last["down"] - g[-2]["down"])) < 0.3 * size
            if (not row["cell"] and not last["cell"] and last["note"] == row["note"] and last["dir"] == row["dir"] and 0.5 * size < step < 2.2 * size and steady
                    and abs(size - last["size"]) < 0.1 * size and row["bold"] == last["bold"]
                    and row["start"] < last["end"] and row["end"] > last["start"]
                    and abs(row["start"] - g[-1]["start"]) < 8 * size):
                g.append(row)
                break
        else:
            groups.append([row])
    out = []
    for g in groups:
        left, right = min(r["start"] for r in g), max(r["end"] for r in g)
        out.append([g[0]])
        for prev, row in zip(g, g[1:]):
            size = row["size"]
            # A short line ends a paragraph; an indented line starts one. The body
            # lines of a paragraph share the same left edge.
            short = right - prev["end"] > max(2.5 * size, 0.12 * (right - left))
            indented = row["start"] - left > 0.8 * size
            shifted = len(out[-1]) > 1 and abs(row["start"] - prev["start"]) > 0.5 * size
            if short or indented or shifted:
                out.append([row])
            else:
                out[-1].append(row)
    return out
