"""The tabs, the smaller tools and the first screens, used through the window as a person uses them."""
import sys
from pathlib import Path

import pymupdf
import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QMessageBox

from pdfthai import savedsignatures, settings, theme, worktabs
from pdfthai.cards import ToolTile
from pdfthai.home import FAVORITES, RECENT, SETTINGS, START
from pdfthai.linkdialog import LinkDialog
from pdfthai.notedialog import NoteDialog
from pdfthai.shapes import Kind
from pdfthai.signature import SignatureDialog
from test_tools_ui import answer, five, told  # noqa: F401 (fixtures)
from test_ui import click, drag, qt, spot, texts, win  # noqa: F401 (fixtures)

FORMS = Path(__file__).parent / "data"


@pytest.fixture(autouse=True)
def no_hidden_errors(monkeypatch):
    """An error in a slot does not stop a test by itself."""
    errors = []
    monkeypatch.setattr(sys, "excepthook", lambda kind, error, _: errors.append(error))
    yield
    assert not errors


@pytest.fixture
def form(win, tmp_path):  # noqa: F811
    """A form with two boxes for text, a check box and a list."""
    pdf = pymupdf.open()
    page = pdf.new_page(width=595, height=842)
    page.insert_text((60, 80), "Form", fontsize=16)
    kinds = pymupdf
    for name, kind, box, options in (("name", kinds.PDF_WIDGET_TYPE_TEXT, (60, 100, 300, 125), None),
                                     ("town", kinds.PDF_WIDGET_TYPE_TEXT, (60, 150, 300, 175), None),
                                     ("agree", kinds.PDF_WIDGET_TYPE_CHECKBOX, (60, 200, 80, 220), None),
                                     ("size", kinds.PDF_WIDGET_TYPE_COMBOBOX, (60, 250, 200, 272), ["S", "M", "L"])):
        field = pymupdf.Widget()
        field.field_name, field.field_type, field.rect = name, kind, pymupdf.Rect(box)
        if options:
            field.choice_values = options
            field.field_value = "S"
        page.add_widget(field)
    pdf.save(tmp_path / "form.pdf")
    win.load(str(tmp_path / "form.pdf"))
    return win


def pull(window, start, end, page=0):
    """Drag from one place of a page to another."""
    drag(window, spot(window, *start, page), spot(window, *end, page))


# -- tabs ----------------------------------------------------------------------


@pytest.mark.parametrize("key, action", [("edit", "a_select"), ("fill", "a_type"), ("sign", "a_place"), ("highlight", "a_highlight"),
                                         ("notes", "a_note"), ("view", "a_read"), ("password", "a_read"), ("watermark", "a_read")])
def test_a_tab_takes_up_its_first_tool(five, key, action):  # noqa: F811
    QTest.mouseClick(five.tab_row.tabs[key], Qt.MouseButton.LeftButton)
    assert five.tab == key and five.tab_row.tabs[key].isChecked() and getattr(five, action).isChecked()
    panel = {"sign": five.sign_panel, "notes": five.notes_panel}.get(key, five.side)
    assert five.left.currentWidget() is panel and panel.isVisible()


def test_a_form_starts_with_filling_in_its_fields(form):
    form.open_tab(worktabs.FILL)
    assert form.a_fill.isChecked()


# -- pictures, links and shapes ------------------------------------------------


def test_a_picture_is_put_on_the_page(five, monkeypatch, tmp_path):  # noqa: F811
    picture = QImage(200, 100, QImage.Format.Format_RGB32)
    picture.fill(0xFF2060C0)
    picture.save(str(tmp_path / "logo.png"))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(tmp_path / "logo.png"), ""))
    five.a_image.trigger()
    assert five.view.placement and five.placement_bar.isVisible()
    five.placement_bar.place_button.click()
    assert [s.kind for s in five.document.signatures(0)] == ["picture"]
    five.undo()
    assert not five.document.signatures(0)


def test_a_broken_picture_is_refused_in_words(five, monkeypatch, tmp_path):  # noqa: F811
    (tmp_path / "bad.png").write_bytes(b"nothing")
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(tmp_path / "bad.png"), ""))
    five.a_image.trigger()
    assert not five.view.placement and "PNG" in five.statusBar().currentMessage()


@pytest.mark.parametrize("words, target", [("www.example.com", "https://www.example.com"), ("me@example.com", "mailto:me@example.com")])
def test_a_link_to_the_web(five, monkeypatch, words, target):  # noqa: F811
    answer(monkeypatch, LinkDialog, lambda d: d.address.setText(words))
    five.a_link.trigger()
    pull(five, (60, 200), (200, 240))
    [(box, _, there)] = five.document.links(0)
    assert there == target and box == pytest.approx((60, 200, 200, 240), abs=2)


def test_a_link_to_a_page_is_followed_and_removed(five, monkeypatch):  # noqa: F811
    answer(monkeypatch, LinkDialog, lambda d: d.page.setValue(4))
    five.a_link.trigger()
    pull(five, (60, 200), (200, 240))
    five.a_read.trigger()
    click(five, 100, 220)
    assert five.view.current() == 3
    five.view.go_to(0)
    five.document.additions.remove_link(0, five.document.links(0)[0][0])
    assert not five.document.links(0)


def test_no_link_when_the_question_is_closed(five, monkeypatch):  # noqa: F811
    monkeypatch.setattr(LinkDialog, "exec", lambda dialog: 0)
    five.a_link.trigger()
    pull(five, (60, 200), (200, 240))
    assert not five.document.links(0) and not five.document.dirty


@pytest.mark.parametrize("kind", Kind)
def test_a_shape_is_drawn_moved_and_removed(five, kind):  # noqa: F811
    five.a_shape.trigger()
    five.shape_menu._choose("kind", kind)
    pull(five, (100, 200), (200, 280))
    [shape] = five.document.additions.shapes(0)
    assert shape.kind == kind and shape.box == pytest.approx((100, 200, 200, 280), abs=2)
    edge = {Kind.BOX: (100, 240), Kind.OVAL: (100, 240)}.get(kind, (150, 240))
    pull(five, edge, (edge[0] + 50, edge[1] + 30))
    [moved] = five.document.additions.shapes(0)
    assert moved.box == pytest.approx((150, 230, 250, 310), abs=2)
    click(five, edge[0] + 50, edge[1] + 30)
    QTest.keyClick(five.view.viewport(), Qt.Key.Key_Delete)
    assert not five.document.additions.shapes(0)


# -- notes ---------------------------------------------------------------------


def test_a_note_is_written_changed_and_removed(five, monkeypatch):  # noqa: F811
    five.open_tab(worktabs.NOTES)
    assert not five.a_change_note.isEnabled()
    answer(monkeypatch, NoteDialog, lambda d: d.box.setPlainText("ถามวันที่กับลูกค้า"))
    click(five, 300, 300)
    [note] = five.document.additions.remarks(0)
    assert note.text == "ถามวันที่กับลูกค้า" and five.notes_panel.list.count() == 1
    five.notes_panel.list.setCurrentRow(0)
    five._sync()
    assert five.a_change_note.isEnabled()
    answer(monkeypatch, NoteDialog, lambda d: d.box.setPlainText("ถามแล้ว"))
    five.a_change_note.trigger()
    assert [n.text for n in five.document.additions.remarks(0)] == ["ถามแล้ว"]
    answer(monkeypatch, NoteDialog, lambda d: d.box.setPlainText("เรียบร้อย"))
    notes = five.notes_panel.list
    place = notes.visualItemRect(notes.item(0)).center()
    QTest.mouseClick(notes.viewport(), Qt.MouseButton.LeftButton, pos=place)
    QTest.mouseDClick(notes.viewport(), Qt.MouseButton.LeftButton, pos=place)
    QTest.qWait(30)
    assert [n.text for n in five.document.additions.remarks(0)] == ["เรียบร้อย"]
    five.notes_panel.list.setCurrentRow(0)
    five._sync()
    five.a_remove_note.trigger()
    assert not five.document.additions.remarks(0) and five.notes_panel.list.count() == 0


# -- filling in ----------------------------------------------------------------


def test_fields_are_filled_in_one_after_the_other(form):
    form.open_tab(worktabs.FILL)
    click(form, 100, 112)
    QTest.keyClicks(form.view.field, "Somchai")
    QTest.keyClick(form.view.field, Qt.Key.Key_Tab)
    form.view.field.insertPlainText("เชียงใหม่")
    QTest.keyClick(form.view.field, Qt.Key.Key_Return)
    click(form, 70, 210)
    values = {field.name: field for field in form.document.additions.fields(0)}
    assert values["name"].value == "Somchai" and values["town"].value == "เชียงใหม่" and values["agree"].checked
    form.undo()
    assert not {field.name: field for field in form.document.additions.fields(0)}["agree"].checked


def test_typing_into_a_field_is_kept_when_saving(form):
    form.open_tab(worktabs.FILL)
    click(form, 100, 112)
    form.view.field.insertPlainText("ค้างไว้")
    assert form.save()
    with pymupdf.open(form.document.path) as saved:
        assert "ค้างไว้" in [widget.field_value for widget in saved[0].widgets()]


@pytest.mark.parametrize("action", ("a_check", "a_cross"))
def test_marks_are_put_with_one_click_each(five, action):  # noqa: F811
    getattr(five, action).trigger()
    click(five, 200, 300)
    click(five, 260, 300)
    assert len(five.document.signatures(0)) == 2 and not five.view.placement


def test_the_date_of_today(five):  # noqa: F811
    from PySide6.QtCore import QDate

    from pdfthai.dates import long_date
    five.a_date.trigger()
    click(five, 200, 300)
    five.view.commit()
    assert long_date(QDate.currentDate()) in texts(five)


def test_typing_anywhere(five):  # noqa: F811
    five.a_type.trigger()
    click(five, 200, 300)
    five.view.editor.insert_plain("นางสาวน้ำผึ้ง")
    five.typing_bar.done.click()
    assert "นางสาวน้ำผึ้ง" in texts(five) and five.a_type.isChecked()


# -- pages ---------------------------------------------------------------------


def order(window):
    return [window.document.doc[n].get_text().split()[-1:] for n in range(window.document.page_count)]


def choose(window, *numbers):
    grid = window.grid_page.grid
    for number in numbers:
        QTest.mouseClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=grid.visualItemRect(grid.item(number)).center())


def test_chosen_pages_are_turned_and_deleted(five):  # noqa: F811
    five.open_tab(worktabs.PAGES)
    grid = five.grid_page.grid
    assert grid.isVisible() and not five.grid_page.bar.isVisible()
    choose(five, 1, 3)
    assert grid.selected() == [1, 3] and five.grid_page.bar.isVisible()
    five.a_rotate.trigger()
    assert [five.document.geometry(n)[2] for n in range(5)] == [0, 90, 0, 90, 0] and grid.selected() == [1, 3]
    five.a_drop.trigger()
    assert order(five) == [["1"], ["3"], ["5"]]
    five.undo()
    assert five.document.page_count == 5 == grid.count()


def test_nothing_happens_to_pages_that_are_not_chosen(five):  # noqa: F811
    five.open_tab(worktabs.PAGES)
    five.a_rotate.trigger()
    assert not five.document.dirty and "คลิกเลือกหน้า" in five.statusBar().currentMessage()


def test_every_page_and_no_page(five):  # noqa: F811
    five.a_every_page.trigger()
    assert five.tab == worktabs.PAGES and five.grid_page.grid.selected() == [0, 1, 2, 3, 4]
    five.a_every_page.trigger()
    assert five.grid_page.grid.selected() == []


def test_a_blank_page_goes_after_the_chosen_one(five):  # noqa: F811
    five.open_tab(worktabs.PAGES)
    choose(five, 1)
    five.a_blank.trigger()
    assert order(five) == [["1"], ["2"], [], ["3"], ["4"], ["5"]] and five.grid_page.grid.selected() == [2]


def test_chosen_pages_become_a_file(five, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(tmp_path / "two.pdf"), ""))
    five.open_tab(worktabs.PAGES)
    choose(five, 0, 4)
    five.grid_page.bar.extract.click()
    with pymupdf.open(tmp_path / "two.pdf") as pdf:
        assert [page.get_text().split()[-1] for page in pdf] == ["1", "5"]


def test_a_double_click_opens_the_page(five):  # noqa: F811
    five.open_tab(worktabs.PAGES)
    grid = five.grid_page.grid
    choose(five, 3)
    QTest.mouseDClick(grid.viewport(), Qt.MouseButton.LeftButton, pos=grid.visualItemRect(grid.item(3)).center())
    QTest.qWait(30)
    assert five.tab != worktabs.PAGES and five.view.isVisible() and five.view.current() == 3


# -- the first screens ---------------------------------------------------------


def test_home_and_back_to_the_file(five):  # noqa: F811
    five.a_home.trigger()
    assert five.is_at_home() and not five.ribbon.isVisible() and five.home.back.isVisible()
    five.home.back.click()
    assert not five.is_at_home() and five.ribbon.isVisible() and five.document.page_count == 5


def test_favourites(five):  # noqa: F811
    path = settings.recent_files()[0][0]
    five.show_home(FAVORITES)
    settings.set_favorite(path, True)
    five.home.refresh()
    from pdfthai.filerows import FileRow
    assert [row.toolTip() for row in five.home.findChildren(FileRow) if row.isVisible()] == [path]
    settings.set_favorite(path, False)


def test_recent_files_are_not_remembered_when_not_wanted(five):  # noqa: F811
    settings.choose_to_remember_files(False)
    try:
        five.show_home(RECENT)
        assert not settings.recent_files()
    finally:
        settings.choose_to_remember_files(True)


def test_text_size_changes_the_window_at_once(five):  # noqa: F811
    five.show_home(SETTINGS)
    before = five.home.sidebar.width()
    five.home.textSizeWanted.emit(theme.NORMAL)
    QTest.qWait(50)
    try:
        assert five.home.place == SETTINGS and five.home.sidebar.width() != before and five.document
    finally:
        five.home.textSizeWanted.emit(theme.LARGE)
        QTest.qWait(50)


def test_all_signatures_are_deleted_only_after_a_yes(five, monkeypatch, qt):  # noqa: F811
    image = QImage(100, 40, QImage.Format.Format_ARGB32)
    image.fill(0xFF101040)
    savedsignatures.remember(image)
    page = five.home
    five.show_home(SETTINGS)
    from pdfthai.settingspage import SettingsPage
    [page] = [p for p in five.home.findChildren(SettingsPage) if p.isVisible()]
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.No)
    page.clear_signatures.click()
    assert len(savedsignatures.every_one()) == 1
    monkeypatch.setattr(QMessageBox, "question", lambda *_: QMessageBox.StandardButton.Yes)
    page.clear_signatures.click()
    assert not savedsignatures.every_one()


def test_a_card_opens_a_file_and_starts_its_tool(qt, win, five, monkeypatch, tmp_path):  # noqa: F811
    path = str(five.document.path)
    five.close_file(five.files.front)
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_: ([path], ""))
    monkeypatch.setattr(SignatureDialog, "exec", lambda dialog: 0)
    five.show_home(START)
    card = next(t for t in five.home.findChildren(ToolTile) if t.isVisible() and t.accessibleName() == "เซ็นชื่อ")
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    assert five.document and five.tab == worktabs.SIGN and not five.is_at_home()


def test_a_locked_file_opens_every_tab_without_changing_anything(five, tmp_path):  # noqa: F811
    with pymupdf.open(five.document.path) as pdf:
        pdf.save(tmp_path / "locked.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="x", permissions=pymupdf.PDF_PERM_PRINT)
    five.load(str(tmp_path / "locked.pdf"))
    for key in worktabs.TITLES:
        five.open_tab(key)
        QTest.qWait(5)
        if key != worktabs.PAGES:
            click(five, 200, 300)
    assert not five.document.dirty and not five.a_image.isEnabled()


def test_thai_words_wrap_without_help_from_the_system(qt):  # noqa: F811
    """Windows and macOS don't tell Qt where Thai words end, so the program marks the places itself."""
    from pdfthai.parts import Paragraph
    from pdfthai.thai import with_places_to_wrap
    words = "รวมหลายไฟล์เป็นไฟล์เดียว (PDF) 1.50 บาท"
    marked = with_places_to_wrap(words)
    assert marked.replace("\u200b", "") == words
    assert "หลาย\u200bไฟล์" in marked and "(PDF)" in marked
    assert Paragraph(words).text() == words


def test_the_name_is_shown_whole(win):  # noqa: F811
    """An ampersand means something else in rich text and in menus, so it could get lost."""
    from PySide6.QtGui import QTextDocumentFragment
    from pdfthai import NAME
    brand = QTextDocumentFragment.fromHtml(win.home.sidebar._brand.text()).toPlainText()
    assert brand == NAME
    assert NAME in win.windowTitle() and win.title_row.name.text().endswith(NAME)
    root = Path(__file__).parent.parent
    assert (root / "README.md").read_text("utf-8").startswith(f"# {NAME}")
    assert (root / "LICENSES.txt").read_text("utf-8").startswith(NAME)


def test_short_file_names_are_whole_on_their_tabs(five, tmp_path):  # noqa: F811
    """There was room for the names, but each lost its end."""
    from PySide6.QtWidgets import QStyle, QStyleOptionTab
    for name in ("สัญญาเช่าบ้าน.pdf", "ใบเสนอราคา.pdf"):
        five.document.save(str(tmp_path / name))
        five.load(str(tmp_path / name))
    tabs = five.tabs
    for place in range(tabs.count()):
        option = QStyleOptionTab()
        tabs.initStyleOption(option, place)
        room = tabs.style().subElementRect(QStyle.SubElement.SE_TabBarTabText, option, tabs).width()
        assert tabs.fontMetrics().horizontalAdvance(tabs.tabText(place)) <= room


def test_the_row_of_tools_keeps_its_width(five):  # noqa: F811
    five.resize(1280, 860)
    widths = set()
    for tab in ("edit", "view", "edit", "view", "edit"):
        five.open_tab(tab)
        if tab == "edit":
            widths.add(five.ribbon._pages["edit"].needed_width())
    assert len(widths) == 1


def test_the_main_button_has_room_for_its_words(five):  # noqa: F811
    from pdfthai.tools.files import SplitDialog
    dialog = SplitDialog(five, 5)
    dialog.show()
    assert dialog.go.font().weight() >= 600
    assert dialog.go.fontMetrics().horizontalAdvance(dialog.go.text()) + 20 < dialog.go.width()
    dialog.close()


def turned_page_with_link(turned):
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((60, 80), "Some words here", fontsize=20)
    page.insert_link({"kind": pymupdf.LINK_URI, "uri": "https://example.com/", "from": pymupdf.Rect(60, 60, 240, 90)})
    page.set_rotation(turned)
    return pdf.tobytes()


@pytest.mark.parametrize("turned", (0, 90, 180, 270))
def test_links_on_turned_pages_stay_in_place_when_text_is_edited(win, tmp_path, turned):  # noqa: F811
    from pdfthai import pagelinks
    (tmp_path / "a.pdf").write_bytes(turned_page_with_link(turned))
    win.load(str(tmp_path / "a.pdf"))
    document = win.document
    assert document.links(0)[0][0] == pytest.approx((60, 60, 240, 90), abs=0.1)
    document.delete_text(0, document.text_items(0)[0])
    assert [link[0] for link in document.links(0)] == [pytest.approx((60, 60, 240, 90), abs=0.1)]
    document.additions.remove_link(0, document.links(0)[0][0])
    assert not document.links(0) and not pagelinks.read(document.doc[0])


def test_undo_while_a_field_is_open(form):
    """The typing goes first, then what was filled in before."""
    form.open_tab(worktabs.FILL)
    fields = [field for field in form.document.additions.fields(0) if field.kind.name == "TEXT"]
    form.document.additions.fill(0, fields[0], "one")
    form.view.show_document(form.document, True)
    value = lambda: next(f.value for f in form.document.additions.fields(0) if f.name == fields[0].name)  # noqa: E731
    form.view.open_field(form.view.pages[0], fields[1])
    form.view.field.insertPlainText("two")
    assert form.a_undo.isEnabled() and not form.a_redo.isEnabled()
    form.undo()
    assert form.view.field and value() == "one"
    form.undo()
    assert not form.view.field and value() == fields[0].value


@pytest.mark.parametrize("cropped", (False, True))
@pytest.mark.parametrize("turned", (0, 90, 180, 270))
def test_links_between_turned_pages_lead_to_the_same_spot_in_a_new_file(win, tmp_path, turned, cropped):  # noqa: F811
    pdf = pymupdf.open()
    pages = [pdf.new_page(), pdf.new_page()]
    pdf[0].insert_link({"kind": pymupdf.LINK_GOTO, "page": 1, "to": pymupdf.Point(50, 300), "from": pymupdf.Rect(60, 60, 240, 90)})
    for number in range(len(pages)):
        if cropped:
            pdf[number].set_cropbox(pymupdf.Rect(40, 70, 500, 700))
        pdf[number].set_rotation(turned)
    pdf.save(tmp_path / "a.pdf")
    win.load(str(tmp_path / "a.pdf"))
    win.document.extract_pages([0, 1], tmp_path / "b.pdf")

    def target(path):
        with pymupdf.open(path) as file:
            [link] = file[0].get_links()
            return tuple(link["to"])
    assert target(tmp_path / "b.pdf") == pytest.approx(target(tmp_path / "a.pdf"), abs=0.5)


def test_a_maximised_window_is_maximised_after_full_screen(five):  # noqa: F811
    five.showMaximized()
    five.a_full.trigger()
    assert five.isFullScreen()
    five.a_full.trigger()
    assert five.isMaximized() and not five.isFullScreen()
    five.showNormal()
