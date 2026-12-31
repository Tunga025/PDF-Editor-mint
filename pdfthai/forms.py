"""Filling in the fields of a form.

MuPDF can only write Latin letters into fields, so the drawing of a field with text is made here,
with shaped Thai and the font inside the file.
"""
import re
from dataclasses import dataclass, replace
from enum import Enum

import pymupdf

from . import thai
from .writer import Run, measure, wrap, write_lines

TURNS = {0: (1, 0, 0, 1), 90: (0, 1, -1, 0), 180: (-1, 0, 0, -1), 270: (0, -1, 1, 0)}
FAMILY = "Sarabun"
SIDE = 2                    # points between the edge of a field and its text
LARGEST, SMALLEST = 12.0, 5.0
LINE = 1.4                  # from one baseline to the next, as a part of the size
READ_ONLY, MULTILINE, COMB = 1, 1 << 12, 1 << 24   # flags of the PDF standard
CENTERED, RIGHT = 1, 2


class Kind(Enum):
    TEXT = "text"
    CHECK = "check"       # check boxes and round buttons
    CHOICE = "choice"     # one of several words


_KINDS = {pymupdf.PDF_WIDGET_TYPE_TEXT: Kind.TEXT, pymupdf.PDF_WIDGET_TYPE_CHECKBOX: Kind.CHECK,
          pymupdf.PDF_WIDGET_TYPE_RADIOBUTTON: Kind.CHECK, pymupdf.PDF_WIDGET_TYPE_COMBOBOX: Kind.CHOICE,
          pymupdf.PDF_WIDGET_TYPE_LISTBOX: Kind.CHOICE}


@dataclass(frozen=True)
class Field:
    xref: int
    kind: Kind
    box: tuple          # on the page before it is rotated
    name: str           # what the form calls it, for people
    value: str
    checked: bool
    options: tuple      # the words to choose from
    multiline: bool
    longest: int        # the most letters it takes, 0 for any number

    def holds(self, x, y) -> bool:
        x0, y0, x1, y1 = self.box
        return x0 <= x <= x1 and y0 <= y <= y1


def _widgets(page):
    """The fields that can be read; damaged ones are left out."""
    for xref in [xref for xref, kind, _ in page.annot_xrefs() if kind == pymupdf.PDF_ANNOT_WIDGET]:
        try:
            widget = page.load_widget(xref)
        except Exception:  # MuPDF has many kinds of errors for damaged files
            continue
        if widget:
            yield widget


def read(page) -> list[Field]:
    """The fields of a page that the person may fill in."""
    return [_field(widget) for widget in _widgets(page)
            if widget.field_type in _KINDS and not widget.field_flags & READ_ONLY]


def _field(widget) -> Field:
    kind, value = _KINDS[widget.field_type], widget.field_value
    options = tuple(option if isinstance(option, str) else option[1] for option in widget.choice_values or ())
    checked = kind == Kind.CHECK and value not in (False, None, "", "Off")
    return Field(widget.xref, kind, tuple(widget.rect), widget.field_label or widget.field_name or "",
                 "" if kind == Kind.CHECK or value is None else str(value), checked, options,
                 kind == Kind.TEXT and bool(widget.field_flags & MULTILINE), widget.text_maxlen or 0)


def fill(catalogue, pdf, pno, field, value):
    """Write a value into a field: words, or whether it is checked."""
    page = pdf[pno]   # has to live as long as its widget
    widget = page.load_widget(field.xref)
    if field.kind == Kind.CHECK:
        widget.field_value = bool(value)
        widget.update()
        return
    words = thai.normalize(value.replace("\r\n", "\n"))
    owner = _owner(pdf, field.xref)
    pdf.xref_set_key(owner, "V", pymupdf.get_pdf_str(_stored(pdf, owner, field, words)))
    pdf.xref_set_key(owner, "RV", "null")   # the same words with their looks, which would now be wrong
    pdf.xref_set_key(owner, "I", "null")
    look = _Look(widget)
    for xref in _places(pdf, owner, field.xref):
        _draw(catalogue, pdf, xref, look, words)


class _Look:
    """What a form says about the looks of a field. The field itself can't be asked while pages are added."""

    def __init__(self, widget):
        color = tuple(widget.text_color or (0, 0, 0))
        self.color = color if len(color) == 3 else color * 3 if len(color) == 1 else (0, 0, 0)
        self.size = widget.text_fontsize or LARGEST
        self.background, self.border = widget.fill_color, widget.border_color
        self.border_width = widget.border_width or 0
        is_text = widget.field_type == pymupdf.PDF_WIDGET_TYPE_TEXT
        self.multiline = is_text and bool(widget.field_flags & MULTILINE)
        divided = is_text and widget.field_flags & COMB and not self.multiline
        self.boxes = (widget.text_maxlen or 0) if divided else 0   # one for each letter


def _stored(pdf, owner, field, words) -> str:
    """Choices can have a short name in the file, which is what gets stored."""
    if field.kind != Kind.CHOICE:
        return words
    kind, value = pdf.xref_get_key(owner, "Opt")
    pairs = re.findall(r"\[\s*(\((?:\\.|[^\\)])*\)|<[^>]*>)\s*(?:\((?:\\.|[^\\)])*\)|<[^>]*>)\s*\]", value) if kind == "array" else ()
    if len(pairs) != len(field.options) or words not in field.options:
        return words
    return _words(pairs[field.options.index(words)])


def _words(value) -> str:
    """The text of a PDF string."""
    if value.startswith("<"):
        data = bytes.fromhex(re.sub(r"\s", "", value.strip("<>")))
        return data[2:].decode("utf-16-be", "replace") if data[:2] == b"\xfe\xff" else data.decode("latin-1")
    return re.sub(r"\\([()\\])", r"\1", value[1:-1])


def _owner(pdf, xref) -> int:
    """The object that holds the name and the value: the field itself, or its parent when it is shown in several places."""
    kind, parent = pdf.xref_get_key(xref, "Parent")
    if pdf.xref_get_key(xref, "T")[0] == "null" and kind == "xref":
        return int(parent.split()[0])
    return xref


def _places(pdf, owner, xref) -> list[int]:
    """Every place where the field is shown."""
    kind, kids = pdf.xref_get_key(owner, "Kids")
    return [int(number) for number in re.findall(r"(\d+) 0 R", kids)] if owner != xref and kind == "array" else [xref]


def _draw(catalogue, pdf, xref, look, words):
    """Give a field a drawing with these words in it."""
    x0, y0, x1, y1 = (float(part) for part in pdf.xref_get_key(xref, "Rect")[1].strip("[] ").split())
    turned = _turn(pdf, xref)
    width, height = abs(x1 - x0), abs(y1 - y0)
    if turned in (90, 270):
        width, height = height, width
    if width < 1 or height < 1:
        return
    sheet = pdf.new_page(-1, width=max(width, 3), height=max(height, 3))
    try:
        frame = _frame(look, width, height)
        lines = _lines(catalogue, pdf, xref, look, words, width, height)
        if lines:
            write_lines(catalogue, sheet, lines)
        letters = sheet.read_contents()
        resources = pdf.xref_get_key(sheet.xref, "Resources")[1]
    finally:
        pdf.delete_page(-1)
    a, b, c, d = TURNS[turned]
    drawing = pdf.get_new_xref()
    pdf.update_object(drawing, f"<</Type/XObject/Subtype/Form/BBox[0 0 {width:.3f} {height:.3f}]/Matrix[{a} {b} {c} {d} 0 0]"
                            f"/Resources {resources if resources != 'null' else '<<>>'}>>")
    pdf.update_stream(drawing, frame + b"/Tx BMC q " + letters + b" Q EMC", new=True)
    pdf.xref_set_key(xref, "AP", f"<</N {drawing} 0 R>>")


def _turn(pdf, xref) -> int:
    kind, value = pdf.xref_get_key(xref, "MK/R")
    return int(value) % 360 // 90 * 90 if kind == "int" else 0


def _frame(look, width, height) -> bytes:
    """The background and border that the form gives a field."""
    out = []
    if look.background:
        out.append(f"{_ink(look.background, 'g', 'rg', 'k')} 0 0 {width:.3f} {height:.3f} re f")
    line = look.border_width
    if look.border and line:
        out.append(f"{_ink(look.border, 'G', 'RG', 'K')} {line:.3f} w {line / 2:.3f} {line / 2:.3f} "
                   f"{width - line:.3f} {height - line:.3f} re S")
    return (" ".join(["q", *out, "Q "]) if out else "").encode("ascii")


def _ink(color, gray, rgb, cmyk) -> str:
    operator = {1: gray, 3: rgb, 4: cmyk}.get(len(color), rgb)
    return " ".join(f"{part:.3f}" for part in color) + f" {operator}"


def _lines(catalogue, pdf, xref, look, words, width, height) -> list:
    """[(origin, runs, 0), ...] for the words of a field, no larger than it has room for."""
    if not words.strip():
        return []
    style, several = Run("", FAMILY, look.size, look.color), look.multiline
    if look.boxes:
        return _comb(catalogue, style, words, width, height, look.boxes)
    broken, size = _fitted(catalogue, style, words, width - 2 * SIDE, height, several)
    align = _alignment(pdf, xref)
    first = SIDE + size if several else (height + 0.62 * size) / 2
    out = []
    for number, line in enumerate(broken):
        spare = width - 2 * SIDE - measure(catalogue, line)
        shift = spare / 2 if align == CENTERED else spare if align == RIGHT else 0
        out.append(((SIDE + max(0, shift), first + number * LINE * size), line, 0.0))
    return out


def _fitted(catalogue, style, words, width, height, several) -> tuple[list, float]:
    """The lines, and the size of their letters: smaller than wanted when they have no room."""
    size = min(style.size, LARGEST if several else max(SMALLEST, 0.72 * height))
    paragraphs = words.split("\n") if several else [words.replace("\n", " ")]
    while True:
        runs = [[replace(style, text=part, size=size)] for part in paragraphs]
        lines = [line for part in runs for line in (wrap(catalogue, part, width) if several and part[0].text else [part])]
        fits = (size * (1.3 + LINE * (len(lines) - 1)) <= height - SIDE if several else measure(catalogue, lines[0]) <= width)
        if fits or size <= SMALLEST:
            return lines, size
        size = max(SMALLEST, size * 0.95)


def _comb(catalogue, style, words, width, height, count) -> list:
    """One letter with its marks in each of the boxes of a field that is divided."""
    size, step = min(style.size, 0.72 * height), width / count
    letters = re.findall(r".[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]*", words.replace("\n", " "))[:count]
    runs = [[replace(style, text=letter, size=size)] for letter in letters]
    return [(((number + 0.5) * step - measure(catalogue, run) / 2, (height + 0.62 * size) / 2), run, 0.0)
            for number, run in enumerate(runs) if run[0].text.strip()]


def _alignment(pdf, xref) -> int:
    """0 left, 1 centred, 2 right. A field can take it over from its parent."""
    while True:
        kind, value = pdf.xref_get_key(xref, "Q")
        if kind == "int":
            return int(value)
        kind, parent = pdf.xref_get_key(xref, "Parent")
        if kind != "xref":
            return 0
        xref = int(parent.split()[0])
