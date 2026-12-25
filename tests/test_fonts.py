"""The Thai fonts in the program, variable fonts, and the box for choosing a font."""
from pathlib import Path

import pymupdf
import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.ttLib import TTFont
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from pdfthai import fonts
from pdfthai.document import Document
from pdfthai.fonts import BUNDLED, Catalogue
from pdfthai.writer import Run
from test_ui import qt, win  # noqa: F401  the fixtures

WORDS = "กขน้ำที่ Ab"


def test_every_font_in_the_program_writes_thai_and_may_be_given_away():
    cat = Catalogue()
    assert len(cat.faces) == 46 and all(face.thai for group in cat.faces.values() for face in group)
    for face in (face for group in cat.faces.values() for face in group):
        maker = Path(face.source).name.split("-")[0]
        assert (BUNDLED / f"OFL-{maker}.txt").exists() or maker.removesuffix(".ttf") in (BUNDLED / "COPYRIGHT-TLWG.txt").read_text("utf-8"), maker


@pytest.fixture
def variable(tmp_path):
    """A font whose letters are 400 wide at weight 400 and 700 wide at weight 700."""
    letters = [".notdef", *(f"u{ord(c):04X}" for c in dict.fromkeys(WORDS))]

    def box(width):
        pen = TTGlyphPen(None)
        pen.moveTo((0, 0))
        for corner in ((0, 500), (width, 500), (width, 0)):
            pen.lineTo(corner)
        pen.closePath()
        return pen.glyph()

    made = FontBuilder(1000, isTTF=True)
    made.setupGlyphOrder(letters)
    made.setupCharacterMap({int(name[1:], 16): name for name in letters[1:]})
    made.setupGlyf({name: box(400) for name in letters})
    made.setupHorizontalMetrics({name: (400, 0) for name in letters})
    made.setupHorizontalHeader(ascent=800, descent=-200)
    made.setupNameTable({"familyName": "Changing Thai", "styleName": "Regular"})
    made.setupOS2()
    made.setupPost()
    made.setupFvar([("wght", 400, 400, 700, "Weight")], [])
    corners = [(0, 0), (0, 0), (300, 0), (300, 0), (0, 0), (300, 0), (0, 0), (0, 0)]
    from fontTools.ttLib.tables.TupleVariation import TupleVariation
    made.setupGvar({name: [TupleVariation({"wght": (0, 1, 1)}, corners)] for name in letters})
    folder = tmp_path / "installed"
    folder.mkdir()
    made.save(folder / "Changing[wght].ttf")
    return folder


def test_a_variable_font_gives_a_regular_and_a_bold(variable, tmp_path, monkeypatch):
    monkeypatch.setattr(fonts.SYSTEM, "font_folders", lambda: [variable], raising=False)
    cat = Catalogue()
    cat.load_system(tmp_path / "cache.json")
    again = Catalogue()
    again.load_system(tmp_path / "cache.json")
    assert again.faces["Changing Thai"] == cat.faces["Changing Thai"]
    for bold, width in ((False, 400), (True, 700)):
        face = again.face("Changing Thai", bold)
        assert face.bold == bold and face.path != face.source
        font = TTFont(face.path)
        assert "fvar" not in font and font["hmtx"]["u0E01"][0] == width
        document = Document(again)
        document.set_text(0, None, [[Run("กข", "Changing Thai", 20, bold=bold)]], (50, 100))
        document.save(tmp_path / "v.pdf")
        [item] = Document(again, tmp_path / "v.pdf").text_items(0)
        assert item.text == "กข" and item.lines[0][0].family == "Changing Thai"
        with pymupdf.open(tmp_path / "v.pdf") as pdf:
            [letter, _] = pdf[0].get_text("rawdict")["blocks"][0]["lines"][0]["spans"][0]["chars"]
            assert round(letter["bbox"][2] - letter["bbox"][0]) == round(width * 20 / 1000)


def test_an_older_national_font_is_replaced_by_its_newer_version():
    cat = Catalogue()
    for old, new in (("THSarabunNew-Bold", "Sarabun"), ("THNiramitAS", "Niramit"), ("THKodchasal", "Kodchasan"),
                     ("THMaliGrade6", "Mali"), ("THBaijam", "Bai Jamjuree"), ("THCharmofAU", "Charm"), ("THCharmonman", "Charmonman")):
        assert cat.match(old) == (new, False)


def test_the_font_box_finds_a_font_by_a_part_of_its_name(win):  # noqa: F811
    box = win.format_bar.family
    chosen = []
    win.format_bar.styleWanted.connect(chosen.append)
    box.setEnabled(True)
    box.setFocus()
    box.lineEdit().selectAll()
    QTest.keyClicks(box.lineEdit(), "jamj")
    assert box.completer().completionCount() == 1
    QTest.keyClick(box.completer().popup(), Qt.Key.Key_Down)
    QTest.keyClick(box.completer().popup(), Qt.Key.Key_Return)
    assert chosen[-1] == {"family": "Bai Jamjuree"} and box.currentText() == "Bai Jamjuree"
    box.lineEdit().selectAll()
    QTest.keyClicks(box.lineEdit(), "no such font")
    QTest.keyClick(box.lineEdit(), Qt.Key.Key_Return)
    assert box.currentText() == "Bai Jamjuree" and len(chosen) == 1


def test_the_list_of_fonts_draws_every_font(win):  # noqa: F811
    box = win.format_bar.family
    box.showPopup()
    for row in range(box.count()):
        box.view().scrollTo(box.model().index(row, 0))
        assert not box.view().viewport().grab().isNull()
    box.hidePopup()


def ink(cat, family, text):
    """Where the drawn letters start and end, in points."""
    document = Document(cat)
    document.set_text(0, None, [[Run(text, family, 40)]], (60, 100))
    picture = document.doc[0].get_pixmap(clip=(20, 30, 200, 130), dpi=144, colorspace="gray")
    dark = [i % picture.stride for i, shade in enumerate(picture.samples) if shade < 128]
    return min(dark) / 2, max(dark) / 2


@pytest.mark.parametrize("family", Catalogue().families())
def test_vowels_and_tones_stand_on_their_letter(family):
    cat = Catalogue()
    plain, topped = ink(cat, family, "ปป"), ink(cat, family, "ปู่ปี้")
    assert abs(plain[0] - topped[0]) < 5 and abs(plain[1] - topped[1]) < 12, (plain, topped)  # script letters have long tails


@pytest.mark.parametrize("family", Catalogue().families())
def test_words_are_copied_as_they_were_typed(tmp_path, family):
    words = "น้ำ ป้ำ ฝำ คำ ปู่ ผู้ ญู่"
    document = Document(Catalogue())
    document.set_text(0, None, [[Run(words, family, 24)]], (50, 100))
    document.save(tmp_path / "w.pdf")
    with pymupdf.open(tmp_path / "w.pdf") as pdf:
        assert pdf[0].get_text().strip() == words
    [item] = Document(Catalogue(), tmp_path / "w.pdf").text_items(0)
    assert item.text == words
