"""Signatures stay movable after they have been put on a page, also in a file that was closed."""
import pymupdf
import pytest
from PySide6.QtCore import QBuffer, QPoint, Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMenu

from pdfthai import mainwindow
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from test_ui import click, qt, spot, win  # noqa: F401

BOX = (100, 300, 220, 360)


def picture():
    """Red on the left, blue on the right."""
    image = QImage(240, 120, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    for x in range(120, 240):
        for y in range(120):
            image.setPixelColor(x, y, QColor("blue"))
    out = QBuffer()
    out.open(QBuffer.OpenModeFlag.WriteOnly)
    image.save(out, "PNG")
    return bytes(out.data())


@pytest.fixture
def signed(tmp_path, qt):  # noqa: F811
    document = Document(Catalogue())
    document.insert_blank(1)
    document.add_signature(0, BOX, picture())
    document.save(tmp_path / "s.pdf")
    return Document(Catalogue(), tmp_path / "s.pdf")


def color_at(document, x, y, pno=0, without=None):
    w, _, stride, data = document.render(pno, 1.0, without=without)
    return tuple(data[int(y) * stride + int(x) * 3:][:3])


def is_red(c):
    return c[0] > 200 and c[1] < 60 and c[2] < 60


def test_moves_after_reopening(signed):
    [signature] = signed.signatures(0)
    assert signature.box == pytest.approx(BOX, abs=0.1) and is_red(color_at(signed, 120, 330))
    signed.move_signature(0, signature, (300, 500, 540, 620))
    assert signed.signatures(0)[0].box == pytest.approx((300, 500, 540, 620), abs=0.1)
    assert is_red(color_at(signed, 340, 560)) and color_at(signed, 120, 330) == (255, 255, 255)
    signed.undo()
    assert is_red(color_at(signed, 120, 330))


def test_moves_to_another_page_and_can_be_removed(signed):
    [signature] = signed.signatures(0)
    signed.move_signature_to_page(0, signature, 1, BOX, signed.signature_picture(signature)[0])
    assert not signed.signatures(0) and is_red(color_at(signed, 120, 330, 1))
    signed.remove_signature(1, signed.signatures(1)[0])
    assert not signed.signatures(1)


def test_page_with_a_moved_corner(signed):
    signed.doc[0].set_cropbox(pymupdf.Rect(40, 60, 500, 700))
    signed._cache.clear()
    [signature] = signed.signatures(0)
    signed.move_signature(0, signature, BOX)
    assert signed.signatures(0)[0].box == pytest.approx(BOX, abs=0.1) and is_red(color_at(signed, 120, 330))


def test_drawing_without_it_leaves_the_file_alone(signed):
    [signature] = signed.signatures(0)
    before = signed.doc.xref_object(signature.xref)
    assert color_at(signed, 120, 330, without=signature) == (255, 255, 255)
    assert signed.doc.xref_object(signature.xref) == before and is_red(color_at(signed, 120, 330))


def test_stamps_of_other_programs_are_left_alone(signed):
    signed.doc[0].add_stamp_annot(pymupdf.Rect(300, 100, 400, 150), stamp=0)
    signed._cache.clear()
    assert len(signed.signatures(0)) == 1


def test_editing_text_keeps_it(signed):
    from pdfthai.writer import Run
    signed.set_text(0, None, [[Run("สวัสดี")]], (60, 100))
    signed.set_text(0, signed.text_items(0)[0], [[Run("ลาก่อน")]], (60, 100))
    assert signed.signatures(0)[0].box == pytest.approx(BOX, abs=0.1) and is_red(color_at(signed, 120, 330))


# -- the window -----------------------------------------------------------------


@pytest.fixture
def window(win, qt):  # noqa: F811
    win.document.insert_blank(1)
    win.document.add_signature(0, BOX, picture())
    win.view.show_document(win.document)
    win.a_read.trigger()
    qt.processEvents()
    return win


def drag(w, start, step):
    port, button, a = w.view.viewport(), Qt.MouseButton.LeftButton, spot(w, *start)
    QTest.mousePress(port, button, pos=a)
    QTest.mouseMove(port, a + step / 2)
    QTest.mouseMove(port, a + step)
    QTest.mouseRelease(port, button, pos=a + step)


@pytest.mark.parametrize("mode", ("a_read", "a_select"))
@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
def test_drag_a_signature_that_is_on_the_page(window, mode, rotation, qt):  # noqa: F811
    window.document.rotate_pages([0], rotation)
    window.view.show_document(window.document)
    getattr(window, mode).trigger()
    qt.processEvents()
    page, zoom = window.view.pages[0], window.view.transform().m11()
    before = page.mapRectToScene(*BOX[:2], BOX[2] - BOX[0], BOX[3] - BOX[1])
    drag(window, (160, 330), QPoint(40, 30))
    assert window.view.lifted and window.placement_bar.remove.isVisible()
    window.placement_bar.place.click()
    [signature] = window.document.signatures(0)
    x0, y0, x1, y1 = signature.box
    after = window.view.pages[0].mapRectToScene(x0, y0, x1 - x0, y1 - y0)
    assert after.left() - before.left() == pytest.approx(40 / zoom, abs=2)
    assert after.top() - before.top() == pytest.approx(30 / zoom, abs=2)
    assert after.width() == pytest.approx(before.width(), abs=1)


def test_looks_the_same_while_and_after_it_is_moved(window):
    click(window, 160, 330)
    image = window.view.placement.image
    assert is_red(image.pixelColor(20, 100).getRgb()[:3])
    assert image.pixelColor(image.width() - 20, 100).blue() > 200


def test_a_click_alone_changes_nothing(window):
    stamp = window.document._stamp
    click(window, 160, 330)
    assert window.view.lifted
    click(window, 400, 600)
    assert not window.view.lifted and not window.view.placement and window.document._stamp == stamp


def test_escape_puts_it_back(window):
    drag(window, (160, 330), QPoint(50, 50))
    QTest.keyClick(window.view.viewport(), Qt.Key.Key_Escape)
    assert window.document.signatures(0)[0].box == pytest.approx(BOX, abs=0.1) and not window.view.lifted


@pytest.mark.parametrize("how", ("key", "button"))
def test_remove(window, how):
    click(window, 160, 330)
    if how == "key":
        QTest.keyClick(window.view.viewport(), Qt.Key.Key_Delete)
    else:
        window.placement_bar.remove.click()
    assert not window.document.signatures(0) and not window.placement_bar.isVisible()
    window.a_undo.trigger()
    assert window.document.signatures(0)


def test_to_another_page(window, qt):  # noqa: F811
    window.view.set_zoom(0.3)
    qt.processEvents()
    click(window, 160, 330)
    click(window, 200, 300, page=1)
    window.placement_bar.place.click()
    assert [len(window.document.signatures(n)) for n in (0, 1)] == [0, 1]


def test_menu(window, monkeypatch):
    shown = []

    class Menu(QMenu):
        def exec(self, *_):
            shown.append({a.text(): a for a in self.actions()})
    monkeypatch.setattr(mainwindow, "QMenu", Menu)
    window._view_menu(spot(window, 160, 330))
    shown[-1]["ลบลายเซ็น"].trigger()
    assert not window.document.signatures(0)


def test_read_only_file_keeps_it_in_place(window, monkeypatch):
    monkeypatch.setattr(window.document, "can_edit", False)
    click(window, 160, 330)
    assert not window.view.lifted


# -- erasing a part ----------------------------------------------------------

@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
def test_erasing_a_part_leaves_the_rest_where_it_was(rotation, qt, tmp_path):  # noqa: F811
    document = Document(Catalogue())
    box = BOX if rotation in (0, 180) else (100, 300, 160, 420)
    document.add_signature(0, box, picture(), rotation)
    spots = [(x, y) for x in range(box[0] + 5, box[2], 10) for y in range(box[1] + 5, box[3], 10)]
    before = {place: color_at(document, *place) for place in spots}
    area = (box[0] - 5, box[1] - 5, box[0] + 32, box[1] + 22)
    document.erase_area(0, area)
    document.save(tmp_path / "o.pdf")
    document = Document(Catalogue(), tmp_path / "o.pdf")
    for x, y in spots:
        wiped = x < area[2] and y < area[3]
        assert color_at(document, x, y) == ((255, 255, 255) if wiped else before[x, y]), (x, y)
    assert len(document.signatures(0)) == 1


def test_erasing_all_of_a_signature_removes_it(signed):
    signed.erase_area(0, (90, 290, 230, 370))
    assert not signed.signatures(0) and not list(signed.doc[0].annots())
    signed.undo()
    assert len(signed.signatures(0)) == 1


def test_erasing_beside_a_signature_does_not_touch_it(signed):
    before = signed.signatures(0)
    signed.erase_area(0, (300, 300, 400, 400))
    assert signed.signatures(0) == before


# -- files that were changed by a program that writes pictures anew ----------

def test_a_signature_whose_picture_got_another_name_can_be_lifted(signed):
    signed.doc.rewrite_images(dpi_threshold=100, dpi_target=72, quality=60)
    signature = signed.signatures(0)[0]
    png, turned = signed.signature_picture(signature)
    assert QImage.fromData(png).width() > 0 and turned == 0


def test_a_signature_without_a_readable_picture_is_left_alone(signed):
    xref = signed.signatures(0)[0].xref
    look = int(signed.doc.xref_get_key(xref, "AP/N")[1].split()[0])
    signed.doc.xref_set_key(look, "Resources", "<<>>")
    signed._cache.clear()
    assert signed.signatures(0) == []
    signed.erase_area(0, (90, 290, 230, 370))
    assert not list(signed.doc[0].annots())
