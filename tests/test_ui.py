import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from pdfthai import app as ui
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="session")
def qt(tmp_path_factory):
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("s")))
    QApplication.setOrganizationName("PDFThaiTest")
    a = QApplication.instance() or QApplication([])
    a.setStyleSheet(ui.STYLE)
    return a


@pytest.fixture
def win(qt, tmp_path):
    w = ui.MainWindow(Catalogue(), load_fonts=False)
    w.show()
    d = Document(w.cat)
    d.set_text(0, None, [[Run("ที่นี่มีน้ำ")]], (60, 100))
    d.set_text(0, None, [[Run("บรรทัดสอง")]], (60, 160))
    d.save(tmp_path / "ทดสอบ.pdf")
    w.load(str(tmp_path / "ทดสอบ.pdf"))
    qt.processEvents()
    yield w
    w.view.cancel()
    if w.document:
        w.document._saved = w.document._stamp
    w.close()


def spot(w, x, y, page=0):
    return w.view.mapFromScene(w.view.pages[page].mapToScene(QPointF(x, y)))


def click(w, x, y, page=0):
    QTest.mouseClick(w.view.viewport(), Qt.MouseButton.LeftButton, pos=spot(w, x, y, page))


def texts(w, page=0):
    return sorted(i.text for i in w.document.text_items(page))


def test_double_click_edit_and_save(win, tmp_path):
    click(win, 70, 95)
    assert win.view.selection[1].text == "ที่นี่มีน้ำ"
    QTest.mouseDClick(win.view.viewport(), Qt.MouseButton.LeftButton, pos=spot(win, 70, 95))
    assert win.view.editor
    win.view.editor.insert_plain("ใจ ผู้ใหญ่")
    click(win, 400, 500)
    assert not win.view.editor
    assert texts(win) == ["ที่นี่มีน้ำใจ ผู้ใหญ่", "บรรทัดสอง"]
    assert win.windowTitle().startswith("ทดสอบ.pdf *")
    assert win.save()
    again = Document(win.cat, tmp_path / "ทดสอบ.pdf")
    assert sorted(i.text for i in again.text_items(0)) == texts(win)


def test_unchanged_edit_leaves_file_alone(win):
    click(win, 70, 95)
    win.view.edit_selection()
    win.view.commit()
    assert not win.document.dirty


def test_escape_cancels(win):
    click(win, 70, 95)
    win.view.edit_selection()
    win.view.editor.insert_plain("xxx")
    QTest.keyClick(win.view.viewport(), Qt.Key.Key_Escape)
    assert not win.view.editor and not win.document.dirty


def test_delete_key_and_undo(win):
    click(win, 70, 95)
    QTest.keyClick(win.view, Qt.Key.Key_Delete)
    assert texts(win) == ["บรรทัดสอง"]
    win.undo()
    assert len(texts(win)) == 2


def test_add_text_with_style(win):
    win.a_text.trigger()
    win._style(size=24.0, bold=True, family="Kanit")
    click(win, 200, 300)
    win.view.editor.insert_plain("เพิ่มใหม่\nน้ำ")
    QTest.keyClick(win.view.viewport(), Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)
    items = [i for i in win.document.text_items(0) if i.text in ("เพิ่มใหม่", "น้ำ")]
    assert [(i.lines[0][0].family, i.lines[0][0].size, i.lines[0][0].bold) for i in items] == [("Kanit", 24, True)] * 2
    assert items[0].origin == pytest.approx((200, 300), abs=1)


def test_drag_moves_text(win):
    a, b = spot(win, 70, 95), spot(win, 170, 295)
    port = win.view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(port, a + QPoint(20, 20))
    QTest.mouseMove(port, b)
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=b)
    [moved] = [i for i in win.document.text_items(0) if i.text == "ที่นี่มีน้ำ"]
    assert moved.origin == pytest.approx((160, 300), abs=2)


def test_erase_drag(win):
    win.a_erase.trigger()
    port = win.view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=spot(win, 40, 80))
    QTest.mouseMove(port, spot(win, 300, 112))
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=spot(win, 300, 112))
    assert texts(win) == ["บรรทัดสอง"]


def test_restyle_selection(win):
    click(win, 70, 155)
    win._style(size=30.0)
    assert win.view.selection[1].lines[0][0].size == 30
    win._style(color=(1.0, 0.0, 0.0))
    assert win.view.selection[1].lines[0][0].color == (1, 0, 0)


def test_restyle_part_while_editing(win):
    click(win, 70, 155)
    win.view.edit_selection()
    cur = win.view.editor.textCursor()
    cur.setPosition(0)
    cur.setPosition(6, cur.MoveMode.KeepAnchor)
    win.view.editor.setTextCursor(cur)
    win._style(bold=True)
    win.view.commit()
    [item] = [i for i in win.document.text_items(0) if i.text == "บรรทัดสอง"]
    assert [(r.text, r.bold) for r in item.lines[0]] == [("บรรทัด", True), ("สอง", False)]


def test_page_operations(win):
    win.a_blank.trigger()
    assert win.document.page_count == 2 == win.pages.count()
    win.pages.setCurrentRow(0)
    win.a_rotate.trigger()
    assert win.document.geometry(0)[2] == 90
    # Text added on a rotated page is upright for the reader.
    win.a_text.trigger()
    click(win, 300, 400)
    win.view.editor.insert_plain("ตั้งตรง")
    win.view.commit()
    [item] = [i for i in win.document.text_items(0) if i.text == "ตั้งตรง"]
    assert item.direction == (0, -1)
    win.pages.reordered.emit([1, 0])
    assert texts(win) == []
    win.pages.setCurrentRow(0)
    win.a_drop.trigger()
    assert win.document.page_count == 1
    for _ in range(5):
        win.undo()
    assert win.document.page_count == 1 and not win.document.dirty and win.pages.count() == 1


def test_merge_dialog(win, tmp_path, monkeypatch):
    out = tmp_path / "รวม.pdf"
    d = ui.MergeDialog(win, [str(tmp_path / "ทดสอบ.pdf"), str(DATA / "chrome.pdf")])
    d.table.selectRow(1)
    d._move(-1)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(out), ""))
    warned = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: warned.append(a[2]))
    d.table.item(0, 2).setText("1-9")
    d._merge()
    assert warned and not out.exists()
    d.table.item(0, 2).setText("1")
    d._merge()
    assert Document(win.cat, out).page_count == 2
    assert Document(win.cat, out).text_items(0)[0].text == "บันทึกข้อความ น้ำใจผู้ใหญ่"


def test_paragraph_mode(win):
    win.load(str(DATA / "libreoffice.pdf"))
    win.unit.setCurrentIndex(1)
    body = next(i for i in win.document.text_items(0, True) if len(i.lines) == 3)
    win.view.select((0, body))
    win.view.edit_selection()
    win.view.editor.insert_plain(" เพิ่มเติมเพื่อให้ยาวขึ้นอีกหนึ่งบรรทัดของเอกสารฉบับนี้ครับผม")
    win.view.commit()
    body = next(i for i in win.document.text_items(0, True) if i.text.startswith("เรียน"))
    assert len(body.lines) == 4 and body.text.endswith("ครับผม")


def test_long_new_text_wraps_inside_page(win):
    win.a_text.trigger()
    click(win, 300, 300)
    win.view.editor.insert_plain("โปรแกรมนี้สามารถแก้ไขข้อความภาษาไทยได้เต็มรูปแบบและรวมไฟล์ได้")
    win.view.commit()
    assert all(i.bbox[2] < 595 for i in win.document.text_items(0))
    assert len(texts(win)) == 4
