"""TC-215..222: the tools that went away and Remove watermark on the bar (220, 221 and 223 went with the compress tool)."""
import re

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolButton

from kit import case, click, item, pump
from pdfthai import app as ui
from pdfthai.document import Document
from test_f_tools import differing, seen, sound, ten  # noqa: F401
from test_d_watermark import overlay
from test_h_language_and_size import all_words, switch, thai_again  # noqa: F401
from test_i_marks_and_updates import BOX, drag, ink, pair, tinted  # noqa: F401

TIDY, SIGN = "เครื่องมือที่เอาออกและย้ายที่", "ลายเซ็นที่ย้ายได้"
GONE = re.compile("ลบพื้นที่|เอกสารเปล่า|เริ่มจากหน้าเปล่า|erase area|blank document|blank page to start", re.I)


def marked(page):
    for y in range(100, 700, 40):
        page.insert_text((72, y), f"line {y}")
    page.insert_text((120, 500), "DRAFT", fontsize=110, color=(0.85, 0.85, 0.85), rotate=0)


@pytest.mark.parametrize("language", ("th", "en"))
@case(215, TIDY, "อ่านทุกปุ่ม เมนู และคำแนะนำทั้งไทยและอังกฤษ ทั้งหน้าแรกและตอนเปิดไฟล์", "ไม่มี ลบพื้นที่ หรือ เอกสารเปล่า เหลืออยู่")
def test_gone(win, make, language):
    switch(win, language)
    found = all_words(win)
    win.load(make("a.pdf", ["x"]))
    pump()
    found |= all_words(win)
    assert not [w for w in found if GONE.search(w)]


@case(216, TIDY, "กด Ctrl+N ทั้งตอนมีไฟล์ที่ยังไม่บันทึกและตอนไม่มีไฟล์", "ไม่มีอะไรเกิดขึ้น งานไม่หาย")
def test_no_new(win, make, said):
    win.activateWindow()
    QTest.keyClick(win, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert not win.document
    win.load(make("a.pdf", ["x"], ["y"]))
    win.document.rotate_pages([0], 90)
    QTest.keyClick(win, Qt.Key.Key_N, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert win.document.page_count == 2 and win.document.dirty and not said


@pytest.mark.parametrize("way", ("key", "button"))
@case(217, TIDY, "กด F8 และกดปุ่ม ลบลายน้ำ บนแถบเหนือหน้าเอกสาร แล้วลบทุกหน้า", "เปิดหน้าต่างลบลายน้ำ ลบแล้วข้อความอื่นครบ และเอาคืนได้")
def test_remove_from_bar(win, monkeypatch, said, tmp_path, way):
    opened = []

    def run(dialog):
        opened.append(dialog)
        return dialog.DialogCode.Accepted
    monkeypatch.setattr(ui.WatermarkDialog, "exec", run)
    overlay(tmp_path)
    win.load(str(tmp_path / "o.pdf"))
    before = seen(tmp_path / "o.pdf", 1)
    win.activateWindow()
    pump()
    if way == "key":
        QTest.keyClick(win, Qt.Key.Key_F8)
    else:
        button = next(b for b in win.tool_bar.findChildren(QToolButton) if b.defaultAction() is win.a_mark)
        assert button.isVisible()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    pump()
    assert len(opened) == 1, "หน้าต่างลบลายน้ำเปิดไม่ถูกครั้ง"
    win.document.save(tmp_path / "clean.pdf")
    assert differing(seen(tmp_path / "clean.pdf", 1), seen(tmp_path / "plain.pdf", 1)) == 0
    win.undo()
    win.document.save(tmp_path / "back.pdf")
    assert differing(seen(tmp_path / "back.pdf", 1), before) == 0


@case(218, TIDY, "หาปุ่ม ลบลายน้ำ ในแผงเครื่องมือด้านขวา", "มีที่แถบบนที่เดียว ไม่ซ้ำ และคำสั่งอื่นไม่ใช้ปุ่มลัด F8 ซ้ำ")
def test_one_place(ten):  # noqa: F811
    shown = [b for b in ten.findChildren(QToolButton) if b.isVisible() and "ลบลายน้ำ" in b.text()]
    assert len(shown) == 1
    keys = [a.shortcut().toString() for a in ten.findChildren(QAction) if not a.shortcut().isEmpty()]
    assert len(keys) == len(set(keys)), keys


@case(219, TIDY, "กด F8 ตอนไม่มีไฟล์ และในไฟล์ที่ห้ามแก้ไข", "ไม่มีหน้าต่างลบลายน้ำ ไม่มีข้อผิดพลาด และไฟล์ไม่เปลี่ยน")
def test_not_allowed(win, raw, monkeypatch, said):
    monkeypatch.setattr(ui.WatermarkDialog, "exec", lambda d: pytest.fail("หน้าต่างเปิดขึ้น"))
    win.load(raw("a.pdf", marked, encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="",
                 permissions=int(pymupdf.PDF_PERM_PRINT)))
    win.activateWindow()
    pump()
    QTest.keyClick(win, Qt.Key.Key_F8)
    pump()
    assert not win.document.dirty


@case(222, SIGN, "คลิกลายเซ็นที่ข้อมูลภาพในไฟล์เสียหรือถูกโปรแกรมอื่นวาดใหม่", "ไม่ขึ้นข้อผิดพลาด หน้าอื่นใช้งานได้")
def test_redrawn(win, pair, tmp_path):  # noqa: F811
    pair.save(tmp_path / "s.pdf")
    for key, value in (("AP", "null"), ("AP/N", "null")):
        doc = pymupdf.open(tmp_path / "s.pdf")
        note = next(a for a in doc[0].annots() if a.info["id"].startswith("mint-signature"))
        doc.xref_set_key(note.xref, key, value)
        doc.save(tmp_path / "bad.pdf")
        win.load(str(tmp_path / "bad.pdf"))
        pump()
        click(win, 120, 330)
        pump()
        assert not win.view.lifted
        win.document._saved = win.document._stamp
