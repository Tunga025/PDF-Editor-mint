"""Puts right the letters that a file names wrongly or not at all.

Programs that shape Thai put marks into a file as glyphs of their own, moved aside for a tall letter. The table that
tells which letter a glyph is often leaves these out, or calls the circle of SARA AM a space.
"""
import io
import re
from functools import lru_cache

from fontTools import agl
from fontTools.pens.recordingPen import DecomposingRecordingPen
from fontTools.ttLib import TTFont

from . import fonts, thai
from .textitem import UNREADABLE

NO_WIDTH = 0.05     # ems; a real space is wider
MOST_GLYPHS = 3000  # a font with more is not searched for an outline, as that would take long
RESIZED = 0.12      # how far a point may be from its place in an outline of another size, as a part of that
_MARK = re.compile("[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]")
_TONES = "\u0e48\u0e49\u0e4a\u0e4b"
_SARA_AA, _CIRCLE = "\u0e32", "\u0e4d"


def with_circles(data):
    """Turn a space without width before SARA AA into the circle of SARA AM. data is a "rawdict" of PyMuPDF."""
    for line in _lines(data):
        letters = [(span, char) for span in line["spans"] for char in span["chars"]]
        for n, (span, char) in enumerate(letters):
            if char["c"] == " " and _width(char) < NO_WIDTH * span["size"] and _is_in_sara_am(letters, n):
                char["c"] = _CIRCLE


def _lines(data):
    return (line for block in data["blocks"] for line in block.get("lines", ()))


def _width(char) -> float:
    x0, y0, x1, y1 = char["bbox"]
    return min(x1 - x0, y1 - y0)


def _is_in_sara_am(letters, at) -> bool:
    before = letters[at - 1][1]["c"].translate(thai.STANDARD) if at else ""
    after = (char["c"].translate(thai.STANDARD) for _, char in letters[at + 1:at + 3])
    following = next((letter for letter in after if letter not in _TONES), "")
    return following == _SARA_AA and ("\u0e01" <= before <= "\u0e2e" or before in tuple(_TONES))


def has_unnamed(data) -> bool:
    return any(char["c"] == UNREADABLE for line in _lines(data) for span in line["spans"] for char in span["chars"])


def name_letters(data, numbers, doc, page, catalogue):
    """Find out which letters the unnamed ones are. numbers is the same text with glyph numbers in place of them."""
    glyphs = _glyphs_of_unnamed(data, numbers)
    known = {}
    for line in _lines(data):
        for span in line["spans"]:
            if not any(char["c"] == UNREADABLE for char in span["chars"]):
                continue
            name = span["font"]
            if name not in known:
                known[name] = _font_in_file(doc, page, name, catalogue)
            span["chars"] = [named for char in span["chars"]
                             for named in _named(char, known[name], glyphs.get(id(char)))]


def _glyphs_of_unnamed(data, numbers) -> dict[int, list[int]]:
    """{id of an unnamed character: its glyph numbers}. MuPDF makes one of several that start at the same place."""
    there, here = _by_place(numbers), _by_place(data)
    out = {}
    for place, chars in here.items():
        waiting = [char["c"] for char in there.get(place, ())]
        for char, following in zip(chars, [*chars[1:], None]):
            if char["c"] != UNREADABLE:
                del waiting[:1]
                continue
            end = waiting.index(following["c"]) if following and following["c"] in waiting else len(waiting)
            out[id(char)] = [ord(number) for number in waiting[:end]]
            del waiting[:end]
    return out


def _by_place(data) -> dict[tuple, list]:
    out = {}
    for line in _lines(data):
        for span in line["spans"]:
            for char in span["chars"]:
                if not char.get("synthetic"):   # a space that MuPDF puts in
                    out.setdefault(_place(span, char), []).append(char)
    return out


def _place(span, char) -> tuple:
    return span["font"], *(round(v, 1) for v in char["origin"])


def _named(char, font, numbers) -> list:
    """The character, or several when more than one letter stands here. It stays unnamed unless all of them are known."""
    texts = [font.letters(number) for number in numbers] if char["c"] == UNREADABLE and font and numbers else [""]
    if not all(texts):
        return [char]
    text = "".join(texts)
    end = (char["bbox"][2], char["bbox"][1], char["bbox"][2], char["bbox"][3])
    return [{**char, "c": text[0]}] + [{**char, "c": letter, "bbox": end} for letter in text[1:]]


def _font_in_file(doc, page, name, catalogue):
    """The font that the file holds under this name, or None when it cannot be read or several have the name."""
    found = {font[0] for font in page.get_fonts(full=True) if font[3] == name and font[2] == "Type0"}
    if len(found) != 1:
        return None
    try:
        return _EmbeddedFont(doc, found.pop(), catalogue.face(catalogue.match(name)[0], "bold" in name.lower(), "italic" in name.lower()))
    except Exception:  # a damaged font only leaves its letters unnamed
        return None


class _EmbeddedFont:
    """Tells the letters of a font's glyphs by their names and by what they look like."""

    def __init__(self, doc, xref, similar: fonts.Face):
        self._font = TTFont(io.BytesIO(doc.extract_font(xref)[3]), lazy=True)
        self._order = self._font.getGlyphOrder()
        self._glyphs = self._font.getGlyphSet()
        self._similar = similar
        self._child = int(doc.xref_get_key(xref, "DescendantFonts")[1].strip("[] ").split()[0])
        self._places = self._glyph_places(doc)
        self._told = _letters_told(doc, xref)
        self._codes = {name: chr(code) for code, name in _codes_of(self._font).items()}
        self._looks = None

    def _glyph_places(self, doc) -> bytes:
        """Two bytes for each number in the text, when these are not the places of the glyphs in the font."""
        kind, value = doc.xref_get_key(self._child, "CIDToGIDMap")
        return doc.xref_stream(int(value.split()[0])) if kind == "xref" else b""

    def _glyph(self, number) -> str | None:
        if "CFF " in self._font and hasattr(self._font["CFF "].cff.topDictIndex[0], "ROS"):
            name = f"cid{number:05d}"
            return name if name in self._glyphs else None
        if self._places:
            number = int.from_bytes(self._places[2 * number:2 * number + 2], "big")
        return self._order[number] if 0 < number < len(self._order) else None

    def letters(self, number) -> str:
        glyph = self._glyph(number)
        if not glyph:
            return ""
        text = (self._codes.get(glyph) or agl.toUnicode(glyph)).translate(thai.STANDARD)
        if _is_thai(text):
            return text
        look = _look(self._glyphs, glyph)
        if not look:
            return ""
        if self._looks is None:
            self._looks = {}
            for other, text in self._told.items():
                name = self._glyph(other)
                if name:
                    self._looks.setdefault(_look(self._glyphs, name), text)
        return (self._looks.get(look) or _looks_of(self._similar.path, self._similar.index).get(look)
                or _most_alike(look, self._looks))


def _codes_of(font) -> dict[int, str]:
    return ("cmap" in font and font.getBestCmap()) or {}


def _letters_told(doc, xref) -> dict[int, str]:
    """{number in the text: Thai letter}, from the table in the file."""
    kind, value = doc.xref_get_key(xref, "ToUnicode")
    if kind != "xref":
        return {}
    table = doc.xref_stream(int(value.split()[0])).decode("latin-1")
    told = {}
    for part in re.findall(r"beginbfchar(.*?)endbfchar", table, re.S):
        for number, text in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", part):
            told[int(number, 16)] = _decoded(text)
    for part in re.findall(r"beginbfrange(.*?)endbfrange", table, re.S):
        for first, last, text in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]{4})>", part):
            first, last = int(first, 16), int(last, 16)
            told.update({first + n: chr(int(text, 16) + n) for n in range(min(last - first + 1, MOST_GLYPHS))})
    told = {number: text.translate(thai.STANDARD) for number, text in told.items()}
    return {number: text for number, text in told.items() if _is_thai(text)}


def _decoded(digits) -> str:
    return bytes.fromhex(digits).decode("utf-16-be", "ignore") if len(digits) % 4 == 0 else ""


def _is_thai(text) -> bool:
    return bool(re.fullmatch("[\u0e01-\u0e5b]+", text))


def _look(glyphs, name) -> tuple | None:
    """The outline of a glyph, wherever it stands. None when nothing is drawn."""
    pen = DecomposingRecordingPen(glyphs)
    glyphs[name].draw(pen)
    points = [point for _, places in pen.value for point in places if point]
    if not points:
        return None
    left, foot = min(x for x, _ in points), min(y for _, y in points)
    return tuple((kind, tuple((round(p[0] - left), round(p[1] - foot)) if p else None for p in places)) for kind, places in pen.value)


def _most_alike(look, looks) -> str:
    """The mark that has this outline in another size, as fonts have smaller ones for narrow places."""
    found = {text for other, text in looks.items() if _MARK.fullmatch(text) and _is_resized(look, other)}
    return found.pop() if len(found) == 1 else ""


def _is_resized(look, other) -> bool:
    if [(kind, len(points)) for kind, points in look] != [(kind, len(points)) for kind, points in other]:
        return False
    return all(abs(a - b) < RESIZED for one, two in zip(_in_unit_box(look), _in_unit_box(other)) for a, b in zip(one, two))


def _in_unit_box(look) -> list[tuple]:
    points = [point for _, places in look for point in places if point]
    wide, high = (max(1, max(along)) for along in zip(*points))
    return [(x / wide, y / high) for x, y in points]


@lru_cache(maxsize=16)
def _looks_of(path, index) -> dict[tuple, str]:
    """{outline: Thai letters} of a font on this computer. A glyph without a code of its own has them in its name."""
    font = TTFont(path, fontNumber=index, lazy=True)
    order = font.getGlyphOrder()
    if len(order) > MOST_GLYPHS:
        return {}
    glyphs = font.getGlyphSet()
    texts = {name: agl.toUnicode(name) for name in order}
    texts.update({name: chr(code) for code, name in font.getBestCmap().items()})
    out = {}
    for name, text in texts.items():
        text = text.translate(thai.STANDARD)
        look = _look(glyphs, name) if _is_thai(text) else None
        if look:
            out.setdefault(look, text)
    return out
