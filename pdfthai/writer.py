"""Write shaped text into PDF pages.

MuPDF's own text insertion either skips Thai shaping or loses the characters when
the text is copied out again, so glyphs are shaped here with HarfBuzz and embedded
with a ToUnicode table that keeps the text searchable and editable.
"""
import io
import re
from dataclasses import dataclass, replace
from typing import NamedTuple

import pymupdf
import uharfbuzz as hb
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables._g_l_y_f import ROUND_XY_TO_GRID, Glyph as GlyfGlyph, GlyphComponent

from . import fonts, thai, underlines
from .mending import OWN_TAG


@dataclass(frozen=True)
class Run:
    text: str
    family: str = fonts.DEFAULT_FAMILY
    size: float = 16.0
    color: tuple = (0.0, 0.0, 0.0)
    bold: bool = False
    italic: bool = False
    underline: bool = False


class Place(NamedTuple):
    """How a glyph differs from the one in the font file, in font units."""
    x: int = 0              # how far the font moves it from the pen
    y: int = 0
    circle: tuple = ()      # for SARA AM made here: the glyph of its circle, and where that stands


@dataclass
class Glyph:
    gid: int
    x: float       # position relative to the line start, in points
    y: float       # upwards
    text: str      # characters this glyph stands for
    advance: float
    place: Place = Place()  # the move is part of x and y

    @property
    def key(self):
        return self.gid, self.text, self.place


@dataclass
class Shaped:
    face: fonts.Face
    size: float
    color: tuple
    glyphs: list
    fake_bold: bool
    fake_italic: bool
    underline: bool = False

    @property
    def end(self) -> float:
        """Where the last letter ends, from the start of the line."""
        return max((glyph.x + glyph.advance for glyph in self.glyphs), default=0.0)


_THAI_LETTER = re.compile("[\u0e01-\u0e5b]")
_TALL = "\u0e1b\u0e1d\u0e1f\u0e2c"


def _itemize(cat: fonts.Catalogue, run: Run):
    """Split a run where the chosen font has no glyph and a fallback is needed."""
    main = cat.face(run.family, run.bold, run.italic)
    back = cat.face(fonts.DEFAULT_FAMILY, run.bold, run.italic)
    out = []
    for ch in run.text:
        combining = 0x0E30 < ord(ch) < 0x0E3B or 0x0E46 < ord(ch) < 0x0E4F
        if out and (combining or ch == " "):
            out[-1][1] += ch
            continue
        face = next((f for f in (main, back) if f.has(ch)), None) or cat.face_with(ch, run.bold, run.italic) or main
        if out and out[-1][0] == face:
            out[-1][1] += ch
        else:
            out.append([face, ch])
    return out


def shape(cat: fonts.Catalogue, runs: list[Run]) -> tuple[list[Shaped], float]:
    pen, result = 0.0, []
    for run in runs:
        for face, text in _itemize(cat, run):
            font, upem = fonts.hb_font(face.path, face.index)
            cmap = fonts.coverage(face.path, face.index)
            buf = hb.Buffer()
            buf.add_str(text)
            buf.guess_segment_properties()
            if _THAI_LETTER.search(text):   # else a line that starts with an English letter gets no Thai rules
                buf.script = "Thai"
            hb.shape(font, buf)
            k = run.size / upem
            glyphs, x = [], pen
            for info, pos in zip(buf.glyph_infos, buf.glyph_positions):
                glyphs.append([info.codepoint, x + pos.x_offset * k, pos.y_offset * k,
                               info.cluster, pos.x_advance * k, Place(pos.x_offset, pos.y_offset)])
                x += pos.x_advance * k
            result.append(Shaped(face, run.size, run.color,
                                 _attach_text(text, glyphs, font, cmap, k),
                                 run.bold and not face.bold, run.italic and not face.italic, run.underline))
            pen = x
    return result, pen


def _attach_text(text, glyphs, font, cmap, k) -> list[Glyph]:
    """Give each glyph its characters, in reading order."""
    out = []
    starts = sorted({g[3] for g in glyphs}) + [len(text)]
    for a, b in zip(starts, starts[1:]):
        group = [g for g in glyphs if g[3] == a]
        chars = list(text[a:b])
        if len(group) == len(chars) + 1 and "\u0e33" in chars:
            # HarfBuzz splits SARA AM into NIKHAHIT + SARA AA. Draw one glyph instead, so that
            # the text still reads as one character: the font's own SARA AM where its circle
            # stands right, or else a copy of SARA AA that has the circle with it.
            nik = font.get_nominal_glyph(0x0E4D)
            i = next((i for i, g in enumerate(group) if g[0] == nik), None)
            if i is None and len(group) > 2:
                i = 1  # a form of the circle for tall letters, which stands next to the letter
            am = font.get_nominal_glyph(0x0E33)
            if i is not None and am and chars[0] not in _TALL and _reaches_back(font, am, group[i], group[-1], k):
                aa = group[-1]
                aa[0] = am
                group.pop(i)
            elif i is not None and "glyf" in font.face.table_tags:
                circle, aa = group.pop(i), group[-1]
                pen_x, pen_y = aa[1] - aa[5].x * k, aa[2] - aa[5].y * k
                aa[5] = aa[5]._replace(circle=(circle[0], round((circle[1] - pen_x) / k), round((circle[2] - pen_y) / k)))
            else:
                at = chars.index("\u0e33")
                chars[at:at + 1] = ["\u0e4d", "\u0e32"]
                # glyph order is base, NIKHAHIT, tone, AA
                if at > 1:
                    chars[1:at + 1] = ["\u0e4d"] + chars[1:at]
        if len(group) == len(chars):
            texts = _pair(group, chars, font)
            if "\u0e4d" not in chars:  # some fonts put the tone before a vowel that is below
                group, texts = zip(*_in_reading_order(group, texts, chars))
        else:  # ligature: the first glyph carries all the characters
            texts = ["".join(chars)] + [""] * (len(group) - 1)
        out += [Glyph(g[0], g[1], g[2], t, g[4], g[5]) for g, t in zip(group, texts)]
    return out


def _reaches_back(font, am, circle, aa, k) -> bool:
    """Whether the circle of the font's own SARA AM stands where the separate circle would."""
    whole, single = font.get_glyph_extents(am), font.get_glyph_extents(circle[0])
    if not whole or not single:
        return False
    return abs(aa[1] + whole.x_bearing * k - (circle[1] + single.x_bearing * k)) < 0.02 * font.scale[0] * k


def _in_reading_order(group, texts, chars):
    """The glyphs in the order of the characters. Each has its own place, so the drawing stays the same."""
    places = {char: i for i, char in reversed(list(enumerate(chars)))}
    return sorted(zip(group, texts), key=lambda pair: places[pair[1]])


def _pair(group, chars, font):
    """Match glyphs to characters; exact cmap hits win over position."""
    left, texts = list(chars), [None] * len(group)
    for i, g in enumerate(group):
        for ch in left:
            if font.get_nominal_glyph(ord(ch)) == g[0]:
                texts[i] = ch
                left.remove(ch)
                break
    return [t if t is not None else left.pop(0) for t in texts]


def measure(cat, runs) -> float:
    return shape(cat, runs)[1]


def ink(cat, runs) -> tuple[float, float]:
    """How far the drawn letters of a line reach above and below its baseline, in points."""
    above = below = 0.0
    for part in shape(cat, runs)[0]:
        font, upem = fonts.hb_font(part.face.path, part.face.index)
        k = part.size / upem
        for glyph in part.glyphs:
            box = font.get_glyph_extents(glyph.gid)
            if box and box.height:
                above = max(above, glyph.y + box.y_bearing * k)
                below = max(below, -glyph.y - (box.y_bearing + box.height) * k)
    return above, below


def wrap(cat, runs: list[Run], width: float, indent: float = 0.0) -> list[list[Run]]:
    """Break one paragraph into lines no wider than width, at Thai word boundaries.

    The first line is indent narrower.
    """
    text = "".join(r.text for r in runs)
    owner = [r for r in runs for _ in r.text]

    def cut(a, b):
        out = []
        for i in range(a, b):
            if out and out[-1][0] is owner[i]:
                out[-1][1] += text[i]
            else:
                out.append([owner[i], text[i]])
        return [replace(r, text=t) for r, t in out]

    lines, start, pos = [], 0, 0

    def room():
        return width if lines else width - indent

    for seg in thai.segments(text):
        end = pos + len(seg)
        if pos > start and not seg.isspace() and measure(cat, cut(start, end)) > room():
            lines.append((start, pos))
            start = pos
        while end - start > 1 and pos == start and measure(cat, cut(start, end)) > room():
            n = next((m for m in range(end - 1, start + 1, -1)
                      if measure(cat, cut(start, m)) <= room() and not _joins(text[m])), None)
            if n is None:
                break
            lines.append((start, n))
            start = pos = n
        pos = end
    lines.append((start, len(text)))
    out = []
    for a, b in lines:
        while b > a and text[b - 1] == " " and b < len(text):
            b -= 1
        out.append(cut(a, b))
    return out


def _joins(ch):
    return ch in "\u0e30\u0e45" or 0x0E30 < ord(ch) < 0x0E3B or 0x0E46 < ord(ch) < 0x0E4F


def _assign_codes(face: fonts.Face, pairs: list[tuple[int, str, Place]]) -> dict:
    """Choose a character code for each (glyph, text, place) triple.

    One glyph can stand for different characters (the tail of SARA AM looks exactly
    like SARA AA). TrueType fonts get a second code for it; CFF fonts cannot, so the
    caller marks those glyphs with ActualText.

    A shifted mark also gets a code of its own, for a copy of the glyph that is already
    in place. A line can then be written in one go, which other programs need in order
    to copy the letters out in the right order.
    """
    font = TTFont(face.path, fontNumber=face.index, lazy=True)
    cff, spare = "glyf" not in font, font["maxp"].numGlyphs
    codes, taken = {}, set()
    for key in pairs:
        gid, _, place = key
        if key in codes:
            continue
        if place == Place() and gid not in taken:
            codes[key] = gid
            taken.add(gid)
        elif cff:
            codes[key] = None
        elif spare < 0xFFFF:
            codes[key] = spare
            spare += 1
        else:
            codes[key] = gid
    return codes


def _component(name, x, y) -> GlyphComponent:
    part = GlyphComponent()
    part.glyphName, part.flags, part.x, part.y = name, ROUND_XY_TO_GRID, x, y
    return part


def _add_shifted(font, codes) -> dict:
    """Add the shifted copies of glyphs to a font; returns {code: glyph number}."""
    order, places, made = list(font.getGlyphOrder()), {}, {}
    glyf, metrics = font["glyf"], font["hmtx"].metrics
    for (gid, _, place), code in codes.items():
        if place == Place():
            places[code] = gid
            continue
        if (gid, place) not in made:
            parts = [(gid, place.x, place.y)] + ([place.circle] if place.circle else [])
            copy = GlyfGlyph()
            copy.numberOfContours, copy.components = -1, [_component(order[part], x, y) for part, x, y in parts]
            name = f"shifted{len(order)}"
            made[gid, place] = len(order)
            start = min(getattr(glyf[order[part]], "xMin", 0) + x for part, x, _ in parts)
            width, left = metrics[order[gid]]
            left += start - getattr(glyf[order[gid]], "xMin", 0)  # some readers place the outline by its left edge
            order.append(name)
            font.setGlyphOrder(order)
            glyf.glyphOrder = order
            glyf.glyphs[name] = copy
            metrics[name] = width, left
        places[code] = made[gid, place]
    return places


def _style_name(ps, bold, italic):
    """Name a font that is thickened or slanted here, so that the style is known on reading it again."""
    if not (bold or italic):
        return ps
    stem = re.sub(r"-?(Regular|Bold)?(Italic)?$", "", ps)
    bold, italic = bold or "Bold" in ps[len(stem):], italic or "Italic" in ps[len(stem):]
    return f"{stem}-{'Bold' * bold}{'Italic' * italic}"


def _embed(doc, face: fonts.Face, codes: dict, fake_bold=False, fake_italic=False) -> int:
    """Embed the glyphs in use and return the xref of a Type0 font."""
    used = {gid for gid, _, _ in codes} | {place.circle[0] for _, _, place in codes if place.circle}
    options = subset.Options(retain_gids=True, notdef_outline=True, layout_features=[], hinting=False,
                             name_IDs=[1, 2, 3, 4, 5, 6], drop_tables=["GSUB", "GPOS", "GDEF", "DSIG", "kern", "BASE", "JSTF", "MATH",
                                                                      "hdmx", "VDMX", "LTSH", "vmtx", "vhea", "fvar", "gvar",
                                                                      "avar", "cvar", "HVAR", "MVAR", "STAT"])
    font = TTFont(face.path, fontNumber=face.index)
    tool = subset.Subsetter(options)
    tool.populate(gids=sorted(used), unicodes=[])
    metrics = font["hmtx"].metrics
    order = font.getGlyphOrder()
    upem = font["head"].unitsPerEm
    widths = {c: metrics[order[g]][0] * 1000 / upem for (g, _, _), c in codes.items() if c is not None}
    head, hhea = font["head"], font["hhea"]
    box = [round(v * 1000 / upem) for v in (head.xMin, head.yMin, head.xMax, head.yMax)]
    ascent, descent = (round(v * 1000 / upem) for v in (hhea.ascent, hhea.descent))
    ps = font["name"].getDebugName(6) or face.family.replace(" ", "")
    ps = "".join(c for c in ps if c.isascii() and (c.isalnum() or c in "-_")) or "Font"
    ps = _style_name(ps, fake_bold, fake_italic)
    cff = "glyf" not in font
    tool.subset(font)
    places = {} if cff else _add_shifted(font, codes)
    data = io.BytesIO()
    font.save(data)

    tag = OWN_TAG + "".join(chr(65 + (sum(used) // 26 ** i + len(used)) % 26) for i in range(3))
    name = f"{tag}+{ps}"
    file_x = doc.get_new_xref()
    doc.update_object(file_x, "<</Subtype/OpenType>>" if cff else f"<</Length1 {data.tell()}>>")
    doc.update_stream(file_x, data.getvalue(), new=True)

    desc = doc.get_new_xref()
    flags = 4 | (64 if face.italic else 0) | (1 << 18 if face.bold else 0)
    doc.update_object(desc, f"<</Type/FontDescriptor/FontName/{name}/Flags {flags}/FontBBox[{' '.join(map(str, box))}]"
                      f"/ItalicAngle {-12 if face.italic else 0}/Ascent {ascent}/Descent {descent}/CapHeight {ascent}"
                      f"/StemV {140 if face.bold else 80}/{'FontFile3' if cff else 'FontFile2'} {file_x} 0 R>>")

    rows = [f"<{c:04X}> <{t.encode('utf-16-be').hex().upper()}>" for (_, t, _), c in codes.items() if t and c is not None]
    parts = [f"{len(rows[i:i + 100])} beginbfchar\n" + "\n".join(rows[i:i + 100]) + "\nendbfchar"
             for i in range(0, len(rows), 100)]
    cmap = ("/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n"
            "/CIDSystemInfo <</Registry (Adobe) /Ordering (UCS) /Supplement 0>> def\n"
            "/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n"
            "1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n" + "\n".join(parts) +
            "\nendcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n")
    uni = doc.get_new_xref()
    doc.update_object(uni, "<<>>")
    doc.update_stream(uni, cmap.encode("ascii"), new=True)

    w = "".join(f"{g}[{v:.2f}]" for g, v in sorted(widths.items()))
    gid_map = "/Identity"
    extra = {c: g for c, g in places.items() if c != g}
    if extra:
        table = bytearray()
        for c in range(max(extra) + 1):
            table += extra.get(c, c).to_bytes(2, "big")
        map_x = doc.get_new_xref()
        doc.update_object(map_x, "<<>>")
        doc.update_stream(map_x, bytes(table), new=True)
        gid_map = f" {map_x} 0 R"
    cid = doc.get_new_xref()
    doc.update_object(cid, f"<</Type/Font/Subtype/{'CIDFontType0' if cff else 'CIDFontType2'}/BaseFont/{name}"
                      "/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
                      f"/FontDescriptor {desc} 0 R/DW 0/W[{w}]{'' if cff else '/CIDToGIDMap' + gid_map}>>")
    top = doc.get_new_xref()
    doc.update_object(top, f"<</Type/Font/Subtype/Type0/BaseFont/{name}/Encoding/Identity-H"
                      f"/DescendantFonts[{cid} 0 R]/ToUnicode {uni} 0 R>>")
    return top


def _add_font_resource(page, xref: int) -> str:
    """Register a font on the page under a free name, leaving shared resources intact."""
    doc = page.parent
    name = f"PT{xref}"
    kind, value = doc.xref_get_key(page.xref, "Resources")
    if kind == "null":  # inherited from a parent node: copy it down to this page
        node, value = page.xref, "<<>>"
        while True:
            t, parent = doc.xref_get_key(node, "Parent")
            if t != "xref":
                break
            node = int(parent.split()[0])
            t, v = doc.xref_get_key(node, "Resources")
            if t != "null":
                value = v if t == "dict" else doc.xref_object(int(v.split()[0]), compressed=True)
                break
        doc.xref_set_key(page.xref, "Resources", value)
        kind, value = doc.xref_get_key(page.xref, "Resources")
    owner, prefix = (int(value.split()[0]), "") if kind == "xref" else (page.xref, "Resources/")
    kind, value = doc.xref_get_key(owner, prefix + "Font")
    if kind == "xref":
        owner, prefix = int(value.split()[0]), ""
    else:
        if kind == "null":
            doc.xref_set_key(owner, prefix + "Font", "<<>>")
        prefix += "Font/"
    doc.xref_set_key(owner, prefix + name, f"{xref} 0 R")
    return name


def _justify(parts, missing):
    glyphs = [(part, g) for part in parts for g in part.glyphs]
    spaces = [i for i, (_, g) in enumerate(glyphs) if g.text == " "]
    # Far from full is a line that was cut short, not one to pull apart.
    if not spaces or not 0 < missing / len(spaces) <= 0.7 * parts[0].size:
        return
    shift = 0.0
    for part, g in glyphs:
        g.x += shift
        if g.text == " ":
            shift += missing / len(spaces)


def _font_key(part):
    return part.face, part.fake_bold, part.fake_italic


def _show(part, codes, p, dx, dy, slant):
    """Operators that draw the glyphs of one part, whose line starts at p, as a single string."""
    font, upem = fonts.hb_font(part.face.path, part.face.index)
    k = part.size / upem
    out, row, pen = [], [], None
    for gl in part.glyphs:
        code = codes[gl.key]
        x = gl.x if code is None else gl.x - gl.place.x * k
        if pen is None or code is None:
            if row:
                out.append(f"[{''.join(row)}] TJ")
                row = []
            rise = gl.y if code is None else 0.0
            place = f"{p.x + x * dx - rise * dy:.4f} {p.y + x * dy + rise * dx:.4f}"
            out.append(f"{dx:.5f} {dy:.5f} {slant * dx - dy:.5f} {slant * dy + dx:.5f} {place} Tm")
        elif abs(x - pen) > 1e-4 * part.size:
            row.append(f"{(pen - x) * 1000 / part.size:.2f}")
        if code is None:
            text = gl.text.encode("utf-16-be").hex()
            out.append(f"/Span<</ActualText<FEFF{text}>>>BDC <{gl.gid:04X}> Tj EMC")
            pen = None
        else:
            row.append(f"<{code:04X}>")
            pen = x + font.get_glyph_h_advance(gl.gid) * k
    if row:
        out.append(f"[{''.join(row)}] TJ")
    return out


def _bars(shaped, direction) -> list:
    """The lines below the underlined parts of [(origin, parts), ...]."""
    return [underlines.below(origin, direction, part.glyphs[0].x, part.end, part.size, part.color)
            for origin, parts in shaped for part in parts if part.underline and part.glyphs]


def missing_glyphs(cat, runs) -> str:
    """The characters that no font on this computer can draw."""
    parts = shape(cat, runs)[0]
    return "".join(dict.fromkeys(c for part in parts for g in part.glyphs if g.gid == 0 for c in g.text if c.isprintable()))


def write_lines(cat, page, lines, direction=(1.0, 0.0)):
    """Draw [(origin, runs, width), ...] on the page.

    A line with a width is justified: its spaces are widened to fill that width.

    Origins are baseline starts in PyMuPDF's unrotated page coordinates.
    """
    doc = page.parent
    shaped = []
    for origin, runs, width in lines:
        parts, natural = shape(cat, runs)
        if width:
            _justify(parts, width - natural)
        shaped.append((pymupdf.Point(origin), parts))
    used: dict[tuple, list] = {}
    for _, parts in shaped:
        for part in parts:
            used.setdefault(_font_key(part), []).extend(g.key for g in part.glyphs)
    if not used:
        return
    codes = {key: _assign_codes(key[0], pairs) for key, pairs in used.items()}
    names = {key: _add_font_resource(page, _embed(doc, key[0], table, *key[1:])) for key, table in codes.items()}

    to_pdf = ~page.transformation_matrix
    dx, dy = direction[0], -direction[1]  # PDF's y axis points up
    out = ["q"]
    for origin, parts in shaped:
        p = origin * to_pdf
        for part in parts:
            r, g, b = part.color
            slant = 0.21 if part.fake_italic else 0
            out.append(f"BT {r:.4f} {g:.4f} {b:.4f} rg /{names[_font_key(part)]} {part.size:.4f} Tf")
            if part.fake_bold:
                out.append(f"2 Tr {part.size * 0.03:.4f} w {r:.4f} {g:.4f} {b:.4f} RG")
            out += _show(part, codes[_font_key(part)], p, dx, dy, slant)
            out.append("ET")
    out.append("Q\n")
    out.append(underlines.drawing(page, _bars(shaped, direction)).decode("ascii"))
    page.wrap_contents()
    xref = doc.get_new_xref()
    doc.update_object(xref, "<<>>")
    doc.update_stream(xref, "\n".join(out).encode("ascii"), new=True)
    kids = [*page.get_contents(), xref]
    doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{k} 0 R" for k in kids) + "]")
