"""Find watermarks and lift them out of a page without touching what lies under or over them.

Four kinds are recognised: parts that the file itself names as a watermark, large
slanted or pale text, see-through or repeated pictures, and pale letters drawn as shapes.
A watermark that is part of a scanned picture cannot be told apart from the page.
"""
import math
import re
from dataclasses import dataclass, field

import pymupdf

from . import thai
from .document import _boxes, _drop_glyphs

NAMED, NOTE, TEXT, PICTURE, SHAPE = "named", "note", "text", "picture", "shape"
_WORD = re.compile(rb"watermark", re.I)


@dataclass
class Mark:
    """One watermark, wherever it occurs."""
    kind: str
    label: str
    places: dict = field(default_factory=dict)  # page number: what to remove there
    sure: bool = True                           # whether it is plainly a watermark


# -- parts named as watermarks in the page's drawing ----------------------------

_TOKEN = re.compile(rb"""
    (?P<skip>[\s\x00]+|%[^\r\n]*) |
    (?P<open><<|\[) | (?P<close>>>|\]) |
    (?P<hex><[0-9A-Fa-f\s]*>) |
    (?P<string>\() |
    (?P<name>/[^\s\x00()<>\[\]{}/%]*) |
    (?P<word>[^\s\x00()<>\[\]{}/%]+) |
    (?P<other>.)""", re.X | re.S)


def _tokens(data):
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


def _named_sections(doc, page):
    """[(start, end), ...] of the marked sections that are watermarks, in the page's contents."""
    data = page.read_contents()
    if b"BDC" not in data:
        return data, []
    found, stack, args = [], [], []
    for kind, a, b in _tokens(data):
        if kind != "word" or data[a:b] in (b"true", b"false", b"null") or data[a:a + 1] in b"+-.0123456789":
            args.append((a, b))
            continue
        word = data[a:b]
        if word in (b"BDC", b"BMC"):
            start = args[0][0] if args else a
            stack.append((start, word == b"BDC" and _is_watermark(doc, page, data[start:a])))
        elif word == b"EMC" and stack:
            start, wanted = stack.pop()
            if wanted and not any(w for _, w in stack) and _balanced(data[start:b]):
                found.append((start, b))
        args = []
    return data, found


def _is_watermark(doc, page, operands):
    tag, _, rest = operands.strip().partition(b" ") if b"<<" not in operands else operands.partition(b"<<")
    if b"<<" in operands:
        return tag.strip() == b"/Artifact" and bool(_WORD.search(rest))
    names = re.findall(rb"/([^\s/]+)", operands)
    if len(names) != 2:
        return False
    kind, value = doc.xref_get_key(page.xref, "Resources")
    owner, path = (int(value.split()[0]), "") if kind == "xref" else (page.xref, "Resources/")
    kind, value = doc.xref_get_key(owner, f"{path}Properties/{names[1].decode('latin-1')}")
    if kind == "xref":
        value = doc.xref_object(int(value.split()[0]), compressed=True)
    if kind not in ("xref", "dict"):
        return False
    if names[0] == b"OC":  # a layer, known by its name
        title = re.search(r"/Name\s*(\(.*?\)|<[^>]*>)", value, re.S)
        text = pymupdf.pdf_str_to_text(title[1]) if title and hasattr(pymupdf, "pdf_str_to_text") else _plain(title)
        return "watermark" in text.lower() or "ลายน้ำ" in thai.normalize(text)
    return names[0] == b"Artifact" and bool(_WORD.search(value.encode("latin-1", "replace")))


def _plain(match):
    if not match:
        return ""
    raw = match[1]
    if raw.startswith("<"):
        data = bytes.fromhex("".join(raw[1:-1].split()))
        return data.decode("utf-16" if data[:2] in (b"\xfe\xff", b"\xff\xfe") else "latin-1", "replace")
    return raw[1:-1]


def _balanced(data):
    words = [data[a:b] for kind, a, b in _tokens(data) if kind == "word"]
    return words.count(b"q") == words.count(b"Q") and words.count(b"BT") == words.count(b"ET")


def _cut_sections(doc, page):
    data, sections = _named_sections(doc, page)
    if not sections:
        return False
    out, pos = [], 0
    for a, b in sections:
        out.append(data[pos:a])
        pos = b
    out.append(data[pos:])
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, b"\n".join(out), new=True)
    page.set_contents(xref)
    page.clean_contents()  # lets go of the pictures and fonts that only the watermark used
    return True


# -- finding --------------------------------------------------------------------


def find(document, progress=lambda done: True) -> list[Mark]:
    """All likely watermarks, the plainest first. progress is told the pages done and may return False to stop."""
    marks, clean = {}, None
    doc = document.doc
    for pno in range(doc.page_count):
        page = doc[pno]
        notes = [a.xref for a in page.annots(types=[pymupdf.PDF_ANNOT_WATERMARK])]
        if notes:
            _add(marks, (NOTE,), "ลายน้ำที่แปะไว้บนหน้า", pno, notes)
        if _named_sections(doc, page)[1]:
            _add(marks, (NAMED,), "ลายน้ำที่ระบุไว้ในไฟล์", pno, True)
    if (NAMED,) in marks:  # look for the other kinds in what is left
        clean = pymupdf.open("pdf", doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_NONE))
        for pno in marks[(NAMED,)].places:
            _cut_sections(clean, clean[pno])
    loose = {}
    count = doc.page_count
    for pno in range(count):
        if not progress(pno):
            break
        _look_at_page((clean or doc)[pno], pno, loose)
    if clean:
        clean.close()
    for key, (mark, traits) in loose.items():
        often = len(mark.places) >= max(2, 0.5 * count)
        good = _judge(key[0], often, traits)
        if good is not None:
            mark.sure = good
            marks[key] = mark
    return sorted(marks.values(), key=lambda m: (not m.sure, -len(m.places)))


def _judge(kind, often, traits):
    """True: plainly a watermark. False: perhaps, so the person has to tick it. None: no."""
    if kind == TEXT:
        if traits["slanted"]:
            return traits["pale"] or often or traits["over"]
        if traits["pale"] and traits["over"] and traits["central"]:
            return True
        return None
    if kind == PICTURE:
        if traits["whole"] and not traits["clear"]:
            return None  # a scan or a page background
        if not traits["over"] or not (often or traits["clear"]):
            return None
        return often and traits["clear"]  # a solid picture on every page may well be decoration
    return (often and traits["slanted"]) if traits["over"] else None


def _add(marks, key, label, pno, what):
    marks.setdefault(key, Mark(key[0], label)).places[pno] = what


def _look_at_page(page, pno, loose):
    rotation = page.rotation
    if rotation:
        page.set_rotation(0)
    try:
        sheet = page.rect
        rows = _text_rows(page)
        marked, body = [], []
        for row in rows:
            dx, dy = row["dir"]
            row["slanted"] = min(abs(dx), abs(dy)) > 0.15
            big = row["size"] >= 18 if row["slanted"] else row["size"] >= 24
            (marked if big and (row["slanted"] or row["pale"]) else body).append(row)
        boxes = [r["box"] for r in body]
        for row in marked:
            key = TEXT, row["text"], round(row["size"])
            traits = {"slanted": row["slanted"], "pale": row["pale"], "over": _over(row["box"], boxes),
                      "central": _central(row["box"], sheet)}
            _collect(loose, key, f"ข้อความ “{row['text'][:40]}”", pno, _boxes(row)[1], traits)
        for info in page.get_image_info(hashes=True):
            box = pymupdf.Rect(info["bbox"])
            seen = box & sheet
            if seen.is_empty or abs(seen) < 0.05 * abs(sheet) or not _central(seen, sheet):
                continue
            traits = {"whole": abs(seen) > 0.85 * abs(sheet), "clear": bool(info.get("has-mask")), "over": _over(seen, boxes)}
            _collect(loose, (PICTURE, info["digest"], round(box.width), round(box.height)), "รูปภาพ", pno, [box], traits)
        _look_at_shapes(page, pno, sheet, boxes, loose)
    finally:
        if rotation:
            page.set_rotation(rotation)


def _collect(loose, key, label, pno, what, traits):
    mark, old = loose.setdefault(key, (Mark(key[0], label), dict.fromkeys(traits, False)))
    mark.places.setdefault(pno, []).extend(what)
    for name, value in traits.items():
        old[name] = old[name] or value


def _text_rows(page):
    """Lines of text; the pieces of one slanted line are joined."""
    data = page.get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    rows = {}
    for block in data["blocks"]:
        for line in block.get("lines", ()):
            dx, dy = (round(v, 2) for v in line["dir"])
            for s in line["spans"]:
                if not any(c["c"].strip() for c in s["chars"]):
                    continue
                x, y = s["chars"][0]["origin"]
                base = y * line["dir"][0] - x * line["dir"][1]
                flat = abs(dx) == 1 or abs(dy) == 1
                key = (dx, dy, round(s["size"]), s["color"], s.get("alpha", 255), round(base / 3), block["number"] if flat else -1)
                rows.setdefault(key, {"dir": line["dir"], "spans": []})["spans"].append(s)
    out = []
    for (_, _, _, color, alpha, *_), row in rows.items():
        dx, dy = row["dir"]
        chars = [(c["origin"][0] * dx + c["origin"][1] * dy, i, c["c"]) for i, c in
                 enumerate(c for s in row["spans"] for c in s["chars"])]
        row["text"] = " ".join(thai.normalize("".join(c for *_, c in chars)).split())
        row["size"] = row["spans"][0]["size"]
        light = (0.299 * (color >> 16 & 255) + 0.587 * (color >> 8 & 255) + 0.114 * (color & 255)) / 255
        row["pale"] = 0 < alpha <= 170 or alpha > 170 and 0.5 < light < 0.99
        row["box"] = _boxes(row)[0]
        for s in row["spans"]:
            s["origin"] = s["chars"][0]["origin"]
        out.append(row)
    return out


def _look_at_shapes(page, pno, sheet, boxes, loose):
    """Letters drawn as shapes, which is how some programs write a watermark."""
    groups = {}
    for d in page.get_drawings():
        fill, clear = d.get("fill"), d.get("fill_opacity")
        if not fill or d["type"] != "f" or len(d["items"]) < 3:
            continue
        clear = 1.0 if clear is None else clear
        light = 0.299 * fill[0] + 0.587 * fill[1] + 0.114 * fill[2]
        if clear > 0.67 and not 0.5 < light < 0.99:
            continue
        if not any(i[0] in ("c", "l") for i in d["items"]):
            continue
        groups.setdefault((tuple(round(v, 2) for v in fill), round(clear, 2)), []).append(d)
    for (fill, clear), drawings in groups.items():
        box = pymupdf.Rect(drawings[0]["rect"])
        for d in drawings:
            box |= d["rect"]
        letters = sum(len(d["items"]) for d in drawings)
        if letters < 12 or abs(box) < 0.05 * abs(sheet) or not _central(box, sheet):
            continue
        key = SHAPE, fill, clear, *(round(v / 4) for v in box)
        pieces = [r for d in drawings for r in _pieces(d["items"])]
        traits = {"over": _over(box, boxes), "slanted": _on_a_slant(pieces)}
        _collect(loose, key, "ตัวอักษรหรือลวดลายสีจาง", pno, pieces, traits)


def _on_a_slant(pieces) -> bool:
    """Whether the outlines follow each other along a slanted line, as the letters of a watermark do."""
    if len(pieces) < 4:
        return False
    xs, ys = [(r.x0 + r.x1) / 2 for r in pieces], [(r.y0 + r.y1) / 2 for r in pieces]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    xx, yy = sum((x - mx) ** 2 for x in xs), sum((y - my) ** 2 for y in ys)
    xy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
    angle = 0.5 * math.atan2(2 * xy, xx - yy)
    spread = math.hypot(xx - yy, 2 * xy)
    along, across = (xx + yy + spread) / 2, (xx + yy - spread) / 2
    return min(abs(math.sin(angle)), abs(math.cos(angle))) > 0.15 and across < 0.1 * along


def _pieces(items):
    """The box of each separate outline in a drawing; MuPDF tests them one by one."""
    out, end = [], None
    for item in items:
        points = [p for p in item[1:] if isinstance(p, pymupdf.Point)]
        if not points:
            shape = pymupdf.Rect(item[1]) if item[0] == "re" else item[1].rect
            out.append([shape.tl, shape.br])
            end = None
            continue
        if end is None or abs(points[0] - end) > 0.01:
            out.append([])
        out[-1] += points
        end = points[-1]
    return [pymupdf.Rect(min(p.x for p in ps), min(p.y for p in ps), max(p.x for p in ps), max(p.y for p in ps)) for ps in out]


def _central(box, sheet):
    middle = pymupdf.Rect(sheet.x0 + 0.3 * sheet.width, sheet.y0 + 0.3 * sheet.height,
                          sheet.x1 - 0.3 * sheet.width, sheet.y1 - 0.3 * sheet.height)
    return box.intersects(middle)


def _over(box, boxes):
    """Whether box crosses any of boxes by more than the loose space around letters."""
    return any(min(box.x1, b.x1) - max(box.x0, b.x0) > 0.3 * min(b.width, b.height)
               and min(box.y1, b.y1) - max(box.y0, b.y0) > 0.3 * min(b.width, b.height) for b in boxes)


def is_scan(document, pno) -> bool:
    """Whether the page is one large picture, in which a watermark cannot be told apart."""
    page = document.doc[pno]
    sheet = page.rect
    return any(abs(pymupdf.Rect(i["bbox"]) * page.rotation_matrix & sheet) > 0.7 * abs(sheet) for i in page.get_image_info())


# -- removing -------------------------------------------------------------------


class _ShapeFilter(pymupdf.mupdf.PdfSanitizeFilterOptions2):
    """Leaves out pictures and shapes that lie exactly on given places."""

    def __init__(self, pictures, shapes):
        super().__init__()
        self.use_virtual_culler()
        self.wanted = {pymupdf.mupdf.FZ_CULL_IMAGE: pictures, pymupdf.mupdf.FZ_CULL_PATH_FILL: shapes}

    def culler(self, _ctx, bbox, kind, *_):
        return int(any(abs(bbox.x0 - r.x0) < 1 and abs(bbox.y0 - r.y0) < 1 and abs(bbox.x1 - r.x1) < 1
                       and abs(bbox.y1 - r.y1) < 1 for r in self.wanted.get(kind, ())))


def remove_from_page(doc, page, marks, pno):
    """Take the given watermarks off one page, whose rotation is switched off."""
    here = [(m.kind, m.places[pno]) for m in marks if pno in m.places]
    kinds = {k for k, _ in here}
    if NOTE in kinds:
        for note in [a for a in page.annots(types=[pymupdf.PDF_ANNOT_WATERMARK])]:
            page.delete_annot(note)
    if NAMED in kinds:
        _cut_sections(doc, page)
    strips = [s for k, what in here if k == TEXT for s in what]
    if strips:
        _drop_glyphs(doc, page, strips)
    to_pdf = ~page.transformation_matrix
    pictures, shapes = ([pymupdf.Rect(r) * to_pdf for k, what in here if k == kind for r in what] for kind in (PICTURE, SHAPE))
    if pictures or shapes:
        options = pymupdf._make_PdfFilterOptions(recurse=1, instance_forms=1, sanitize=1,
                                                 sopts=_ShapeFilter(pictures, shapes))
        pymupdf.mupdf.pdf_filter_page_contents(pymupdf._as_pdf_document(doc), pymupdf._as_pdf_page(page), options)
