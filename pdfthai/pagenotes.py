"""Text that lies on a page but not in its drawing: form fields, and text boxes and stamps from other programs.

Each has a small drawing of its own. To edit its text, that drawing is first made part of the page.
"""
import pymupdf

from . import signatures
from .contentfilter import own_resources

_MARKUP = (pymupdf.PDF_ANNOT_HIGHLIGHT, pymupdf.PDF_ANNOT_UNDERLINE, pymupdf.PDF_ANNOT_SQUIGGLY, pymupdf.PDF_ANNOT_STRIKE_OUT)
_NEVER_SHOWN = pymupdf.PDF_ANNOT_IS_HIDDEN | pymupdf.PDF_ANNOT_IS_NO_VIEW


def with_text(page):
    """Yield (xref, text page) for every field and note whose text is seen on the page."""
    for note in _all(page):
        if note.flags & _NEVER_SHOWN or signatures.is_ours(note):
            continue
        yield note.xref, note.get_textpage(flags=pymupdf.TEXT_PRESERVE_WHITESPACE)


def _all(page):
    """Notes and fields. A digital signature is left out: changing its text would make it a false one."""
    yield from page.annots()
    yield from (field._annot for field in _fields(page) if field.field_type != pymupdf.PDF_WIDGET_TYPE_SIGNATURE)


def _fields(page):
    """The form fields, without those that are too damaged to be read."""
    for xref in [xref for xref, kind, _ in page.annot_xrefs() if kind == pymupdf.PDF_ANNOT_WIDGET]:
        try:
            field = page.load_widget(xref)
        except Exception:  # MuPDF has many kinds of errors for damaged files
            continue
        if field:
            yield field


def digital_signatures(page) -> list:
    """The places of digital signatures."""
    return [tuple(field.rect) for field in _fields(page) if field.field_type == pymupdf.PDF_WIDGET_TYPE_SIGNATURE]


def with_what_lies_below(page, xref) -> list:
    """The note itself and before it, in the order of drawing, the notes and fields that it covers.

    Once the note is part of the page, one of these would hide it if it stayed above the page.
    """
    boxes = {note.xref: note.rect for note in _all(page) if not note.flags & _NEVER_SHOWN and not signatures.is_ours(note)
             and note.type[0] not in _MARKUP}
    drawn = [other for other, *_ in page.annot_xrefs()]
    out = [xref]
    for other in reversed(drawn[:drawn.index(xref)] if xref in drawn else []):
        if other in boxes and any(boxes[other].intersects(boxes.get(above, page.rect)) for above in out):
            out.insert(0, other)
    return out


def in_box(page, box) -> list:
    """The form fields and notes with a middle inside a box, in the order of drawing. Text below them would not be seen."""
    boxes = {note.xref: note.rect for note in _all(page) if not note.flags & _NEVER_SHOWN and not signatures.is_ours(note)
             and note.type[0] not in _MARKUP}
    middles = {xref: (rect.tl + rect.br) / 2 for xref, rect in boxes.items()}
    return [xref for xref, *_ in page.annot_xrefs() if xref in middles and box.holds(*middles[xref])]


def join_to_page(page, xref):
    """Draw a field or note as part of the page, where it was, and remove the field or note itself."""
    doc = page.parent
    drawing = None if _is_out_of_date(page, xref) else _drawing(doc, xref)
    drawing = drawing or _made_up_drawing(page, xref)
    if drawing is None:
        return
    a, b, c, d, e, f = _placing(doc, xref, drawing)
    page.wrap_contents()
    name = _name_on_page(page, drawing)
    stream = doc.get_new_xref()
    doc.update_object(stream, "<<>>")
    doc.update_stream(stream, f"q {a:.6f} {b:.6f} {c:.6f} {d:.6f} {e:.4f} {f:.4f} cm /{name} Do Q\n".encode(), new=True)
    parts = " ".join(f"{part} 0 R" for part in [*page.get_contents(), stream])
    doc.xref_set_key(page.xref, "Contents", f"[{parts}]")
    _remove(page, xref)


def _drawing(doc, xref) -> int | None:
    """The xref of what is shown for a note: its appearance, in the state that it is in."""
    kind, value = doc.xref_get_key(xref, "AP/N")
    if kind == "xref" and not doc.xref_is_stream(int(value.split()[0])) or kind == "dict":
        state = doc.xref_get_key(xref, "AS")[1].lstrip("/")
        owner, path = (int(value.split()[0]), state) if kind == "xref" else (xref, f"AP/N/{state}")
        kind, value = doc.xref_get_key(owner, path)
    return int(value.split()[0]) if kind == "xref" else None


def _is_out_of_date(page, xref) -> bool:
    """Whether the file says that the drawings of its fields have to be made again."""
    doc = page.parent
    return doc.xref_get_key(doc.pdf_catalog(), "AcroForm/NeedAppearances")[1] == "true" and bool(_field(page, xref))


def _made_up_drawing(page, xref) -> int | None:
    """Some files leave it to the program to draw a note from its text. Keep that drawing in the file."""
    field = _field(page, xref)
    if field:
        field.update()
    else:
        _note(page, xref).update()
    return _drawing(page.parent, xref)


def _numbers(doc, xref, key, otherwise):
    kind, value = doc.xref_get_key(xref, key)
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]), compressed=True)
    try:
        found = tuple(float(word) for word in value.strip("[] ").split())
    except ValueError:
        return otherwise
    return found if len(found) == len(otherwise) else otherwise


def _placing(doc, xref, drawing):
    """The matrix that puts the drawing into the note's place (PDF 32000-1, 12.5.5, algorithm 8.1)."""
    x0, y0, x1, y1 = _numbers(doc, xref, "Rect", (0, 0, 0, 0))
    place = min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)
    u0, v0, u1, v1 = _numbers(doc, drawing, "BBox", (0, 0, 1, 1))
    a, b, c, d, e, f = _numbers(doc, drawing, "Matrix", (1, 0, 0, 1, 0, 0))
    corners = [(a * u + c * v + e, b * u + d * v + f) for u in (u0, u1) for v in (v0, v1)]
    left, bottom = (min(corner[n] for corner in corners) for n in (0, 1))
    wide, high = (max(corner[n] for corner in corners) - low for n, low in ((0, left), (1, bottom)))
    across = (place[2] - place[0]) / wide if wide else 1
    up = (place[3] - place[1]) / high if high else 1
    return across, 0, 0, up, place[0] - left * across, place[1] - bottom * up


def _name_on_page(page, drawing) -> str:
    """Name the drawing among the page's resources."""
    doc = page.parent
    doc.xref_set_key(drawing, "Type", "/XObject")
    doc.xref_set_key(drawing, "Subtype", "/Form")
    if own_resources(doc, page) is None:
        doc.xref_set_key(page.xref, "Resources", "<<>>")
    resources = own_resources(doc, page)
    kind, value = doc.xref_get_key(resources, "XObject")
    owner, path = (int(value.split()[0]), "") if kind == "xref" else (resources, "XObject/")
    if kind == "null":
        doc.xref_set_key(resources, "XObject", "<<>>")
    name = f"Note{drawing}"
    doc.xref_set_key(owner, path + name, f"{drawing} 0 R")
    return name


def _field(page, xref):
    return next((field for field in _fields(page) if field.xref == xref), None)


def _note(page, xref):
    return next(note for note in page.annots() if note.xref == xref)


def _remove(page, xref):
    field = _field(page, xref)
    if field:
        page.delete_widget(field)
    else:
        page.delete_annot(_note(page, xref))
