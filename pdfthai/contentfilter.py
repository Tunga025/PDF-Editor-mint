"""Writing the drawing of a page anew without some of its parts.

MuPDF's filter does the work. It has two gaps that would damage the rest of the
page, and both are closed here before it runs: it takes a form without resources
of its own for an empty one, and it forgets the line width of outlined letters.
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
    resources = _own_resources(doc, page)
    if resources is None:
        return
    _lend_resources(doc, resources, set())
    _keep_line_widths(doc, page, resources)


def _own_resources(doc, page):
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
    try:
        data = page.read_contents()
    except Exception:  # too damaged or too large to read; the filter decides for itself
        return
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
    _add_states(doc, resources, {name: f"<</LW {width}>>" for width, name in widths.items()})
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, b"".join(out) + data[pos:], new=True)
    page.set_contents(xref)


def _add_states(doc, resources, states):
    kind, value = doc.xref_get_key(resources, "ExtGState")
    if kind == "xref":
        owner, path = int(value.split()[0]), ""
    else:
        owner, path = resources, "ExtGState/"
        if kind != "dict":
            doc.xref_set_key(resources, "ExtGState", "<<>>")
    for name, state in states.items():
        doc.xref_set_key(owner, path + name, state)


def differs_outside(before, after, box, limit=400) -> bool:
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
    return sum(abs(a - b) > 60 for a, b in zip(old[1::3], new[1::3]))
