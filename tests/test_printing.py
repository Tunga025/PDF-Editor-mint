"""How pages go on paper, in which order the sheets come out, and the print window."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pymupdf
import pytest
from PySide6.QtGui import QImage, QPainter, QPageSize
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest

from pdfthai import app as ui
from pdfthai import printing
from pdfthai.document import Document
from pdfthai.fonts import Catalogue
from pdfthai.printing import window as print_window
from pdfthai.printing.device import Device
from pdfthai.printing.layout import CM, Booklet, Direction, Fit, OnePage, Paper, Poster, SeveralPages
from pdfthai.printing.options import LONG, NONE, SHORT, size_text
from pdfthai.printing.pictures import PagePictures, SidePainter
from pdfthai.printing.plan import Plan
from test_ui import close_unasked, qt  # noqa: F401

A4 = Paper(595, 842, 12, 14)
TALL, WIDE = (595, 842), (842, 595)


def print_job(printer, document, pages, layout=None, **choices):
    pictures = PagePictures(document)
    plan = Plan(layout or OnePage(Device.paper_in(printer)), pages, pictures.sizes)
    return printing.PrintJob(printer, pictures, plan, **choices)


def pages_of(sides):
    """The page numbers on each side, from 1, as a person counts."""
    return [[place.page + 1 for place in side.places] for side in sides]


def plan(layout, count, **choices):
    return Plan(layout, range(count), [TALL] * count, **choices)


# -- layouts ---------------------------------------------------------------

def test_paper_lies_or_stands():
    lying = A4.facing(wide=True)
    assert (lying.width, lying.height, lying.edge_x, lying.edge_y, lying.turned) == (842, 595, 14, 12, True)
    assert lying.facing(wide=False) == A4 and A4.facing(wide=False) is A4


@pytest.mark.parametrize("fit, size, scale", [
    (Fit.FILL, (300, 300), 571 / 300), (Fit.FILL, (1190, 1684), 571 / 1190), (Fit.SHRINK, (300, 300), 1),
    (Fit.SHRINK, (595.3, 841.9), 1), (Fit.SHRINK, (1190, 1684), 571 / 1190), (Fit.ACTUAL, (1190, 1684), 1), (Fit.OWN, TALL, 0.5)])
def test_size_of_one_page(fit, size, scale):
    side, = OnePage(A4, fit=fit, percent=50).sides([0], [size])
    place, = side.places
    assert place.scale == pytest.approx(scale)
    assert place.x + size[0] * scale / 2 == pytest.approx(side.paper.width / 2)
    assert place.y + size[1] * scale / 2 == pytest.approx(side.paper.height / 2)
    assert place.area == side.paper.printable


def test_paper_follows_each_page_or_the_person():
    sizes = [TALL, WIDE]
    assert [s.paper.wide for s in OnePage(A4).sides([0, 1], sizes)] == [False, True]
    assert [s.paper.wide for s in OnePage(A4, Direction.TALL).sides([0, 1], sizes)] == [False, False]
    assert [s.paper.wide for s in OnePage(A4, Direction.WIDE).sides([0, 1], sizes)] == [True, True]


@pytest.mark.parametrize("count, direction, columns, rows", [
    (2, Direction.AUTO, 2, 1), (4, Direction.AUTO, 2, 2), (6, Direction.AUTO, 3, 2), (9, Direction.AUTO, 3, 3),
    (2, Direction.TALL, 1, 2), (6, Direction.TALL, 2, 3), (4, Direction.WIDE, 2, 2), (9, Direction.WIDE, 3, 3)])
def test_several_pages_on_a_side(count, direction, columns, rows):
    first, second = SeveralPages(A4, direction, count).sides(range(count + 1), [TALL] * (count + 1))
    assert [p.page for p in first.places] == list(range(count)) and [p.page for p in second.places] == [count]
    middles = [(p.area.x + p.area.width / 2, p.area.y + p.area.height / 2) for p in first.places]
    assert len({round(x) for x, _ in middles}) == columns and len({round(y) for _, y in middles}) == rows
    assert middles == sorted(middles, key=lambda m: (round(m[1]), m[0]))
    inside = first.paper.printable
    assert all(p.area.x >= inside.x and p.area.x + p.area.width <= inside.x + inside.width for p in first.places)


def test_booklet():
    assert pages_of(plan(Booklet(A4), 8).sides()) == [[8, 1], [2, 7], [6, 3], [4, 5]]
    assert pages_of(plan(Booklet(A4, bound_right=True), 8).sides()) == [[1, 8], [7, 2], [3, 6], [5, 4]]
    assert pages_of(plan(Booklet(A4), 5).sides()) == [[1], [2], [3], [4, 5]]
    assert pages_of(plan(Booklet(A4), 1).sides()) == [[1], []]
    first = plan(Booklet(A4), 5).sides()[0]
    assert first.paper.wide and first.places[0].area.x > first.paper.width / 2   # page 1 is at the right of the fold


@pytest.mark.parametrize("across", Poster.CHOICES)
@pytest.mark.parametrize("glue", (True, False))
def test_the_sheets_of_a_poster_make_one_picture(across, glue):
    sides = Poster(A4, across=across, glue_edge=glue).sides([0], [TALL])
    assert len(sides) == across ** 2 and len({s.places[0].scale for s in sides}) == 1
    first, second = sides[0].places[0], sides[1].places[0]
    assert first.x - second.x == pytest.approx(first.area.width - (CM if glue else 0))
    last = sides[-1].places[0]
    assert last.x + TALL[0] * last.scale <= last.area.x + last.area.width + 0.01
    assert last.y + TALL[1] * last.scale <= last.area.y + last.area.height + 0.01
    assert first.scale > across * 0.85


# -- the order of the sheets -------------------------------------------------

def test_both_sides_and_sets():
    layout = OnePage(A4)
    assert pages_of(plan(layout, 3, both_sides=True).sides()) == [[1], [2], [3]]
    assert plan(layout, 3, both_sides=True).sheet_count == 2
    assert pages_of(plan(layout, 3, both_sides=True).sides(2)) == [[1], [2], [3], [], [1], [2], [3]]
    assert pages_of(plan(layout, 3, both_sides=True).sides(2, set_by_set=False)) == [[1], [2], [1], [2], [3], [], [3]]
    assert pages_of(plan(layout, 2).sides(2, set_by_set=False)) == [[1], [1], [2], [2]]


def test_last_page_first_turns_the_pile_not_the_sheets():
    assert pages_of(plan(OnePage(A4), 3, both_sides=True, last_first=True).sides()) == [[3], [], [1], [2]]
    assert pages_of(plan(Booklet(A4), 8, both_sides=True, last_first=True).sides()) == [[6, 3], [4, 5], [8, 1], [2, 7]]
    assert pages_of(plan(SeveralPages(A4, count=2), 4, last_first=True).sides()) == [[3, 4], [1, 2]]
    assert pages_of(plan(OnePage(A4), 3, last_first=True).sides()) == [[3], [2], [1]]


def test_views():
    both = plan(OnePage(A4), 3, both_sides=True).views()
    assert [(v.sheet, v.back) for v in both] == [(1, False), (1, True), (2, False)]
    poster = plan(Poster(A4), 2, both_sides=True, last_first=True)
    assert not poster.both_sides and poster.sheet_count == 8
    views = poster.views()
    assert [v.sides[0].places[0].page for v in views] == [1, 0]
    straight = plan(Poster(A4), 2).views()
    assert views[0].sides == straight[1].sides


# -- pictures and the printer --------------------------------------------------

@pytest.fixture
def document(qt):  # noqa: F811
    """Four pages: tall, wide, turned, and tall. Each has a dark block at its upper left as people see it."""
    pdf = pymupdf.open()
    for size, turn in ((TALL, 0), (WIDE, 0), (TALL, 90), (TALL, 180)):
        page = pdf.new_page(width=size[0], height=size[1])
        page.set_rotation(turn)
        block = pymupdf.Rect(40, 40, 140, 100) * page.derotation_matrix
        page.draw_rect(block.normalize(), fill=(0.8, 0, 0), color=None)
    made = Document(Catalogue())
    made.doc = pymupdf.open("pdf", pdf.tobytes())
    return made


def pdf_printer(path):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    printer.setOutputFileName(str(path))
    return printer


def lying(*pages):
    """Which sheets lie, when these pages lie. On macOS the paper stays as it is and the page turns on it."""
    return [page and printing.job.SYSTEM.turns_paper_while_printing for page in pages]


def dark_corner(page):
    """Where the block is: 0 to 1 across and down."""
    pix = page.get_pixmap(dpi=36)
    spots = [(x / pix.width, y / pix.height) for y in range(pix.height) for x in range(pix.width) if pix.pixel(x, y)[1] < 90]
    return min(x for x, _ in spots), min(y for _, y in spots)


def test_every_page_is_printed_upright(document, tmp_path):
    print_job(pdf_printer(tmp_path / "out.pdf"), document, range(4)).run()
    out = pymupdf.open(tmp_path / "out.pdf")
    assert [p.rect.width > p.rect.height for p in out] == lying(False, True, True, False)
    for page in out:
        x, y = dark_corner(page)
        if page.number in (1, 2) and page.rect.width < page.rect.height:  # turned clockwise on the paper
            assert x > 0.7 and y < 0.1
            continue
        assert x == pytest.approx(40 / page.rect.width, abs=0.03) and y == pytest.approx(40 / page.rect.height, abs=0.03)


def test_paper_can_stay_as_it_is(document, tmp_path, monkeypatch):
    monkeypatch.setattr(printing.job.SYSTEM, "turns_paper_while_printing", False, raising=False)
    print_job(pdf_printer(tmp_path / "out.pdf"), document, range(4)).run()
    out = pymupdf.open(tmp_path / "out.pdf")
    assert [p.rect.width > p.rect.height for p in out] == [False] * 4
    x, y = dark_corner(out[1])       # the wide page is turned clockwise on the paper
    assert x > 0.7 and y < 0.1


@pytest.mark.parametrize("kind", (SeveralPages, Booklet, Poster))
def test_other_layouts_reach_the_paper(document, tmp_path, kind):
    printer = pdf_printer(tmp_path / "out.pdf")
    job = print_job(printer, document, range(4), kind(Device.paper_in(printer)))
    job.run()
    out = pymupdf.open(tmp_path / "out.pdf")
    assert out.page_count == job.side_count == {SeveralPages: 1, Booklet: 2, Poster: 16}[kind]
    assert dark_corner(out[0])


def test_sets_gray_and_stopping(document, tmp_path):
    job = print_job(pdf_printer(tmp_path / "a.pdf"), document, [0, 1], sets=2, gray=True)
    job.run()
    out = pymupdf.open(tmp_path / "a.pdf")
    assert [p.rect.width > p.rect.height for p in out] == lying(False, True, False, True)
    assert out[0].get_pixmap(dpi=36).is_unicolor is False
    assert all(len(set(p[:3])) == 1 for p in out[0].get_pixmap(dpi=36).color_count(colors=True))
    done = []
    print_job(pdf_printer(tmp_path / "b.pdf"), document, range(4)).run(lambda n: done.append(n) or n < 2)
    assert done == [1, 2]


def drawn(document, layout, dots=1.0, **look):
    pictures = PagePictures(document)
    side = Plan(layout, [0], pictures.sizes).sides()[0]
    image = QImage(round(side.paper.width * dots), round(side.paper.height * dots), QImage.Format.Format_RGB888)
    image.fill(0xFFFFFFFF)
    painter = QPainter(image)
    painter.scale(dots, dots)
    SidePainter(pictures, dots, **look).draw(painter, side)
    painter.end()
    return image


def test_highlights_are_left_out_but_signatures_stay(document):
    ink = QImage(60, 30, QImage.Format.Format_ARGB32)
    ink.fill(0xFF0000FF)
    from PySide6.QtCore import QBuffer
    buffer = QBuffer()
    buffer.open(QBuffer.OpenModeFlag.WriteOnly)
    ink.save(buffer, "PNG")
    document.add_highlight({0: [(100, 300, 300, 330)]}, (1, 0.9, 0.2))
    with document._flat(0) as page:
        from pdfthai import signatures
        signatures.put(page, (100, 500, 220, 560), bytes(buffer.data()), 0)
    before, dirty = document.doc.tobytes(), document.dirty
    layout = OnePage(Paper(*TALL), fit=Fit.ACTUAL)
    with_marks, without = drawn(document, layout), drawn(document, layout, highlights=False)
    assert with_marks.pixelColor(200, 315).blue() < 150 and without.pixelColor(200, 315).name() == "#ffffff"
    for image in (with_marks, without):
        assert image.pixelColor(160, 530).name() == "#0000ff"
    assert document.dirty == dirty and len(document.doc.tobytes()) == len(before)
    assert drawn(document, layout).pixelColor(200, 315).blue() < 150


def test_only_the_part_on_the_paper_is_drawn(document, monkeypatch):
    sizes, draw = [], document.render
    monkeypatch.setattr(document, "render", lambda *a, **k: sizes.append(draw(*a, **k)) or sizes[-1])
    drawn(document, OnePage(Paper(*TALL), fit=Fit.OWN, percent=400), dots=2)
    drawn(document, Poster(Paper(*TALL), across=3), dots=2)
    assert all(w <= TALL[0] * 2 + 3 and h <= TALL[1] * 2 + 3 for w, h, *_ in sizes)


# -- the window ------------------------------------------------------------------

class FakeInfo:
    """A printer that can do only what a test says."""

    def __init__(self, sides=(), colors=(), sizes=(), usual=QPrinter.DuplexMode.DuplexNone):
        self.answers = {"supportedDuplexModes": list(sides), "supportedColorModes": list(colors),
                        "supportedPageSizes": [QPageSize(s) for s in sizes], "defaultDuplexMode": usual,
                        "defaultPageSize": QPageSize(QPageSize.PageSizeId.A4)}

    def __getattr__(self, name):
        return lambda: self.answers[name]


@pytest.fixture
def printers(monkeypatch):
    known = {"all": FakeInfo()}

    class Lookup:
        printerInfo = staticmethod(known.get)
    monkeypatch.setattr(printing.device, "QPrinterInfo", Lookup)
    monkeypatch.setattr(Device, "printer", lambda self, size=None, driver=None: plain_printer(size))
    monkeypatch.setattr(print_window, "printer_names", lambda: list(known))
    monkeypatch.setattr(print_window, "default_printer_name", lambda: "all")
    return known


def plain_printer(size):
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    if size:
        printer.setPageSize(size)
    return printer


@pytest.fixture
def dialog(document, printers):
    window = printing.PrintDialog(None, document, 1, [], "งาน.pdf")
    yield window
    window.close()


def way(dialog, kind):
    number = next(n for n, each in enumerate(dialog.ways.ways) if each.kind is kind)
    dialog.ways.buttons[number].click()
    return dialog.ways.ways[number]


def test_choosing_pages(dialog):
    assert dialog.pages.pages() == [0, 1, 2, 3]
    dialog.pages.scope.this.setChecked(True)
    assert dialog.pages.pages() == [1] and "1 หน้า 1 ชุด" in dialog.summary.text()
    QTest.keyClicks(dialog.pages.scope.ranges, "2-4")
    assert dialog.pages.pages() == [1, 2, 3]
    dialog.pages.subset.setCurrentIndex(1)     # odd is about the number of the page, not its place in the list
    assert dialog.pages.pages() == [2]
    dialog.pages.scope.ranges.setText("")
    QTest.keyClicks(dialog.pages.scope.ranges, "2")
    assert "ไม่มีหน้าคี่" in dialog.summary.text() and not dialog.go.isEnabled() and dialog.summary.property("wrong")
    QTest.keyClicks(dialog.pages.scope.ranges, "0")
    assert "เลขหน้าไม่ถูกต้อง" in dialog.summary.text()
    dialog.pages.scope.every.setChecked(True)
    dialog.pages.subset.setCurrentIndex(2)
    assert dialog.pages.pages() == [1, 3] and dialog.go.isEnabled()


def test_summary_counts_sheets(dialog):
    dialog.printing.sets.setValue(3)
    assert dialog.printing.set_by_set.isEnabled()
    assert "4 หน้า 3 ชุด ใช้กระดาษ A4 จำนวน 12 แผ่น" in dialog.summary.text()
    dialog.paper.both.click()
    assert "จำนวน 6 แผ่น" in dialog.summary.text()
    way(dialog, Poster)
    assert "จำนวน 48 แผ่น" in dialog.summary.text()
    way(dialog, SeveralPages)
    assert "จำนวน 3 แผ่น" in dialog.summary.text()


def test_booklet_and_poster_decide_the_paper_and_give_it_back(dialog):
    paper = dialog.paper
    paper.both.click()
    paper.long.click()
    paper.direction.setCurrentIndex(2)
    paper.direction.activated.emit(2)
    way(dialog, Booklet)
    assert paper.duplex == SHORT and not paper.both.isEnabled() and not paper.short.isEnabled() and not paper.direction.isEnabled()
    way(dialog, Poster)
    assert paper.duplex == NONE and not paper.both.isEnabled()
    way(dialog, OnePage)
    assert paper.duplex == LONG and paper.direction.currentData() is Direction.WIDE and paper.long.isEnabled()


def test_a_simple_printer(document, printers):
    none, long = QPrinter.DuplexMode.DuplexNone, QPrinter.DuplexMode.DuplexLongSide
    ids = QPageSize.PageSizeId
    printers["simple"] = FakeInfo([none], [QPrinter.ColorMode.GrayScale], [ids.A5, ids.A4])
    printers["office"] = FakeInfo([none, long], [QPrinter.ColorMode.Color], [ids.B5, ids.A3, ids.A4], long)
    dialog = printing.PrintDialog(None, document, 0, [])
    dialog.printing.color.setCurrentIndex(1)
    dialog.paper.both.click()
    dialog.printing.names.setCurrentText("simple")
    assert not dialog.paper.both.isEnabled() and dialog.paper.duplex == NONE and "สองด้านเองไม่ได้" in dialog.paper.both.toolTip()
    assert dialog.printing.color.currentIndex() == 0
    assert [size.id() for size in dialog.device.sizes] == [ids.A4, ids.A5]
    booklet = way(dialog, Booklet)
    assert "คนละแผ่น" in booklet.about.text() and "จำนวน 2 แผ่น" in dialog.summary.text()
    way(dialog, OnePage)
    dialog.printing.names.setCurrentText("office")
    assert dialog.paper.duplex == LONG and dialog.device.sizes[0].id() == ids.A4


def test_looking_at_every_sheet(dialog):
    preview = dialog.preview
    assert preview.where.text() == "แผ่นที่ 1 จาก 4" and not preview.back.isEnabled()
    preview.next.click()
    assert preview.where.text() == "แผ่นที่ 2 จาก 4"
    dialog.paper.both.click()
    assert preview.where.text() == "แผ่นที่ 1 จาก 2 (ด้านหน้า)"
    preview.next.click()
    assert preview.where.text() == "แผ่นที่ 1 จาก 2 (ด้านหลัง)"
    way(dialog, Poster)
    assert preview.where.text() == "หน้า 1 แบ่งพิมพ์ 4 แผ่น"
    assert not dialog.preview.size_note.text()
    dialog.pages.scope.some.setChecked(True)
    assert not preview.where.text() and not preview.next.isEnabled()
    dialog.show()
    preview.paper.draw_now()


def test_typing_a_size_chooses_it(dialog):
    one = dialog.ways.way
    one.percent.setValue(50)
    assert one.fits[Fit.OWN].isChecked() and dialog.preview.size_note.text() == "พิมพ์ขนาด 50%"


def test_the_window_gives_a_job(dialog, tmp_path):
    way(dialog, SeveralPages)
    dialog.printing.color.setCurrentIndex(2)
    dialog.pages.highlights.setChecked(False)
    dialog.go.click()
    job = dialog.job
    assert job.gray and not job.highlights and job.page_count == 4 and job.side_count == 1
    job.printer.setOutputFileName(str(tmp_path / "out.pdf"))
    job.run()
    assert pymupdf.open(tmp_path / "out.pdf").page_count == 1


def test_settings_of_the_driver_are_shown_and_used(document, printers, monkeypatch):
    seen = []

    class Driver:
        def ask(self, window, name, settings=None):
            seen.append((name, settings))
            return b"chosen" if len(seen) < 2 else None

    def configured(self, size=None, driver=None):
        printer = plain_printer(size)
        if driver and self.settings and not size:
            printer.setPageSize(QPageSize(QPageSize.PageSizeId.A5))
        return printer
    monkeypatch.setattr(Device, "printer", configured)
    monkeypatch.setattr(print_window.SYSTEM, "printer_settings", Driver, raising=False)
    dialog = printing.PrintDialog(None, document, 0, [])
    assert dialog.printing.settings.text() == "ตั้งค่าเครื่องพิมพ์…"
    dialog.printing.settings.click()
    assert dialog.device.settings == b"chosen" and dialog.paper.paper_size.id() == QPageSize.PageSizeId.A5
    dialog.printing.settings.click()   # cancelled this time
    assert seen == [("all", None), ("all", b"chosen")] and dialog.device.settings == b"chosen"


def test_names_of_sizes():
    assert size_text(QPageSize(QPageSize.PageSizeId.A4)) == "A4 (21 × 29.7 ซม.)"
    assert size_text(QPageSize(QPageSize.PageSizeId.Letter)).startswith("Letter (21.6 × 27.9")


def test_the_main_window_prints(qt, document, printers, tmp_path, monkeypatch):  # noqa: F811
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    window._use(document)
    monkeypatch.setattr(printing, "printer_names", lambda: ["all"])

    def press_print(dialog):
        dialog.go.click()
        dialog.job.printer.setOutputFileName(str(tmp_path / "out.pdf"))
        return dialog.result()
    monkeypatch.setattr(printing.PrintDialog, "exec", press_print)
    window.a_print.trigger()
    assert pymupdf.open(tmp_path / "out.pdf").page_count == 4
    assert "4 หน้า" in window.statusBar().currentMessage()
    close_unasked(window)
