"""Thai letters that a file names wrongly or not at all."""
import io
from dataclasses import replace

import pymupdf
import pytest
import uharfbuzz as hb
from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem

from pdfthai import misread, thai
from pdfthai.document import Document, UnknownLetters
from pdfthai.fonts import BUNDLED, Catalogue
from pdfthai.textitem import UNREADABLE, Unit
from pdfthai.writer import Run
from test_ui import qt, win  # noqa: F401  the fixtures

LINES = ["คำสั่งที่ 12 การทำงาน", "น้ำดื่มมื้อค่ำ ราคา 150", "ผู้จัดทำข้อความ", "ป้ำเป๋อ ปิ่นโต ฝั่งน้ำ"]
CIRCLE, SARA_AA = "\u0e4d", "\u0e32"


def drawn(path, text):
    """[(glyph, place, letters), …] of a line, with the circle of SARA AM as a glyph of its own."""
    font = hb.Font(hb.Face(hb.Blob.from_file_path(str(path))))
    usual = {name: chr(code).translate(thai.STANDARD) for code, name in TTFont(path).getBestCmap().items()}
    order, buffer = TTFont(path).getGlyphOrder(), hb.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    hb.shape(font, buffer)
    x, out, scale = 0, [], 20 / font.face.upem
    for glyph, place in zip(buffer.glyph_infos, buffer.glyph_positions):
        name = order[glyph.codepoint]
        out.append((glyph.codepoint, (x + place.x_offset) * scale, place.y_offset * scale, usual.get(name, "") if "." not in name else ""))
        x += place.x_advance
    return out


def make(target, path, letter_of, name="TH Sarabun New", bare=False):
    """A PDF whose table calls each glyph what letter_of(glyph, letter) says; "" leaves it out."""
    source = TTFont(path)
    if bare:
        source["post"].formatType = 3.0
        for table in {"cmap", "GSUB", "GPOS", "GDEF", "name"} & set(source.keys()):
            del source[table]
    data = io.BytesIO()
    source.save(data)
    units, widths, order = source["head"].unitsPerEm, source["hmtx"], source.getGlyphOrder()
    table, body = {}, []
    for n, text in enumerate(LINES):
        for glyph, x, y, letter in drawn(path, text):
            table.setdefault(glyph, letter_of(letter))
            body.append(f"1 0 0 1 {72 + x:.3f} {742 - 30 * n + y:.3f} Tm <{glyph:04x}> Tj")
    doc = pymupdf.open()
    page = doc.new_page()

    def add(text, stream=None):
        xref = doc.get_new_xref()
        doc.update_object(xref, text)
        if stream is not None:
            doc.update_stream(xref, stream)
        return xref
    name = "ABCDEF+" + name.replace(" ", "")
    file = add("<<>>", data.getvalue())
    about = add(f"<</Type/FontDescriptor/FontName/{name}/Flags 4/FontBBox[-500 -500 1500 1500]/ItalicAngle 0/Ascent 1000"
                f"/Descent -400/CapHeight 700/StemV 80/FontFile2 {file} 0 R>>")
    wide = " ".join(f"{glyph}[{widths[order[glyph]][0] * 1000 / units:.1f}]" for glyph in table)
    child = add(f"<</Type/Font/Subtype/CIDFontType2/BaseFont/{name}/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
                f"/FontDescriptor {about} 0 R/DW 0/W[{wide}]/CIDToGIDMap/Identity>>")
    told = [f"<{glyph:04x}> <{text.encode('utf-16-be').hex()}>" for glyph, text in table.items() if text]
    letters = add("<<>>", ("begincmap 1 begincodespacerange <0000><ffff> endcodespacerange\n" + f"{len(told)} beginbfchar\n"
                           + "\n".join(told) + "\nendbfchar endcmap").encode())
    font = add(f"<</Type/Font/Subtype/Type0/BaseFont/{name}/Encoding/Identity-H/DescendantFonts[{child} 0 R]/ToUnicode {letters} 0 R>>")
    doc.xref_set_key(page.xref, "Resources", f"<</Font<</F1 {font} 0 R>>>>")
    doc.xref_set_key(page.xref, "Contents", f"{add('<<>>', ('BT /F1 20 Tf ' + ' '.join(body) + ' ET').encode())} 0 R")
    doc.save(target)
    return target


SARABUN_NEW = BUNDLED / "THSarabunNew-Regular.ttf"


def as_a_space(letter):
    return " " if letter == CIRCLE else letter


def reads_right(document):
    assert [item.text for item in document.text_items(0)] == LINES
    assert all(document.find(0, word) for word in ("ทำ", "น้ำดื่ม", "ผู้จัดทำ", "ปิ่นโต", "ฝั่งน้ำ"))


def test_a_circle_that_the_file_calls_a_space_belongs_to_sara_am(tmp_path):
    def space_too(letter):
        return as_a_space(letter) or "\u0e48"   # only the circle is of interest here
    document = Document(Catalogue(), make(tmp_path / "a.pdf", SARABUN_NEW, space_too))
    assert [item.text for item in document.text_items(0)][0] == LINES[0]
    assert document.find(0, "ทำงาน") and "ทำงาน" in document.page_text(0).text(0, 10 ** 6)


def test_a_real_space_before_sara_aa_stays(tmp_path):
    document = Document(Catalogue())
    document.set_text(0, None, [[Run("ก", "Sarabun", 20), Run(" ", "Sarabun", 20), Run("\u0e32", "Sarabun", 20)]], (50, 100))
    document.save(tmp_path / "s.pdf")
    assert CIRCLE not in Document(Catalogue(), tmp_path / "s.pdf").text_items(0)[0].text
    assert "\u0e33" not in Document(Catalogue(), tmp_path / "s.pdf").text_items(0)[0].text


@pytest.mark.parametrize("bare", [False, True])
def test_marks_that_the_file_does_not_name_are_known_by_name_or_look(tmp_path, bare):
    reads_right(Document(Catalogue(), make(tmp_path / "a.pdf", SARABUN_NEW, str, bare=bare)))


def test_an_edit_keeps_the_marks_of_the_line(tmp_path, win):  # noqa: F811
    for n, letter_of in enumerate((as_a_space, str)):
        win.load(make(tmp_path / f"{n}.pdf", SARABUN_NEW, letter_of))
        document = win.document
        item = document.text_items(0)[3]
        document.set_text(0, item, [[Run(item.text + " X", "TH Sarabun New", 20)]], item.origin)
        document.save(tmp_path / f"{n}-after.pdf")
        assert Document(Catalogue(), tmp_path / f"{n}-after.pdf").text_items(0)[3].text == LINES[3] + " X"


@pytest.mark.parametrize("larger", [1, 1.5])
def test_text_from_a_larger_edition_of_a_font_keeps_its_size(tmp_path, larger):
    """The web edition of TH Sarabun New has letters half as large again as the usual one."""
    font = TTFont(SARABUN_NEW)
    scale_upem(font, round(font["head"].unitsPerEm * larger))
    font["head"].unitsPerEm = 1000
    font.save(tmp_path / "edition.ttf")
    document = Document(Catalogue(), make(tmp_path / "a.pdf", tmp_path / "edition.ttf", str))
    assert document.text_items(0)[0].lines[0][0].size == pytest.approx(20 * larger, rel=0.03)


def larger_edition(tmp_path):
    font = TTFont(SARABUN_NEW)
    scale_upem(font, 1500)
    font["head"].unitsPerEm = 1000
    font.save(tmp_path / "edition.ttf")
    return make(tmp_path / "a.pdf", tmp_path / "edition.ttf", str)


def lines_from_the_top(document):
    return sorted(document.text_items(0), key=lambda item: item.origin[1])


def with_a_letter_more(document, n, tmp_path):
    """The document after an edit of line n, saved and opened again. Also the size that the line had."""
    item = lines_from_the_top(document)[n]
    *runs, last = item.lines[0]
    document.set_text(0, item, [[*runs, replace(last, text=last.text + "ก")]], item.origin)
    document.save(tmp_path / "edited.pdf")
    return Document(Catalogue(), tmp_path / "edited.pdf"), last.size


@pytest.mark.parametrize("edited", [[0, 0, 0, 0], [0, 1, 2, 3]])
def test_edits_change_no_size(tmp_path, edited):
    """Neither does a line grow each time, nor does one line that was edited change the others."""
    document, sizes = Document(Catalogue(), larger_edition(tmp_path)), []
    for n in edited:
        document, size = with_a_letter_more(document, n, tmp_path)
        sizes.append(size)
    assert len(set(sizes)) == 1
    added = [edited.count(n) * "ก" for n in range(len(LINES))]
    assert [item.text for item in lines_from_the_top(document)] == [line + more for line, more in zip(LINES, added)]


def test_a_font_with_a_long_name_is_found(tmp_path):
    """MuPDF cuts the name off after 31 bytes."""
    path = make(tmp_path / "a.pdf", BUNDLED / "GoogleSansThaiLoopless-Bold.ttf", str, "GoogleSansThaiLoopless-Bold")
    items = Document(Catalogue(), path).text_items(0)
    assert [item.text for item in items] == LINES
    assert items[0].lines[0][0].bold


def test_slanted_text_keeps_its_size(tmp_path):
    document = Document(Catalogue())
    document.set_text(0, None, [[Run("รอบ 1", "Mitr", 16, italic=True)]], (60, 100))
    document.save(tmp_path / "a.pdf")
    assert Document(Catalogue(), tmp_path / "a.pdf").text_items(0)[0].lines[0][0].size == 16


SIGNS = ".-,|'°+:"


@pytest.mark.parametrize("bare", [False, True])
@pytest.mark.parametrize("name", ["Sarabun-Regular", "Kanit-Italic", "ChakraPetch-Regular", "THSarabunNew-Regular"])
def test_a_sign_without_a_name_is_never_taken_for_a_mark(name, bare):
    """A small tone mark is as straight as a hyphen, and the dot below as round as a full stop."""
    font = TTFont(BUNDLED / f"{name}.ttf")
    codes, order = font.getBestCmap(), font.getGlyphOrder()
    looks = {misread._look(font.getGlyphSet(), codes[ord(mark)]): mark for mark in "่้๊๋ิีฺุํ" if ord(mark) in codes}
    reader = misread._EmbeddedFont.__new__(misread._EmbeddedFont)
    reader._font, reader._order, reader._glyphs = font, order, font.getGlyphSet()
    reader._codes = {} if bare else {glyph: chr(code) for code, glyph in codes.items()}
    reader._looks, reader._similar = looks, Catalogue().face("Sarabun", False, False)
    if bare:    # a file without names calls its glyphs by number
        reader._order = order = list(order)
        reader._glyphs = {f"glyph{n:05d}": reader._glyphs[glyph] for n, glyph in enumerate(order)}
        places = {sign: order.index(codes[ord(sign)]) for sign in SIGNS if ord(sign) in codes}
        reader._order = list(reader._glyphs)
    else:
        places = {sign: order.index(codes[ord(sign)]) for sign in SIGNS if ord(sign) in codes}
    assert all(reader.letters(place) in ("" if bare else sign, sign) for sign, place in places.items())


def without_marks(letter):
    return "" if letter in "\u0e48\u0e49\u0e37" else letter


@pytest.mark.parametrize("unit", list(Unit))
def test_nothing_writes_an_unknown_letter(tmp_path, unit):
    path = make(tmp_path / "a.pdf", SARABUN_NEW, without_marks, "Mystery", bare=True)
    for n, item in enumerate(Document(Catalogue(), path).text_items(0, unit)):
        if not item.is_unreadable:
            continue
        document = Document(Catalogue(), path)
        item, drawn_before = document.text_items(0, unit)[n], document.doc[0].get_pixmap().samples
        red = [[replace(run, color=(1, 0, 0)) for run in runs] for runs in item.paragraphs]
        with pytest.raises(UnknownLetters):
            document.set_text(0, item, red, item.origin)
        assert document.doc[0].get_pixmap().samples == drawn_before


def test_text_with_unknown_letters_is_never_written_back(tmp_path, win):  # noqa: F811
    win.load(make(tmp_path / "a.pdf", SARABUN_NEW, without_marks, "Mystery", bare=True))
    item = next(item for item in win.document.text_items(0) if item.is_unreadable)
    said = []
    win.view.edited.connect(said.append)
    win.view.select((0, item))
    win.view.edit_selection()
    assert win.view.editor is None and said
    win.view.replace_selection("ใหม่")
    win.view.commit()
    assert "ใหม่" in [other.text for other in win.document.text_items(0)]
    assert not any(UNREADABLE in run.text for other in win.document.text_items(0) if other.text == "ใหม่" for run in other.lines[0])
