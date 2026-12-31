import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QFileDialog, QMessageBox

from pdfthai.textitem import Unit
from pdfthai import app as ui
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run

DATA = Path(__file__).parent / "data"


@pytest.fixture(scope="session")
def qt(tmp_path_factory):
    QSettings.setPath(QSettings.Format.NativeFormat, QSettings.Scope.UserScope, str(tmp_path_factory.mktemp("s")))
    QApplication.setOrganizationName(f"PDFThaiTest{os.getpid()}")  # macOS keeps one file for all
    a = QApplication.instance() or QApplication([])
    ui.theme.apply(a)
    return a


@pytest.fixture
def win(qt, tmp_path):
    w = ui.MainWindow(Catalogue(), load_fonts=False)
    w.show()
    w.format_bar.show_unit(Unit.LINE)
    d = Document(w.cat)
    d.set_text(0, None, [[Run("ที่นี่มีน้ำ")]], (60, 100))
    d.set_text(0, None, [[Run("บรรทัดสอง")]], (60, 160))
    d.save(tmp_path / "ทดสอบ.pdf")
    w.load(str(tmp_path / "ทดสอบ.pdf"))
    assert w.view.mode == "read"
    w.a_select.trigger()
    qt.processEvents()
    yield w
    w.view.cancel()
    close_unasked(w)


def close_unasked(w):
    """Close a window without saving what a test has changed."""
    for file in w.files:
        file.document._saved = file.document._stamp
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
    win.pages.reordered.emit([1, 0], [1])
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
    win.a_select.trigger()
    win.unit.setCurrentIndex(2)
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


def drag(w, a, b):
    port = w.view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(port, (a + b) / 2)
    QTest.mouseMove(port, b)
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=b)


def test_reading_select_copy_and_word(win):
    win.a_read.trigger()
    assert not win.format_bar.font_group.isVisible()
    drag(win, spot(win, 58, 95), spot(win, 300, 155))
    QTest.keyClick(win.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    assert QApplication.clipboard().text() == "ที่นี่มีน้ำ\nบรรทัดสอง"
    QTest.mouseDClick(win.view.viewport(), Qt.MouseButton.LeftButton, pos=spot(win, 64, 155))
    assert win.view.chosen_text() == "บรรทัด"
    QTest.keyClick(win.view, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    assert win.view.chosen_text() == "ที่นี่มีน้ำ\nบรรทัดสอง"
    assert not win.document.dirty


def test_edit_straight_from_reading(win):
    win.a_read.trigger()
    win.view.edit_at(spot(win, 70, 95))
    assert win.a_select.isChecked() and win.view.editor and win.format_bar.font_group.isVisible()
    win.view.editor.insert_plain(" ใหม่")
    win.view.commit()
    assert "ที่นี่มีน้ำ ใหม่" in texts(win)


def wait(done):
    for _ in range(300):
        QApplication.processEvents()
        if done():
            return
        QTest.qWait(10)
    raise AssertionError("timed out")


def test_find(win):
    for _ in range(3):
        win.a_blank.trigger()
    win.document.set_text(2, None, [[Run("บรรทัดท้าย")]], (60, 700))
    win.view.show_document(win.document)
    win.a_read.trigger()
    win.a_find.trigger()
    win.find.box.setText("บรรทัด")
    wait(lambda: win.find.count.text() == "1 / 2")
    QTest.keyClick(win.find.box, Qt.Key.Key_Return)
    assert win.find.count.text() == "2 / 2"
    assert win.view.current() == 2
    win.find.box.setText("ไม่มี")
    wait(lambda: win.find.count.text() == "ไม่พบ")
    QTest.keyClick(win.find.box, Qt.Key.Key_Escape)
    assert not win.find.isVisible() and not win.view.hits


def test_place_is_remembered(win, tmp_path):
    for _ in range(3):
        win.a_blank.trigger()
    win.save()
    win.page_box.setValue(3)
    assert win.view.current() == 2
    path = str(tmp_path / "ทดสอบ.pdf")
    win.load(str(DATA / "chrome.pdf"))
    assert win.view.current() == 0
    win.load(path)
    assert win.view.current() == 2
    assert ui.recent_files()[0][0] == str(Path(path).resolve())


def test_full_screen(win):
    win.a_read.trigger()
    win.a_full.trigger()
    assert win.isFullScreen() and not win.ribbon.isVisible() and not win.tab_row.isVisible()
    QTest.keyClick(win.view, Qt.Key.Key_Escape)
    assert not win.isFullScreen() and win.ribbon.isVisible() and win.tab_row.isVisible() and win.side.isVisible()


def test_full_screen_of_the_system_keeps_the_tools(win):
    win.showFullScreen()  # what the green button of a Mac does
    win.a_read.trigger()
    assert win.ribbon.isVisible() and win.tab_row.isVisible() and win.title_row.isVisible()
    win.a_full.trigger()
    assert win.isFullScreen() and not win.ribbon.isVisible()
    win.showNormal()      # and pressing it again
    assert win.ribbon.isVisible() and win.title_row.isVisible() and not win.isFullScreen()


def test_file_in_front_comes_back_when_it_is_opened_from_the_first_screens(win):
    path = str(DATA / "chrome.pdf")
    win.load(path)
    win.show_home()
    win.home.fileWanted.emit(path)  # chosen among the latest files
    assert not win.is_at_home()
    win.show_home()
    win.receive([path])             # a double click outside the program
    assert not win.is_at_home()


def test_print(win, tmp_path):
    from test_printing import lying, print_job
    from PySide6.QtPrintSupport import QPrinter
    import pymupdf
    win.a_blank.trigger()
    win.document.rotate_pages([1], 90)
    win.document.set_text(1, None, [[Run("แนวนอน", size=40)]], (300, 400), (0, -1))
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(tmp_path / "out.pdf"))
    win.run_print_job(print_job(printer, win.document, [0, 1]))
    assert win.statusBar().currentMessage() == "ส่งไปพิมพ์แล้ว 2 หน้า"
    out = pymupdf.open(tmp_path / "out.pdf")
    assert [p.rect.width > p.rect.height for p in out] == lying(False, True)
    for p in out:  # something is printed, and upright content fills the printable width
        assert min(p.get_pixmap(dpi=40).samples) < 100


def test_protected_file_opens_for_reading_only(win, tmp_path):
    import pymupdf
    src = pymupdf.open(DATA / "chrome.pdf")
    src.save(tmp_path / "ro.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="", permissions=0)
    win.load(str(tmp_path / "ro.pdf"))
    for a in (win.a_select, win.a_text, win.a_save, win.a_print, win.a_drop, win.a_rotate):
        assert not a.isEnabled()
    QApplication.clipboard().setText("เดิม")
    win.view.choose_all()
    win.copy()
    assert QApplication.clipboard().text() == "เดิม"
    assert win.a_find.isEnabled()


def test_built_in_buttons_are_thai(qt):
    from pdfthai.thaiqt import ThaiTranslator
    t = ThaiTranslator(qt)
    qt.installTranslator(t)
    try:
        box = QMessageBox()
        box.setStandardButtons(QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        assert sorted(b.text() for b in box.buttons()) == ["ตกลง", "ยกเลิก"]
        assert qt.translate("Any", "Not in the list") == "Not in the list"
    finally:
        qt.removeTranslator(t)


def test_no_thai_digits_on_screen():
    source = "".join(p.read_text("utf-8") for p in Path(ui.__file__).parent.glob("*.py"))
    assert not set(source) & set("๐๑๒๓๔๕๖๗๘๙")


def test_print_without_a_printer_says_so(win, monkeypatch):
    from pdfthai import printing
    told = []
    monkeypatch.setattr(printing, "printer_names", lambda: [])
    monkeypatch.setattr(QMessageBox, "information", lambda *a: told.append(a[2]))
    win.a_print.trigger()
    assert told and "ไม่พบเครื่องพิมพ์" in told[0]


def test_maker_is_shown_in_the_program_only(win, tmp_path):
    from PySide6.QtWidgets import QLabel
    name = "Nuttachat Kumnerdpetch"
    win.resize(1280, 800)
    win.show_home()
    QTest.qWait(30)
    assert any(name in w.text() and w.isVisible() for w in win.home.findChildren(QLabel))
    win.document.save(tmp_path / "out.pdf")
    import pymupdf
    with pymupdf.open(tmp_path / "out.pdf") as saved:
        assert name not in saved[0].get_text() + str(saved.metadata)


def test_first_screen_has_no_tool_bar(qt):
    w = ui.MainWindow(Catalogue(), load_fonts=False)
    w.show()
    assert w.is_at_home() and not w.ribbon.isVisible()


def test_remove_watermark_from_the_menu(win, tmp_path, monkeypatch):
    import pymupdf
    d = pymupdf.open()
    for _ in range(3):
        p = d.new_page()
        p.insert_text((60, 400), "Body text that stays where it is on this page", fontsize=14)
        p.insert_text((100, 550), "DRAFT", fontsize=120, color=(.8, .8, .8), morph=(pymupdf.Point(100, 550), pymupdf.Matrix(45)))
    d.save(tmp_path / "m.pdf")
    win.load(str(tmp_path / "m.pdf"))
    seen = []

    def answer(dialog):
        seen.append((dialog.pages(), dialog.before.pixmap().toImage() != dialog.after.pixmap().toImage()))
        return ui.QDialog.DialogCode.Accepted
    monkeypatch.setattr(ui.WatermarkDialog, "exec", answer)
    win.a_mark.trigger()
    assert seen == [([0, 1, 2], True)]
    assert all("DRAFT" not in "".join(i.text for i in win.document.text_items(n)) for n in range(3))
    win.undo()
    assert "DRAFT" in "".join(i.text for i in win.document.text_items(1))


def test_moving_over_the_edge_keeps_the_text(win):
    win.a_select.trigger()
    click(win, 70, 95)
    before = win.document.text_items(0)[0].origin
    port = win.view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=spot(win, 70, 95))
    QTest.mouseMove(port, spot(win, 90, 110))
    QTest.mouseMove(port, spot(win, 70, -8))
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=spot(win, 70, -8))
    assert win.document.text_items(0)[0].origin == before and not win.document.dirty


def test_a_message_leaves_the_page_number_in_sight(win):
    win.a_rotate.trigger()
    assert win.statusBar().currentMessage() and win.page_box.isVisible() and win.zoom_label.isVisible()
