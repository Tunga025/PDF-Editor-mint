"""Writing the drawing of a page anew without some of its parts.

MuPDF's filter does the work. It has four gaps that would damage the rest of the
page, and all are closed here before it runs: it takes a form without resources
of its own for an empty one, it forgets the line width of outlined letters and where
lines of text start, and it loses the colours of pictures that lie in the
drawing itself with their own palette.
"""
import re

import pymupdf

_TOKEN = re.compile(rb"""
    (?P<skip>[\s\x00]+|%[^\r\n]*) |
    (?P<open><<|\[) | (?P<close>>>|\]) |
    (?P<hex><[0-9A-Fa-f\s]*>) |
    (?P<string>\() |
    (?P<name>/[^\s\x00()<>\[\]{}/%]*) |
    (?P<word>[^\s\x00()<>\[\]{}/%]+) |
    (?P<other>.)""", re.X | re.S)
_OUTLINED = re.compile(rb"\b[1256]\s+Tr\b")
_WIDTH = re.compile(rb"\d*\.?\d+")
_TEXT = re.compile(rb"\bBT\b")
_PALETTE = re.compile(rb"/(?:CS|ColorSpace)\s*\[")
_OPERANDS = {b"T*": 0, b"'": 1, b'"': 3}    # of the operators that start a new line of text
_SHORT_NAMES = {b"/I": b"/Indexed", b"/G": b"/DeviceGray", b"/RGB": b"/DeviceRGB", b"/CMYK": b"/DeviceCMYK"}
_ESCAPES = {b"n": b"\n", b"r": b"\r", b"t": b"\t", b"b": b"\b", b"f": b"\f"}


def tokens(data):
    """Yield (kind, start, end) for a content stream."""
    pos = 0
    while pos < len(data):
        m = _TOKEN.match(data, pos)
        kind, start, pos = m.lastgroup, pos, m.end()
        if kind == "skip":
            continue
        if kind == "string":
            depth = 1
            while pos < len(data) and depth:
                c = data[pos]
                pos += 2 if c == 0x5C else 1
                depth += (c == 0x28) - (c == 0x29)
        yield kind, start, pos
        if kind == "word" and data[start:pos] == b"ID":  # the raw bytes of an inline picture
            end = re.compile(rb"[\s\x00]EI(?=[\s\x00]|$)").search(data, pos)
            pos = end.end() if end else len(data)


def filter_page(doc, page, sanitizer):
    """Write the page's drawing anew; sanitizer says what to leave out."""
    prepare(doc, page)
    options = pymupdf._make_PdfFilterOptions(recurse=1, instance_forms=1, sanitize=1, sopts=sanitizer)
    pymupdf.mupdf.pdf_filter_page_contents(pymupdf._as_pdf_document(doc), pymupdf._as_pdf_page(page), options)


def prepare(doc, page):
    """Make the page safe for MuPDF's filter, which redaction uses too."""
    resources = own_resources(doc, page)
    if resources is None:
        return
    _lend_resources(doc, resources, set())
    _keep_line_widths(doc, page, resources)
    _place_page_lines(doc, page)
    _place_form_lines(doc, resources, set())
    _name_page_palettes(doc, page, resources)
    _name_form_palettes(doc, resources, set())


def own_resources(doc, page):
    """The xref of the page's resources, as an object of their own. None when there are none."""
    owner, seen = page.xref, set()
    while owner not in seen:
        seen.add(owner)
        kind, value = doc.xref_get_key(owner, "Resources")
        if kind == "xref":
            return int(value.split()[0])
        if kind == "dict":
            xref = doc.get_new_xref()
            doc.update_object(xref, value)
            doc.xref_set_key(page.xref, "Resources", f"{xref} 0 R")
            return xref
        kind, value = doc.xref_get_key(owner, "Parent")
        if kind != "xref":
            return None
        owner = int(value.split()[0])
    return None


def _forms(doc, resources):
    """The xrefs of the forms that some resources name."""
    kind, value = doc.xref_get_key(resources, "XObject")
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]), compressed=True)
    named = {int(n) for n in re.findall(r"(\d+) 0 R", value)} if kind in ("xref", "dict") else ()
    return [x for x in named if doc.xref_get_key(x, "Subtype")[1] == "/Form"]


def _lend_resources(doc, resources, seen):
    """Forms without resources use those of the drawing around them; say so in the form itself."""
    for form in _forms(doc, resources):
        if form in seen:
            continue
        seen.add(form)
        kind, value = doc.xref_get_key(form, "Resources")
        if kind == "null":
            doc.xref_set_key(form, "Resources", f"{resources} 0 R")
        elif kind == "xref":
            _lend_resources(doc, int(value.split()[0]), seen)
        elif kind == "dict":
            inner = doc.get_new_xref()
            doc.update_object(inner, value)
            doc.xref_set_key(form, "Resources", f"{inner} 0 R")
            _lend_resources(doc, inner, seen)


def _keep_line_widths(doc, page, resources):
    """Repeat each line width as a graphics state, which the filter never drops."""
    data = _drawing(page)
    if not _OUTLINED.search(data):
        return
    out, pos, widths, before = [], 0, {}, None
    for kind, a, b in tokens(data):
        if kind == "word" and data[a:b] == b"w" and before and _WIDTH.fullmatch(before):
            name = widths.setdefault(before.decode(), f"LineWidth{len(widths)}")
            out.append(data[pos:b] + f" /{name} gs ".encode())
            pos = b
        before = data[a:b] if kind == "word" else None
    if not widths:
        return
    _add_resources(doc, resources, "ExtGState", {name: f"<</LW {width}>>" for width, name in widths.items()})
    _set_drawing(doc, page, b"".join(out) + data[pos:])


def _place_page_lines(doc, page):
    data = _drawing(page)
    if _TEXT.search(data):
        _set_drawing(doc, page, _with_places(data))


def _place_form_lines(doc, resources, seen):
    for form in _forms(doc, resources):
        if form in seen:
            continue
        seen.add(form)
        data = doc.xref_stream(form) or b""
        if _TEXT.search(data):
            doc.update_stream(form, _with_places(data))
        kind, value = doc.xref_get_key(form, "Resources")
        if kind == "xref":
            _place_form_lines(doc, int(value.split()[0]), seen)


def _with_places(data) -> bytes:
    """The drawing with the start of every line of text spelled out.

    MuPDF forgets the leading, and moves text by the width of what was dropped from the text object before.
    """
    out, pos, leading, kept, before = [], 0, 0.0, [], [(0, 0)] * 3
    for kind, a, b in tokens(data):
        word = data[a:b] if kind == "word" else b""
        if word in (b"TL", b"TD"):
            given = _number(data[slice(*before[-1])])
            leading = given if word == b"TL" else -given
        elif word == b"q":
            kept.append(leading)
        elif word == b"Q" and kept:
            leading = kept.pop()
        elif word == b"BT":
            out.append(data[pos:b] + b" 1 0 0 1 0 0 Tm")
            pos = b
        elif word in _OPERANDS:
            count = _OPERANDS[word]
            out.append(data[pos:before[-count][0] if count else a])
            out.append(_new_line(leading, [data[slice(*place)] for place in before[3 - count:]]))
            pos = b
        before = [*before[1:], (a, b)]
    return b"".join(out) + data[pos:]


def _new_line(leading, operands) -> bytes:
    """What T*, ' and " do, in single steps. The operands are the last of: space between words, between letters, text."""
    *spaces, text = operands or [b""]
    settings = [value + name for value, name in zip(spaces, (b" Tw ", b" Tc "))]
    return b"".join([*settings, f"0 {-leading:.6f} Td ".encode(), text + b" Tj" if text else b""])


def _number(text) -> float:
    try:
        return float(text)
    except ValueError:
        return 0.0


def _drawing(page) -> bytes:
    """The page's content stream, empty when it is too damaged or too large to read."""
    try:
        return page.read_contents()
    except Exception:  # the filter decides for itself what to make of it
        return b""


def _set_drawing(doc, page, data):
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, data, new=True)
    page.set_contents(xref)


def _add_resources(doc, resources, category, entries):
    kind, value = doc.xref_get_key(resources, category)
    if kind == "xref":
        owner, path = int(value.split()[0]), ""
    else:
        owner, path = resources, category + "/"
        if kind != "dict":
            doc.xref_set_key(resources, category, "<<>>")
    for name, entry in entries.items():
        doc.xref_set_key(owner, path + name, entry)


# -- pictures that lie in the drawing itself ------------------------------------

def _name_page_palettes(doc, page, resources):
    data, palettes = _named_palettes(_drawing(page), resources)
    if palettes:
        _add_resources(doc, resources, "ColorSpace", palettes)
        _set_drawing(doc, page, data)


def _name_form_palettes(doc, resources, seen):
    for form in _forms(doc, resources):
        if form in seen:
            continue
        seen.add(form)
        kind, value = doc.xref_get_key(form, "Resources")
        if kind != "xref":
            continue
        inner = int(value.split()[0])
        data, palettes = _named_palettes(doc.xref_stream(form) or b"", form)
        if palettes:
            _add_resources(doc, inner, "ColorSpace", palettes)
            doc.update_stream(form, data)
        _name_form_palettes(doc, inner, seen)


def _named_palettes(data, owner):
    """(data with a name for every palette written inside a picture, {name: palette})."""
    if not _PALETTE.search(data):
        return data, {}
    out, pos, names = [], 0, {}
    for start, end in _palette_spots(data):
        palette = _spelled_out(data[start:end])
        if palette is None:
            continue
        name = names.setdefault(palette, f"Palette{owner}x{len(names)}")
        out.append(data[pos:start] + f"/{name} ".encode())
        pos = end
    return b"".join(out) + data[pos:], {name: palette for palette, name in names.items()}


def _palette_spots(data):
    """Yield (start, end) of every colour space given as a list in the head of an inline picture."""
    in_head, key, start, depth = False, b"", None, 0
    for kind, a, b in tokens(data):
        text = data[a:b]
        if kind == "word" and text in (b"BI", b"ID"):
            in_head, start = text == b"BI", None
        elif in_head and kind == "open":
            if start is None and text == b"[" and key in (b"/CS", b"/ColorSpace"):
                start, depth = a, 0
            depth += 1
        elif start is not None and kind == "close":
            depth -= 1
            if not depth:
                yield start, b
                start = None
        key = text


def _spelled_out(palette):
    """The colour space with the full names used outside pictures. None when it can't be told what it means."""
    out = []
    for kind, a, b in tokens(palette):
        text = palette[a:b]
        if kind == "name":
            text = _SHORT_NAMES.get(text, text)
            if text not in _SHORT_NAMES.values():
                return None
        elif kind == "string":
            text = b"<" + _string_bytes(text[1:-1]).hex().encode() + b">"
        out.append(text)
    return b" ".join(out).decode("latin-1")


def _string_bytes(text):
    """What a string in brackets stands for."""
    def plain(match):
        escaped = match[1]
        if escaped[:1].isdigit():
            return bytes([int(escaped, 8) & 255])
        return b"" if escaped in (b"\n", b"\r", b"\r\n") else _ESCAPES.get(escaped, escaped)
    return re.sub(rb"\\([0-7]{1,3}|\r\n|.)", plain, text, flags=re.S)


# -- annotations ----------------------------------------------------------------

def separate_annotations(page):
    """Make objects of the annotations that are written inside the page itself.

    Any change to the page object would otherwise replace them, and MuPDF would go on
    drawing the ones it had read before: highlights vanish and notes get wrong pictures.
    """
    pdf = pymupdf._as_pdf_document(page.parent, required=False)
    if not pdf.m_internal:
        return
    annotations = pymupdf.mupdf.pdf_dict_gets(pymupdf._as_pdf_page(page).obj(), "Annots")
    for n in range(annotations.pdf_array_len()):
        one = annotations.pdf_array_get(n)
        if one.pdf_is_dict() and not one.pdf_is_indirect():
            annotations.pdf_array_put(n, pdf.pdf_add_object(one))


# -- checking -------------------------------------------------------------------


def differs_outside(before, after, box, limit=100) -> bool:
    """Whether two pictures (width, height, stride, RGB bytes) differ in more than limit dots outside box."""
    width, height, stride, old = before
    if after[:3] != before[:3]:
        return True
    new, count = after[3], 0
    x0, y0, x1, y1 = (int(v) for v in box)
    x0, x1 = max(0, min(width, x0)), max(0, min(width, x1 + 1))
    for y in range(height):
        parts = ((0, x0), (x1, width)) if y0 <= y <= y1 else ((0, width),)
        for a, b in parts:
            row = slice(y * stride + 3 * a, y * stride + 3 * b)
            if old[row] != new[row]:
                count += _different(old[row], new[row])
        if count > limit:
            return True
    return False


def _different(old, new):
    """How many dots differ clearly in red, green or blue."""
    if len(old) != len(new):
        return max(len(old), len(new)) // 3
    clear = [abs(a - b) > 60 for a, b in zip(old, new)]
    return sum(map(any, zip(clear[::3], clear[1::3], clear[2::3])))
