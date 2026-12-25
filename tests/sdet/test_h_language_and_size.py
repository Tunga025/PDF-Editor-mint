"""TC-172..194: the interface in Thai and English, windows on screens of every size, and the panel of tools."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest
from PySide6.QtCore import QPointF, QSettings, Qt
from PySide6.QtGui import QAction
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QFileDialog, QMenu, QToolBar, QWidget

from kit import case, click, item, pump, texts
from pdfthai import language, tools
from pdfthai import app as ui
from pdfthai.stampdialog import StampDialog
from pdfthai.thaiqt import ThaiTranslator
from pdfthai.tools import files, pages
from pdfthai.writer import Run
from test_f_tools import differing, fill, save_to, seen, ten, words  # noqa: F401

TALK, FIT, PANEL = "ภาษาไทยและอังกฤษ", "ขนาดหน้าจอ", "แผงเครื่องมือ"
THAI = re.compile("[\u0e01-\u0e5b]")
ROOT = Path(ui.__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def thai_again():
    language.use_language("th")
    yield
    language.use_language("th")
    QSettings().remove("language")


def switch(win, code):
    win.change_language(code)
    pump(60)


def all_words(root):
    """Everything a person can read or have read aloud in a window, its menus and its tips."""
    found = set()
    for part in [root, *root.findChildren(QWidget), *root.findChildren(QAction)]:
        for name in ("text", "toolTip", "placeholderText", "title", "windowTitle", "accessibleName",
                     "accessibleDescription", "statusTip", "whatsThis", "suffix", "prefix"):
            ask = getattr(part, name, None)
            if callable(ask):
                try:
                    found.add(str(ask()))
                except TypeError:
                    pass
        if hasattr(part, "itemText") and hasattr(part, "count"):
            found |= {part.itemText(n) for n in range(part.count())}
        if hasattr(part, "tabText"):
            found |= {part.tabText(n) for n in range(part.count())}
    return {w for w in found if w}


@case(172, TALK, "เปลี่ยนเป็นภาษาอังกฤษ แล้วอ่านทุกปุ่ม เมนู คำแนะนำ และคำอ่านสำหรับโปรแกรมอ่านจอ", "ไม่มีภาษาไทยหลงเหลือ นอกจากชื่อภาษาไทย")
def test_no_thai_left(win, make):
    QSettings().remove("recent")  # Thai file names of other cases are not the program's words
    switch(win, "en")
    left = {w for w in all_words(win) if THAI.search(w)}
    win.load(make("a.pdf", ["plain"]))
    pump()
    left |= {w for w in all_words(win) if THAI.search(w)}
    left = {w for w in left if w not in ("ไทย", "Language (ภาษา)")}  # so that a person who reads only Thai finds the way back
    assert not left, f"เหลือ: {sorted(left)}"


@case(173, TALK, "ทำงานหลายอย่างในโหมดภาษาอังกฤษ แล้วอ่านข้อความแจ้งทุกข้อความ", "ข้อความแจ้งและคำเตือนเป็นอังกฤษทั้งหมด")
def test_messages(win, make, monkeypatch, said, tmp_path):
    path = make("a.pdf", *[["one", "two"] for _ in range(4)])
    (tmp_path / "bad.pdf").write_bytes(b"nothing")
    switch(win, "en")
    heard = []
    win.statusBar().messageChanged.connect(heard.append)
    win.load(str(tmp_path / "bad.pdf"))
    win.load(path)
    pump()
    out = tmp_path / "o"
    out.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *a: str(out))
    save_to(monkeypatch, tmp_path / "saved.pdf")
    fill(monkeypatch, files.SplitDialog, lambda d: d.pages_per_file.setValue(2))
    tools.Split().start(win)
    fill(monkeypatch, files.SplitDialog, lambda d: (d.by_ranges.setChecked(True), d.ranges.setText("99")))
    tools.Split().start(win)
    fill(monkeypatch, files.ExtractDialog)
    tools.ExtractPages().start(win)
    fill(monkeypatch, pages.RotateDialog)
    tools.Rotate().start(win)
    fill(monkeypatch, StampDialog, lambda d: d.words.words.setCurrentText("COPY"))
    tools.AddWatermark().start(win)
    fill(monkeypatch, files.PasswordDialog, lambda d: (d.password.setText("a"), d.again.setText("b")))
    tools.SetPassword().start(win)
    win.a_rotate.trigger()
    win.a_blank.trigger()
    pump()
    win.undo()
    win.a_select.trigger()
    it = item(win.document, "one")
    win.view.go_to(0)
    click(win, it.bbox[0] + 5, it.bbox[1] + 5)
    win.a_delete.trigger()
    pump()
    win.undo()
    win.save()
    win._dropped([str(tmp_path / "x.docx")])
    assert len(heard) >= 6 and len(said) >= 4
    bad = {m for m in [*heard, *said] if THAI.search(m)}
    assert not bad, f"ยังเป็นไทย: {sorted(bad)}"


@case(174, TALK, "คลิกขวาบนหน้าเอกสารและบนรายการหน้า ในโหมดภาษาอังกฤษ", "เมนูคลิกขวาเป็นอังกฤษ")
def test_context_menus(ten):  # noqa: F811
    from PySide6.QtCore import QTimer
    switch(ten, "en")
    shown = []

    def look():
        menu = QApplication.activePopupWidget()
        shown.append([a.text() for a in menu.actions() if a.text()])
        menu.close()
    for ask, point in ((ten._view_menu, ten.view.viewport().rect().center()),
                       (ten._page_menu, ten.pages.visualItemRect(ten.pages.item(1)).center())):
        QTimer.singleShot(200, look)
        ask(point)
    assert len(shown) == 2 and all(len(m) > 1 for m in shown)
    assert not [w for m in shown for w in m if THAI.search(w)]


@case(175, TALK, "ปุ่มมาตรฐานของ Qt เช่น OK และ Cancel ในแต่ละภาษา", "ไทยเมื่อเลือกไทย อังกฤษเมื่อเลือกอังกฤษ")
def test_standard_buttons(qt):
    translator = ThaiTranslator(qt)
    asked = [("QPlatformTheme", "OK"), ("QPlatformTheme", "Cancel"), ("QWidgetTextControl", "&Copy"), ("QLineEdit", "&Paste")]
    language.use_language("th")
    assert any(THAI.search(translator.translate(*a) or "") for a in asked)
    language.use_language("en")
    assert not [a for a in asked if THAI.search(translator.translate(*a) or "")]


@case(176, TALK, "สลับภาษา 11 ครั้ง แล้วกดเลิกทำ หมุนหน้า และค้นหาอย่างละครั้ง", "แต่ละคำสั่งทำงานครั้งเดียว ไม่มีของเก่าค้าง")
def test_many_switches(ten):  # noqa: F811
    for n in range(11):
        switch(ten, ("en", "th")[n % 2])
    ten.a_blank.trigger()
    ten.a_blank.trigger()
    pump()
    assert ten.document.page_count == 12
    ten.activateWindow()
    QTest.keyClick(ten, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert ten.document.page_count == 11
    turned = ten.document.doc[ten.view.current()].rotation
    QTest.keyClick(ten, Qt.Key.Key_R, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert ten.document.doc[ten.view.current()].rotation == (turned + 90) % 360
    QTest.keyClick(ten, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
    pump()
    assert ten.find.isVisible()
    assert len([b for b in ten.findChildren(QToolBar)]) == 3
    assert len([a for a in ten.actions() if a.text() == ten.a_undo.text()]) == 1


@case(177, TALK, "สลับภาษากลางเอกสาร 200 หน้า ขณะซูมและเลื่อนอยู่กลางหน้า", "เสร็จใน 2 วินาที หน้า ซูม และการแก้ยังอยู่")
def test_switch_in_long_file(win, make):
    win.load(make("a.pdf", *[[f"page {n + 1}"] for n in range(200)]))
    pump()
    win.a_blank.trigger()
    win.view.set_zoom(1.3)
    win.view.go_to(120)
    pump()
    bar = win.view.verticalScrollBar()
    bar.setValue(bar.value() + 300)
    pump()
    place = bar.value()
    start = time.time()
    win.change_language("en")
    pump()
    assert time.time() - start < 2
    assert win.view.zoom == pytest.approx(1.3) and win.document.dirty and win.document.can_undo
    moved = abs(win.view.verticalScrollBar().value() - place)
    assert moved < 50, f"หน้าเลื่อนไป {moved} จุด"


@case(178, TALK, "เลือกอังกฤษแล้วเปิดโปรแกรมใหม่ และกรณีค่าที่บันทึกไว้เสีย", "จำภาษาได้ ค่าที่เสียกลับเป็นไทย")
def test_remembered(tmp_path):
    code = ("import sys\nfrom PySide6.QtCore import QSettings, QTimer\nfrom PySide6.QtWidgets import QApplication\n"
            "from pdfthai import app\nfrom pdfthai.system import SYSTEM\n"
            "QApplication.setOrganizationName('PDFThai'); QApplication.setApplicationName('PDFThai')\n"
            "if sys.argv[1] != '-': QSettings().setValue('language', sys.argv[1])\n"
            "def look():\n w = next(w for w in QApplication.topLevelWidgets() if isinstance(w, app.MainWindow))\n"
            " print('OPEN=' + w.a_open.text()); w.close(); QApplication.quit()\n"
            "make = SYSTEM.create_application\n"
            "def created(argv):\n a = make(argv); QTimer.singleShot(300, look); return a\n"
            "type(SYSTEM).create_application = lambda self, argv: created(argv)\n"
            "app.main(['x'])")
    env = {**os.environ, "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "c"), "PYTHONIOENCODING": "utf-8"}
    for given, wanted in (("en", "Open"), ("-", "Open"), ("xx", "เปิด"), ("", "เปิด")):
        ran = subprocess.run([sys.executable, "-c", code, given], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60)
        assert f"OPEN={wanted}" in ran.stdout, f"{given!r}: {ran.stdout} {ran.stderr[-300:]}"


@case(179, TALK, "ทำงานชุดเดียวกันในภาษาไทยและอังกฤษ แล้วเทียบไฟล์ PDF ที่ได้", "ไฟล์เหมือนกันทุกหน้า ภาษาของเมนูไม่ติดไปในเอกสาร")
def test_same_file(win, make, tmp_path, monkeypatch):
    path = make("a.pdf", ["สวัสดี hello"], ["สอง"])
    for code in ("th", "en"):
        switch(win, code)
        win.load(path)
        pump()
        fill(monkeypatch, StampDialog, lambda d: d.words.words.setCurrentText("DRAFT"))
        tools.AddWatermark().start(win)
        win.document.set_text(1, None, [[Run("เพิ่ม added", size=20)]], (60, 300))
        win.document.save(tmp_path / f"{code}.pdf")
        win.document._saved = win.document._stamp
    for n in range(2):
        assert words(tmp_path / "th.pdf", n) == words(tmp_path / "en.pdf", n)
        assert differing(seen(tmp_path / "th.pdf", n), seen(tmp_path / "en.pdf", n)) == 0


@case(180, TALK, "สลับภาษาขณะพิมพ์ข้อความค้าง และขณะวางลายเซ็นค้าง", "ข้อความที่พิมพ์ถูกเก็บไว้ ไม่มีข้อผิดพลาด")
def test_switch_while_typing(win, make):
    win.load(make("a.pdf", ["เดิม"]))
    pump()
    win.a_text.trigger()
    win.view.start_new(win.view.pages[0], QPointF(200, 300))
    win.view.editor.insert_plain("ค้างอยู่ typed")
    switch(win, "en")
    assert "ค้างอยู่ typed" in texts(win.document)
    assert win.view.mode == "text"
    win.undo()
    assert texts(win.document) == ["เดิม"]


@case(181, TALK, "สลับภาษาขณะเปิดไฟล์ที่ห้ามแก้ไข", "ยังเปิดอ่านได้อย่างเดียว ปุ่มแก้ยังกดไม่ได้")
def test_switch_read_only(win, raw):
    import pymupdf
    path = raw("a.pdf", lambda p: p.insert_text((72, 100), "locked"), encryption=pymupdf.PDF_ENCRYPT_AES_256,
               owner_pw="o", user_pw="", permissions=int(pymupdf.PDF_PERM_PRINT))
    win.load(path)
    pump()
    assert not win.a_select.isEnabled()
    switch(win, "en")
    assert not win.a_select.isEnabled() and not win.a_save.isEnabled() and win.a_read.isChecked()


# -- sizes ----------------------------------------------------------------

LOOK = r"""
import sys
sys.path[:0] = ['tests', 'tests/sdet', '.']
import test_language_and_size as t
from PySide6.QtWidgets import QApplication
from pdfthai import app as ui, language, theme
from pdfthai.fonts import Catalogue
from PySide6.QtGui import QFontDatabase
a = QApplication(sys.argv)
a.setStyle('Fusion')
for f in ui.BUNDLED.glob('*.ttf'): QFontDatabase.addApplicationFont(str(f))
theme.apply(a)
room = a.primaryScreen().availableGeometry().size()
print('SCREEN', room.toTuple(), a.primaryScreen().devicePixelRatio())
for code in ('th', 'en'):
    language.use_language(code)
    w = ui.MainWindow(Catalogue(), load_fonts=False); w.show(); t.settle()
    def tell(what, part):
        for bad in t.cut_off(part): print('BAD', code, what, bad)
        if part.width() > room.width() or part.height() > room.height(): print('BAD', code, what, 'larger than the screen', part.size().toTuple())
    tell('first', w)
    d = t.paper(); w._use(d); w.a_select.trigger(); t.settle(); tell('document', w)
    for name, make in t.dialogs(w, d).items():
        g = make(); g.show(); t.settle(); tell(name, g); g.close()
    d._saved = d._stamp; w.close()
print('DONE')
"""


@pytest.mark.parametrize("screen,scale", (("1366x768", "1.25"), ("1920x1080", "1.5"), ("1920x1080", "1.75"), ("2560x1440", "2"), ("1366x768", "1")))
@case(182, FIT, "จอ 1366x768 ถึง 2560x1440 ที่ตั้งขยายหน้าจอ 100-200% ทั้งสองภาษา ทุกหน้าต่าง", "ไม่มีหน้าต่างล้นจอ ไม่มีข้อความถูกตัด")
def test_scaled_screens(tmp_path, screen, scale):
    w, h = screen.split("x")
    config = tmp_path / "s.json"
    config.write_text('{"synchronousWindowSystemEvents":true,"screens":[{"name":"a","x":0,"y":0,"width":%s,"height":%s,"logicalDpi":96,"logicalBaseDpi":96,"dpr":1}]}' % (w, h))
    env = {**os.environ, "QT_QPA_PLATFORM": f"offscreen:configfile={config}", "QT_SCALE_FACTOR": scale,
           "XDG_CONFIG_HOME": str(tmp_path), "PYTHONIOENCODING": "utf-8"}
    ran = subprocess.run([sys.executable, "-c", LOOK], cwd=ROOT, env=env, capture_output=True, text=True, timeout=120)
    assert "DONE" in ran.stdout, ran.stderr[-600:]
    wide = int(re.search(r"SCREEN \((\d+)", ran.stdout)[1])
    assert abs(wide - int(w) / float(scale)) <= 1, "จอจำลองไม่ได้ขนาดที่ตั้ง"
    bad = [line for line in ran.stdout.splitlines() if line.startswith("BAD")]
    assert not bad, "\n".join(bad[:8])


@case(183, FIT, "ลากย่อขยายหน้าต่างไปมา 60 ครั้งขณะเปิดเอกสารและพิมพ์ข้อความค้าง", "ไม่มีข้อผิดพลาด หน้าเดิมยังอยู่ ข้อความที่พิมพ์ค้างไม่หาย")
def test_resizing(ten):  # noqa: F811
    ten.view.go_to(6)
    ten.a_text.trigger()
    ten.view.start_new(ten.view.pages[6], QPointF(200, 300))
    ten.view.editor.insert_plain("ค้างไว้")
    for n in range(60):
        ten.resize(680 + (n * 137) % 900, 440 + (n * 91) % 500)
        QApplication.processEvents()
    ten.resize(1240, 820)
    pump()
    assert ten.view.editor and ten.view.current() == 6
    ten.view.commit()
    assert "ค้างไว้" in texts(ten.document, 6)


@case(184, FIT, "หน้าต่างแคบที่สุด 680x440 ใช้คำสั่งบนแถบเครื่องมือทุกปุ่ม", "ทุกปุ่มยังเห็นหรืออยู่ในเมนู และมีคำบอกเมื่อชี้")
def test_narrow_tools(ten):  # noqa: F811
    from PySide6.QtWidgets import QToolButton
    for code in ("th", "en"):
        switch(ten, code)
        ten.resize(680, 440)
        pump(60)
        for action in (ten.a_open, ten.a_save, ten.a_print, ten.a_find, ten.a_read, ten.a_select, ten.a_text, ten.a_highlight, ten.a_mark, ten.a_undo, ten.a_redo):
            button = next(b for b in ten.tool_bar.findChildren(QToolButton) if b.defaultAction() is action)
            right = button.mapTo(ten, button.rect().bottomRight())
            assert button.isVisible() and right.x() <= ten.width(), action.text()
            assert button.toolTip(), action.text()
        for button in (ten.page_button, ten.language_button):
            assert button.isVisible() and button.mapTo(ten, button.rect().topRight()).x() <= ten.width()
            assert button.toolTip() or button.toolButtonStyle() != Qt.ToolButtonStyle.ToolButtonIconOnly, \
                f"ปุ่ม {button.text()} เหลือแต่รูปและไม่มีคำบอกเมื่อชี้"
        assert all(b.toolTip() for b in ten.tool_panel.buttons), "ปุ่มในแผงเครื่องมือไม่มีคำบอกเมื่อชี้"


@case(185, FIT, "เต็มจอแล้วกลับมาในหน้าต่างแคบ และย่อหน้าต่างระหว่างดูแถบค้นหา", "แถบและปุ่มกลับมาครบ")
def test_full_and_back(ten):  # noqa: F811
    ten.resize(700, 500)
    pump()
    ten.a_find.trigger()
    pump()
    ten.a_full.trigger()
    pump(80)
    ten.a_full.trigger()
    pump(80)
    assert ten.tool_bar.isVisible() and ten.statusBar().isVisible()
    ten.resize(1240, 820)
    pump()
    assert ten.side.isVisible() and ten.tool_bar.has_words


@case(186, FIT, "หน้าแรกในหน้าต่างแคบสุด เลื่อนลงไปกดเครื่องมือตัวสุดท้าย", "ปุ่มอยู่ในจอและกดได้")
def test_first_screen_narrow(win, monkeypatch):
    from PySide6.QtWidgets import QPushButton, QScrollArea
    monkeypatch.setattr(QDialog, "exec", lambda d: 0)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *a: ([], ""))
    win.resize(680, 440)
    pump(60)
    started = []
    win.stack.widget(0).toolWanted.connect(started.append)
    tiles = [b for b in win.findChildren(QPushButton) if b.objectName() == "tile"]
    assert len(tiles) == len(tools.TOOLS)
    for tile in tiles:
        area = next(a for a in win.stack.widget(0).findChildren(QScrollArea) if a.isAncestorOf(tile))
        area.ensureWidgetVisible(tile)
        pump(5)
        middle = tile.mapTo(win, tile.rect().center())
        assert win.rect().contains(middle) and tile.isAncestorOf(win.childAt(middle)) or win.childAt(middle) is tile, tile.accessibleName()
    tiles[-1].click()
    assert started


# -- the panel of tools (1.2.4) ------------------------------------------------

def press(win, button):
    """Bring a button of the panel into view and click it with the mouse."""
    win.tool_panel.ensureWidgetVisible(button)
    pump(20)
    middle = button.mapTo(win, button.rect().center())
    assert win.childAt(middle) is button, f"คลิกปุ่ม {button.toolTip()} ไม่ได้ เพราะถูกบังหรืออยู่นอกหน้าต่าง"
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    pump(20)


def spy(monkeypatch):
    """Notes which tools are started, without opening their windows."""
    started = []
    for kind in {type(t) for t in tools.TOOLS}:
        monkeypatch.setattr(kind, "start", lambda self, window: started.append(self))
    return started


@pytest.mark.parametrize("size", ((1240, 820), (900, 600), (680, 440)))
@pytest.mark.parametrize("code", ("th", "en"))
@case(187, PANEL, "คลิกปุ่มทุกปุ่มในแผงเครื่องมือด้วยเมาส์ ที่หน้าต่าง 3 ขนาด ทั้งสองภาษา", "ทุกปุ่มอยู่ในจอหรือเลื่อนถึงได้ และเริ่มเครื่องมือของตัวเอง")
def test_panel_click(ten, monkeypatch, size, code):  # noqa: F811
    switch(ten, code)
    ten.resize(*size)
    pump(60)
    started = spy(monkeypatch)
    for button in ten.tool_panel.buttons:
        press(ten, button)
    names = [language.tr(t.title) for t in started]
    assert len(started) == len(ten.tool_panel.buttons) == len(set(names))
    assert names == [b.defaultAction().text() for b in ten.tool_panel.buttons]


@case(188, PANEL, "เทียบแผงเครื่องมือกับเครื่องมือทั้งหมดของโปรแกรม", "เครื่องมือทุกตัวหาได้จากแผงหรือแถบด้านบน")
def test_panel_complete(ten):  # noqa: F811
    from PySide6.QtWidgets import QToolButton
    top = {b.defaultAction() for b in ten.tool_bar.findChildren(QToolButton)} | set(ten.page_menu.actions())
    names = {a.text() for a in top if a} | {b.defaultAction().text() for b in ten.tool_panel.buttons}
    missing = [t.title for t in tools.TOOLS if t.title not in names and type(t).__name__ != "EditText"]
    assert not missing, missing


@case(189, PANEL, "เปิดไฟล์ที่ห้ามแก้ไข แล้วคลิกปุ่มในแผงเครื่องมือ", "ปุ่มที่แก้ไฟล์เป็นสีเทาและกดไม่ได้")
def test_panel_read_only(win, raw, monkeypatch):
    import pymupdf
    win.load(raw("a.pdf", lambda p: p.insert_text((72, 100), "locked"), encryption=pymupdf.PDF_ENCRYPT_AES_256,
                 owner_pw="o", user_pw="", permissions=int(pymupdf.PDF_PERM_PRINT)))
    pump(60)
    started = spy(monkeypatch)
    for button in win.tool_panel.buttons:
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert not [t.title for t in started if t.needs_document]
    assert win.tool_panel.isVisible()


@case(190, PANEL, "ดูเต็มจอแล้วกลับ และกลับไปหน้าแรก", "แผงซ่อนเมื่อเต็มจอ แล้วกลับมาเหมือนเดิม")
def test_panel_full_screen(ten):  # noqa: F811
    assert ten.tool_panel.isVisible()
    ten.a_full.trigger()
    pump(80)
    assert not ten.tool_panel.isVisible()
    ten.a_full.trigger()
    pump(80)
    assert ten.tool_panel.isVisible()


@case(191, PANEL, "เปิดเมนูของปุ่มบันทึก", "เมนูมีแต่การบันทึก")
def test_save_menu(ten, said):  # noqa: F811
    entries = [a.text() for a in ten.tool_bar.widgetForAction(ten.a_save).menu().actions() if a.text()]
    assert entries == ["บันทึก", "บันทึกเป็นไฟล์ใหม่…"]


@case(192, PANEL, "สลับภาษาจากปุ่มภาษาบนแถบเครื่องมือ ไปและกลับ", "เปลี่ยนทันที และเครื่องหมายถูกอยู่ที่ภาษาที่ใช้")
def test_language_button(ten):  # noqa: F811
    for wanted, opener in (("English", "Open"), ("ไทย", "เปิด")):
        next(a for a in ten.language_button.menu().actions() if a.text() == wanted).trigger()
        pump(80)
        assert ten.a_open.text() == opener
        assert [a.text() for a in ten.language_button.menu().actions() if a.isChecked()] == [wanted]


@pytest.mark.parametrize("width", (680, 759, 760, 900, 1023, 1024, 1240))
@case(193, PANEL, "ลดความกว้างหน้าต่างขณะมีแผงหน้า แผงเครื่องมือ และหน้าเอกสารพร้อมกัน", "หน้าเอกสารได้ที่อย่างน้อยครึ่งหนึ่ง และพอดีความกว้างไม่ต้องเลื่อนข้าง")
def test_room_for_page(ten, width):  # noqa: F811
    ten.resize(width, 700)
    pump(60)
    ten.a_fit.trigger()
    pump(60)
    assert ten.width() == width
    share = ten.view.width() / width
    assert share >= 0.5, f"หน้าเอกสารเหลือ {share:.0%} ของหน้าต่างกว้าง {width}"
    assert ten.view.horizontalScrollBar().maximum() <= 1


@case(194, PANEL, "คลิกเครื่องมือในแผงขณะพิมพ์ข้อความค้าง แล้วหมุนหน้า", "ข้อความที่พิมพ์ถูกเก็บก่อน แล้วเครื่องมือทำงาน")
def test_panel_while_typing(ten, monkeypatch):  # noqa: F811
    ten.a_text.trigger()
    ten.view.start_new(ten.view.pages[0], QPointF(200, 300))
    ten.view.editor.insert_plain("พิมพ์ค้าง")
    fill(monkeypatch, pages.RotateDialog)
    press(ten, next(b for b in ten.tool_panel.buttons if b.defaultAction() is ten.tool_actions[tools.Rotate]))
    assert "พิมพ์ค้าง" in texts(ten.document) and ten.document.doc[0].rotation == 90
