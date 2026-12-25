"""The tools as a person uses them: tiles, menus, windows and what happens when something goes wrong."""
import pymupdf
import pytest
from PySide6.QtCore import QMimeData, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QColor, QDropEvent, QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QFileDialog, QMessageBox, QPushButton, QToolButton

from pdfthai import tools
from pdfthai.crashguard import CrashGuard
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.pagescope import PageScope
from pdfthai.signature import SignatureDialog, trimmed, without_paper
from pdfthai.stampdialog import StampDialog
from pdfthai.tools import files, pages
from test_ui import qt, ui, win  # noqa: F401 (fixtures)


@pytest.fixture
def five(win, tmp_path):  # noqa: F811
    pdf = pymupdf.open()
    for number in range(5):
        pdf.new_page(width=595, height=842).insert_text((60, 100), f"Page {number + 1}", fontsize=16)
    pdf.save(tmp_path / "ห้าหน้า.pdf")
    win.load(str(tmp_path / "ห้าหน้า.pdf"))
    return win


@pytest.fixture
def told(monkeypatch):
    """Everything the program says in a window, which is closed at once."""
    messages = []
    monkeypatch.setattr(QMessageBox, "exec", lambda box: messages.append(box.text()))
    for kind in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, kind, lambda parent, title, text, *_: messages.append(text))
    return messages


def answer(monkeypatch, dialog_class, fill=lambda dialog: None):
    """Fill in a tool's window and press its main button. Returns whether the window accepted."""
    accepted = []

    def run(dialog):
        dialog.show()
        fill(dialog)
        dialog.go.click()
        accepted.append(dialog.result() == QDialog.DialogCode.Accepted)
        dialog.hide()
        return dialog.result()
    monkeypatch.setattr(dialog_class, "exec", run)
    return accepted


def save_as(monkeypatch, path):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(path), ""))


def start(window, tool_class):
    window.tool_actions[tool_class].trigger()


def page_texts(document):
    return [document.doc[n].get_text().strip() for n in range(document.page_count)]


def test_every_tool_describes_itself_and_has_a_tile(qt):  # noqa: F811
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    tiles = [b for b in window.stack.widget(0).findChildren(QPushButton) if b.objectName() == "tile"]
    assert [t.accessibleName() for t in tiles] == [t.title for t in tools.TOOLS] and len(tiles) == 11
    assert all(len(t.description.split("\n")) == 2 and not t.icon.isspace() for t in tools.TOOLS)
    beside_page = [b.text() for b in window.tool_panel.buttons]
    over_page = [b.text() for b in window.tool_bar.findChildren(QToolButton)]
    assert beside_page == [t.title for t in tools.TOOLS if not t.on_tool_bar]
    assert [over_page.count(t.title) for t in tools.TOOLS if t.on_tool_bar] == [1, 1]


def test_tile_asks_for_a_file_first(qt, tmp_path, monkeypatch, told):  # noqa: F811
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    window.show()
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: ("", ""))
    tools.Rotate().start(window)
    assert window.document is None and not told
    pymupdf_file = pymupdf.open()
    pymupdf_file.new_page()
    pymupdf_file.save(tmp_path / "a.pdf")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(tmp_path / "a.pdf"), ""))
    answer(monkeypatch, pages.RotateDialog)
    tools.Rotate().start(window)
    assert window.document.doc[0].rotation == 90
    window.document._saved = window.document._stamp
    window.close()


def test_split(five, tmp_path, monkeypatch, told):
    folder = tmp_path / "ผล"
    folder.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(folder))
    answer(monkeypatch, files.SplitDialog, lambda d: d.pages_per_file.setValue(2))
    start(five, tools.Split)
    assert sorted(p.name for p in folder.iterdir()) == ["ห้าหน้า หน้า 1-2.pdf", "ห้าหน้า หน้า 3-4.pdf", "ห้าหน้า หน้า 5.pdf"]
    assert told == ["แยกได้ 3 ไฟล์"] and not five.document.dirty


def test_split_with_wrong_ranges_says_so(five, monkeypatch, told):
    accepted = answer(monkeypatch, files.SplitDialog, lambda d: (d.by_ranges.setChecked(True), d.ranges.setText("4-9")))
    start(five, tools.Split)
    assert accepted == [False] and "5 หน้า" in told[0]


def test_extract(five, tmp_path, monkeypatch, told):
    save_as(monkeypatch, tmp_path / "x.pdf")
    answer(monkeypatch, files.ExtractDialog, lambda d: (d.scope.some.setChecked(True), d.scope.ranges.setText("2, 4")))
    start(five, tools.ExtractPages)
    assert page_texts(Document(five.cat, tmp_path / "x.pdf")) == ["Page 2", "Page 4"]


def test_a_copy_never_replaces_the_opened_file(five, monkeypatch, told):
    before = five.document.path.read_bytes()
    save_as(monkeypatch, five.document.path)
    answer(monkeypatch, files.ExtractDialog)
    start(five, tools.ExtractPages)
    assert five.document.path.read_bytes() == before and "เปิดอยู่" in told[0]


def test_compress_says_when_nothing_is_gained(five, monkeypatch, told, tmp_path):
    save_as(monkeypatch, tmp_path / "c.pdf")
    monkeypatch.setattr(files.compression, "compressed", lambda *_: b"x" * 10_000_000)
    answer(monkeypatch, files.CompressDialog)
    start(five, tools.Compress)
    assert "เล็กอยู่แล้ว" in told[0] and not (tmp_path / "c.pdf").exists()


def test_compress(five, tmp_path, monkeypatch, told):
    save_as(monkeypatch, tmp_path / "c.pdf")
    answer(monkeypatch, files.CompressDialog, lambda d: d.choose(0))
    start(five, tools.Compress)
    assert (tmp_path / "c.pdf").stat().st_size < five.document.path.stat().st_size
    assert page_texts(Document(five.cat, tmp_path / "c.pdf")) == page_texts(five.document)


@pytest.mark.parametrize("again, fine", [("ลับ123", True), ("ลับ124", False)])
def test_password(five, tmp_path, monkeypatch, told, again, fine):
    save_as(monkeypatch, tmp_path / "p.pdf")
    accepted = answer(monkeypatch, files.PasswordDialog, lambda d: (d.password.setText("ลับ123"), d.again.setText(again)))
    start(five, tools.SetPassword)
    assert accepted == [fine] == [(tmp_path / "p.pdf").exists()]
    if fine:
        assert Document(five.cat, tmp_path / "p.pdf", "ลับ123").page_count == 5
    else:
        assert "ไม่ตรงกัน" in told[0]


def test_rotate_and_undo(five, monkeypatch):
    answer(monkeypatch, pages.RotateDialog, lambda d: d.turn.setCurrentIndex(1))
    start(five, tools.Rotate)
    assert [five.document.doc[n].rotation for n in range(5)] == [270] * 5
    five.undo()
    assert [five.document.doc[n].rotation for n in range(5)] == [0] * 5


def test_delete_pages(five, monkeypatch, told):
    answer(monkeypatch, pages.DeleteDialog, lambda d: (d.scope.some.setChecked(True), d.scope.ranges.setText("1-2")))
    start(five, tools.DeletePages)
    assert page_texts(five.document) == ["Page 3", "Page 4", "Page 5"] and five.pages.count() == 3
    accepted = answer(monkeypatch, pages.DeleteDialog, lambda d: (d.scope.some.setChecked(True), d.scope.ranges.setText("1-3")))
    start(five, tools.DeletePages)
    assert accepted == [False] and "ลบทุกหน้าไม่ได้" in told[0]


def test_add_watermark_then_remove_it(five, monkeypatch):
    clean = [five.document.render(n, 0.5) for n in range(5)]
    answer(monkeypatch, StampDialog, lambda d: (d.words.words.setEditText("ร่าง น้ำ"), d.refresh()))
    start(five, tools.AddWatermark)
    assert all(five.document.render(n, 0.5) != clean[n] for n in range(5))
    answer(monkeypatch, ui.WatermarkDialog)
    start(five, tools.RemoveWatermark)
    assert [five.document.render(n, 0.5) for n in range(5)] == clean


def test_watermark_needs_text_or_a_picture(five, monkeypatch, told, tmp_path):
    accepted = answer(monkeypatch, StampDialog, lambda d: (d.words.words.setEditText("  "), d.refresh()))
    start(five, tools.AddWatermark)
    (tmp_path / "bad.png").write_bytes(b"not a picture")
    accepted += answer(monkeypatch, StampDialog, lambda d: (d.sources.setCurrentIndex(1), d.from_picture.load(str(tmp_path / "bad.png"))))
    start(five, tools.AddWatermark)
    assert told == ["พิมพ์ข้อความลายน้ำก่อน", "เลือกรูปลายน้ำก่อน"] and not five.document.dirty


def sign(window, monkeypatch):
    answer(monkeypatch, SignatureDialog, lambda d: (d.sources.setCurrentIndex(1), d.typed.name.setText("ตั๋ง")))
    start(window, tools.Sign)


def test_sign_move_resize_and_put_down(five, monkeypatch, qt):  # noqa: F811
    sign(five, monkeypatch)
    view = five.view
    assert view.placement and five.placement_bar.isVisible()

    def drag(a, b):
        port = view.viewport()
        QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=a)
        QTest.mouseMove(port, (a + b) / 2)
        QTest.mouseMove(port, b)
        QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=b)
    middle = view.mapFromScene(view.placement.mapToScene(view.placement.size_rect().center()))
    old = view.placement.page_rect()
    drag(middle, middle + QPoint(60, -40))
    moved = view.placement.page_rect()
    step = view.transform().m11()
    assert moved[0] - old[0] == pytest.approx(60 / step, abs=2) and moved[1] - old[1] == pytest.approx(-40 / step, abs=2)
    corner = view.mapFromScene(view.placement.mapToScene(view.placement.size_rect().bottomRight()))
    drag(corner, corner + QPoint(50, 5))
    grown = view.placement.page_rect()
    assert grown[2] - grown[0] > moved[2] - moved[0] + 20 / step and grown[:2] == pytest.approx(moved[:2])
    QTest.keyClick(view.viewport(), Qt.Key.Key_Return)
    [signature] = five.document.signatures(0)
    assert signature.box == pytest.approx(grown, abs=1) and not view.placement and not five.placement_bar.isVisible()
    five.undo()
    assert not five.document.signatures(0)


def test_escape_and_undo_drop_the_signature(five, monkeypatch):
    sign(five, monkeypatch)
    QTest.keyClick(five.view.viewport(), Qt.Key.Key_Escape)
    assert not five.view.placement and not five.document.dirty
    sign(five, monkeypatch)
    five.undo()
    assert not five.view.placement and not five.document.dirty


def test_opening_another_file_drops_the_signature(five, monkeypatch, tmp_path):
    sign(five, monkeypatch)
    five.view.cancel()
    sign(five, monkeypatch)
    five.load(str(tmp_path / "ทดสอบ.pdf"))
    assert not five.view.placement and not five.placement_bar.isVisible()


@pytest.mark.parametrize("rotation", (90, 180, 270))
def test_signature_stands_upright_on_rotated_pages(five, monkeypatch, rotation):
    five.document.rotate_pages([0], rotation)
    five.view.show_document(five.document)
    sign(five, monkeypatch)
    image = five.view.placement.image
    five.view.commit()
    page = five.document.doc[0]
    [signature] = five.document.signatures(0)
    seen = pymupdf.Rect(signature.box) * page.rotation_matrix
    assert seen.width / seen.height == pytest.approx(image.width() / image.height(), rel=0.02)


def test_drawn_signature(qt):  # noqa: F811
    dialog = SignatureDialog(None)
    dialog.show()
    pad = dialog.drawn
    assert dialog.problem()
    QTest.mousePress(pad, Qt.MouseButton.LeftButton, pos=QPoint(60, 60))
    for x in range(60, 200, 10):
        QTest.mouseMove(pad, QPoint(x, 60 + x % 30))
    QTest.mouseRelease(pad, Qt.MouseButton.LeftButton, pos=QPoint(200, 60))
    picture = dialog.picture()
    assert not dialog.problem() and 400 < picture.width() < 700 and picture.height() < 250
    pad.clear()
    assert dialog.problem()


def test_paper_of_a_photographed_signature_becomes_clear(qt):  # noqa: F811
    image = QImage(80, 40, QImage.Format.Format_RGB32)
    image.fill(0xFFF4F2EC)
    for x in range(20, 60):
        image.setPixel(x, 20, 0xFF101040)
    ink = trimmed(without_paper(image))
    assert (ink.width(), ink.height()) == (40, 1)
    image.fill(0xFFFFFFFF)
    assert trimmed(without_paper(image)) is None


def test_page_scope(qt):  # noqa: F811
    scope = PageScope(6, 2, [1, 4])
    assert scope.pages() == [1, 4]
    scope.this.setChecked(True)
    assert scope.pages() == [2]
    scope.some.setChecked(True)
    assert "6 หน้า" in scope.problem()
    scope.ranges.setText("๒-๓")
    assert scope.pages() == [1, 2] and scope.problem() is None


@pytest.mark.parametrize("tool", [t for t in tools.TOOLS if t.needs_document], ids=lambda t: type(t).__name__)
def test_a_tool_that_breaks_leaves_the_document_and_the_program_alone(five, monkeypatch, told, tool):
    def broken(*_):
        raise RuntimeError("boom")
    monkeypatch.setattr(type(tool), "run", broken)
    before = page_texts(five.document)
    tool.start(five)
    assert told == [f"{tool.title} ไม่สำเร็จ เอกสารที่เปิดอยู่ไม่เปลี่ยน"]
    assert page_texts(five.document) == before and not five.document.dirty


@pytest.mark.parametrize("tool", [t for t in tools.TOOLS if t.needs_document], ids=lambda t: type(t).__name__)
def test_tools_respect_the_owner(five, told, tool, tmp_path):
    five.document.doc.save(tmp_path / "ro.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="",
                           permissions=pymupdf.PDF_PERM_PRINT)
    five.load(str(tmp_path / "ro.pdf"))
    assert not five.tool_actions[type(tool)].isEnabled()
    tool.start(five)
    assert "ไม่อนุญาต" in told[-1] and not five.document.dirty


def test_failed_change_is_undone(five, monkeypatch, told):
    before = page_texts(five.document)

    def half_done():
        with five.document.change():
            five.document.doc.delete_page(0)
            raise RuntimeError("boom")
    five.apply_change(half_done, "x")
    assert page_texts(five.document) == before and told


def test_crash_guard_tells_once_and_writes_it_down(five, monkeypatch, told):
    guard = CrashGuard(five)
    depth = []

    def show(*_):
        depth.append(1)
        guard.handle(ValueError, ValueError("again"), None)  # a second error while the window is open
    monkeypatch.setattr("pdfthai.crashguard.show_error", show)
    guard.handle(ValueError, ValueError("first"), None)
    assert depth == [1]
    text = open(guard._log.name, encoding="utf-8").read()
    assert "first" in text and "again" in text



@pytest.mark.parametrize("paper", [255, 178])
def test_photo_of_a_signature_loses_its_paper(qt, tmp_path, paper):  # noqa: F811
    photo = QImage(400, 200, QImage.Format.Format_RGB32)
    photo.fill(QColor(paper, paper, paper - 6))
    painter = QPainter(photo)
    painter.fillRect(100, 80, 200, 12, QColor(25, 35, 95))
    painter.end()
    photo.save(str(tmp_path / "ลายเซ็น.jpg"), quality=90)
    dialog = SignatureDialog(None)
    dialog.sources.setCurrentWidget(dialog.from_picture)
    files_dropped = QMimeData()
    files_dropped.setUrls([QUrl.fromLocalFile(str(tmp_path / "ลายเซ็น.jpg"))])
    dialog.from_picture.dropEvent(QDropEvent(QPointF(9, 9), Qt.DropAction.CopyAction, files_dropped,
                                             Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    picture = dialog.picture()
    assert abs(picture.width() - 200) < 6 and abs(picture.height() - 12) < 6
    assert picture.pixelColor(100, 6).alpha() == 255


def test_enter_goes_on_and_the_choices_come_before_the_buttons(five):
    for dialog in (files.SplitDialog(five, 5), files.CompressDialog(five, 1000), files.PasswordDialog(five),
                   pages.RotateDialog(five, 5, 0, []), pages.DeleteDialog(five, 5, 0, []), SignatureDialog(five),
                   StampDialog(five, five.document, 0, [])):
        dialog.show()
        QTest.qWait(20)
        assert dialog.focusWidget() not in (dialog.go, dialog.stop), type(dialog).__name__
        assert dialog.go.isDefault() and not dialog.stop.autoDefault()
        dialog.hide()


def test_removing_watermarks_has_a_key(win, monkeypatch):  # noqa: F811
    started = []
    monkeypatch.setattr(tools.RemoveWatermark, "start", lambda tool, window: started.append(window))
    win.activateWindow()
    QTest.keySequence(win, win.a_mark.shortcut())
    assert started == [win]
