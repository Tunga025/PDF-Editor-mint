"""Pictures of signatures without what is around the ink, and signatures that are remembered."""
import random
import re
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QMessageBox

from pdfthai import savedsignatures
from pdfthai.messages import PICTURE_FILTER
from pdfthai.paper import trimmed, without_paper
from pdfthai.sidepanels import SignPanel
from pdfthai.signature import SignatureDialog
from test_tools_ui import answer, five  # noqa: F401 (fixture)
from test_ui import click, qt, win  # noqa: F401 (fixtures)

WIDE, HIGH = 800, 550
AREA = (250, 200, 300, 120)     # where the ink of the signature is


def photo(paper="#ece9e2", ink="#26348c", pen=5, around=None, lines=False, shadow=False, thing=False):
    """A photo of a signature that nobody has."""
    image = QImage(WIDE, HIGH, QImage.Format.Format_RGB32)
    image.fill(QColor(around or paper))
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if around:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(paper))
        p.drawPolygon(QPolygonF([QPointF(90, 90), QPointF(710, 60), QPointF(730, 470), QPointF(70, 490)]))
    if lines:
        p.setPen(QPen(QColor("#a0b9d7"), 1.5))
        for y in range(30, HIGH, 48):
            p.drawLine(0, y, WIDE, y + 3)
    x, y, w, h = AREA
    path = QPainterPath(QPointF(x, y + h / 2))
    path.cubicTo(x + w * .2, y - h * .3, x + w * .2, y + h * 1.3, x + w * .5, y + h / 2)
    path.cubicTo(x + w * .7, y - h * .1, x + w * .8, y + h * 1.2, x + w, y + h * .4)
    p.setPen(QPen(QColor(ink), pen, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)
    if thing:
        p.setPen(QPen(QColor("#141416"), 26))
        p.drawLine(620, HIGH, 690, 380)
    light = QLinearGradient(0, 0, WIDE, HIGH)
    light.setColorAt(0, QColor(0, 0, 0, 110))
    light.setColorAt(1, QColor(0, 0, 0, 10))
    p.fillRect(image.rect(), light)
    if shadow:
        p.fillRect(0, 0, 300, HIGH, QColor(0, 0, 0, 90))
    dots = random.Random(5)
    for _ in range(9000):
        p.setPen(QColor(*[dots.choice((0, 255))] * 3, 14))
        p.drawPoint(dots.randrange(WIDE), dots.randrange(HIGH))
    p.end()
    return image


@pytest.mark.parametrize("look", [
    {}, {"shadow": True}, {"around": "#5c3e28"}, {"around": "#b0865c"}, {"around": "#1e1e20"}, {"around": "#1e1e20", "thing": True},
    {"lines": True}, {"ink": "#7880a5", "pen": 3}, {"paper": "#cdbe8c", "ink": "#1e1e23"}, {"ink": "#be1e28"}, {"pen": 14}],
    ids=lambda look: ",".join(look) or "plain")
def test_only_the_ink_is_left(qt, look):  # noqa: F811
    ink = trimmed(without_paper(photo(**look)))
    pen = look.get("pen", 5)
    assert abs(ink.width() - AREA[2] - pen) < 8 and abs(ink.height() - 55 - pen) < 8
    solid = sum(ink.pixelColor(x, y).alpha() > 200 for x in range(ink.width()) for y in range(ink.height()))
    assert solid > 300 * pen * 0.5


def test_dots_near_the_signature_stay_and_dirt_far_away_goes(qt):  # noqa: F811
    image = photo()
    p = QPainter(image)
    p.setBrush(QColor("#26348c"))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawEllipse(QPointF(400, 190), 4, 4)
    p.drawEllipse(QPointF(40, 500), 3, 3)
    p.end()
    ink = trimmed(without_paper(image))
    assert ink.width() < 320 and ink.height() > 80


def test_a_grainy_photo_is_quick_and_keeps_only_the_ink(qt):  # noqa: F811
    image = photo().convertToFormat(QImage.Format.Format_Grayscale8)
    p = QPainter(image)
    p.setBrush(QColor("#30303a"))
    p.drawEllipse(QPointF(400, 180), 6, 6)     # a dot of the signature
    p.end()
    dots, shades = random.Random(7), bytearray(image.constBits())
    grainy = bytes(min(255, max(0, round(shade + dots.gauss(0, 22)))) for shade in shades)
    grainy = QImage(grainy, WIDE, HIGH, image.bytesPerLine(), QImage.Format.Format_Grayscale8).copy()
    start = time.perf_counter()
    ink = trimmed(without_paper(grainy))
    assert time.perf_counter() - start < 5
    assert abs(ink.width() - 305) < 12 and 112 < ink.height() < 124  # from the dot down


def test_a_picture_without_a_signature_says_so(qt, tmp_path):  # noqa: F811
    dialog = SignatureDialog(None)
    for name, image in (("signed", photo()), ("empty", QImage(300, 200, QImage.Format.Format_RGB32))):
        if name == "empty":
            image.fill(Qt.GlobalColor.white)
        image.save(str(tmp_path / f"{name}.png"))
        dialog.from_picture.load(str(tmp_path / f"{name}.png"))
    assert dialog.from_picture.picture() is None
    assert "ไม่พบลายเซ็น" in dialog.from_picture._sample.text() and dialog.from_picture._sample.pixmap().isNull()


def signature(color="#1f3a93"):
    image = QImage(120, 50, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    p = QPainter(image)
    p.fillRect(10, 20, 100, 6, QColor(color))
    p.end()
    return trimmed(image)


def test_last_used_first_and_none_twice(qt, no_signatures_yet):  # noqa: F811
    assert savedsignatures.every_one() == []
    for color in ("#1f3a93", "#111111", "#1f3a93"):
        savedsignatures.remember(signature(color))
    (no_signatures_yet / "broken.png").write_bytes(b"no picture")
    blue, black = savedsignatures.every_one()
    assert blue.image.pixelColor(50, 3).name() == "#1f3a93" and black.image.pixelColor(50, 3).name() == "#111111"
    savedsignatures.forget(blue)
    assert [s.path for s in savedsignatures.every_one()] == [black.path]


def test_a_picture_is_offered_again_next_time(five, monkeypatch, tmp_path):  # noqa: F811
    photo().save(str(tmp_path / "me.jpg"))

    def choose(dialog):
        assert dialog.sources.count() == 3
        dialog.sources.setCurrentWidget(dialog.from_picture)
        dialog.from_picture.load(str(tmp_path / "me.jpg"))

    answer(monkeypatch, SignatureDialog, choose)
    _sign(five)
    first = five.view.placement.image
    five.view.commit()
    answer(monkeypatch, SignatureDialog, lambda d: pytest.fail("asked again"))
    _sign(five)
    assert five.view.placement.image.size() == first.size()
    five.view.commit()
    assert len(five.document.signatures(0)) == 2


def _sign(window):
    """Make a signature, or use the one that is remembered, and put it on the page."""
    from pdfthai.tools.pages import Sign
    Sign().run(window)
    click(window, 200, 350 + 150 * len(window.document.signatures(0)))


def test_not_remembered_when_not_wanted(five, monkeypatch):  # noqa: F811
    answer(monkeypatch, SignatureDialog, lambda d: (d.sources.setCurrentIndex(1), d.typed.name.setText("สมชาย"), d.remember.setChecked(False)))
    _sign(five)
    assert savedsignatures.every_one() == [] and five.view.placement


@pytest.mark.parametrize("answered, left", [(QMessageBox.StandardButton.Yes, 1), (QMessageBox.StandardButton.No, 2)])
def test_delete_a_remembered_one(qt, monkeypatch, answered, left):  # noqa: F811
    savedsignatures.remember(signature("#111111"))
    savedsignatures.remember(signature())
    monkeypatch.setattr(QMessageBox, "question", lambda *_: answered)
    panel = SignPanel()
    panel.cards[0].removeWanted.emit()
    assert len(savedsignatures.every_one()) == len(panel.cards) == left and panel.picture() is not None
    if left == 1:
        panel.cards[0].removeWanted.emit()
        assert panel.picture() is None


def test_goes_on_when_it_cannot_be_remembered(five, monkeypatch, no_signatures_yet):  # noqa: F811
    no_signatures_yet.write_text("a file where the folder should be")
    said = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: said.append(box.text()))
    answer(monkeypatch, SignatureDialog, lambda d: (d.sources.setCurrentIndex(1), d.typed.name.setText("สมชาย")))
    _sign(five)
    assert len(said) == 1 and five.view.placement


def test_the_windows_program_can_open_every_picture_it_offers():
    build = (Path(__file__).resolve().parent.parent / "packaging" / "windows" / "build.py").read_text("utf-8")
    built_in = {"png", "bmp"}
    plugin = {"jpg": "qjpeg", "jpeg": "qjpeg", "webp": "qwebp"}
    offered = set(re.findall(r"\*\.(\w+)", PICTURE_FILTER)) - built_in
    assert offered <= set(plugin) and all(f"imageformats/{plugin[kind]}.dll" in build for kind in offered)
