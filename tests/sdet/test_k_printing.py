"""TC-224..245: the print window of 1.2.6. Everything is chosen in the window and read back from the printed paper."""
import time

import numpy as np
import pymupdf
import pypdfium2
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QPageSize
from PySide6.QtPrintSupport import QPrinter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractButton, QComboBox, QDialog, QLabel, QToolButton

import print_oracle as oracle
from kit import case, item, pump
from pdfthai import printing
from pdfthai.document import Document
from pdfthai.printing import window as print_window
from pdfthai.printing.device import Device
from pdfthai.printing.layout import Paper
from pdfthai.writer import Run
from test_h_language_and_size import THAI, all_words, switch, thai_again  # noqa: F401
from test_i_marks_and_updates import BOX, YELLOW, ink, tinted

PLACES, ORDER, WINDOW, SAFE = "วางหน้าลงบนกระดาษ", "ลำดับและจำนวนแผ่น", "หน้าต่างสั่งพิมพ์", "พิมพ์จริงและข้อผิดพลาด"
TALL, WIDE, EDGE = (595, 842), (842, 595), 14
ONE, SEVERAL, BOOKLET, POSTER = range(4)


class Info:
    """A printer with everything, or without some of it."""
    def __init__(self, color=True, both=True):
        self._color, self._both = color, both

    def supportedColorModes(self):
        return [QPrinter.ColorMode.GrayScale] + [QPrinter.ColorMode.Color] * self._color

    def supportedDuplexModes(self):
        mode = QPrinter.DuplexMode
        return [mode.DuplexNone] + [mode.DuplexLongSide, mode.DuplexShortSide] * self._both

    def defaultDuplexMode(self):
        return QPrinter.DuplexMode.DuplexNone

    def supportedPageSizes(self):
        size = QPageSize.PageSizeId
        return [QPageSize(s) for s in (size.Letter, size.A5, size.A4, size.A3)]

    def defaultPageSize(self):
        return QPageSize(QPageSize.PageSizeId.A4)


@pytest.fixture
def desk(win, tmp_path, monkeypatch):
    """desk(sizes, setup) prints through the window and answers the path of the paper that came out."""
    known, out = {"Good": Info(), "Plain": Info(False, False)}, tmp_path / "paper.pdf"
    monkeypatch.setattr(printing.device, "QPrinterInfo", type("Lookup", (), {
        "printerInfo": staticmethod(known.get), "availablePrinterNames": staticmethod(lambda: list(known)),
        "defaultPrinterName": staticmethod(lambda: "Good")}))
    monkeypatch.setattr(print_window, "printer_names", lambda: list(known))
    monkeypatch.setattr(print_window, "default_printer_name", lambda: "Good")

    def printer(self, size=None, driver=None):
        p = QPrinter(QPrinter.PrinterMode.HighResolution)
        p.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        p.setOutputFileName(str(out))
        if size:
            p.setPageSize(size)
        return p
    monkeypatch.setattr(Device, "printer", printer)
    plain = Device.paper_in
    monkeypatch.setattr(Device, "paper_in", staticmethod(lambda p: Paper(plain(p).width, plain(p).height, EDGE, EDGE)))

    class Desk:
        path = out
        dialog = None

        def load(self, sizes, rotations=()):
            win.load(oracle.document(tmp_path / "doc.pdf", sizes, rotations))
            pump()

        def show(self, work):
            """Open the window with the program's own print button, and leave it with whatever work presses."""
            wrong = []

            def run(dialog):
                self.dialog = dialog
                dialog.show()
                pump()
                try:
                    work(dialog)
                except BaseException as error:   # Qt would swallow it
                    wrong.append(error)
                    dialog.reject()
                dialog.hide()
                return dialog.result()
            monkeypatch.setattr(printing.PrintDialog, "exec", run)
            win.a_print.trigger()
            pump()
            if wrong:
                raise wrong[0]

        def print(self, work=lambda d: None):
            out.unlink(missing_ok=True)

            def press(dialog):
                work(dialog)
                pump(60)
                assert dialog.go.isEnabled(), dialog.summary.text()
                self.summary, self.previewed = dialog.summary.text(), self.preview_numbers(dialog)
                dialog.go.click()
            self.show(press)
            return out

        @staticmethod
        def preview_numbers(dialog):
            """The page numbers on every view of the preview."""
            found, view = [], dialog.preview
            while True:
                view.paper.draw_now()
                shot = view.paper.grab().toImage()
                shot = shot.convertToFormat(shot.Format.Format_RGB888)
                picture = Image.frombytes("RGB", (shot.width(), shot.height()), bytes(shot.constBits()), "raw", "RGB", shot.bytesPerLine())
                found.append(sorted(p.number for p in oracle.read(picture)))
                if not view.next.isEnabled():
                    return found
                view.next.click()
    return Desk()


def choose(dialog, way):
    dialog.ways.buttons[way].click()
    return dialog.ways.ways[way]


def pick(box: QComboBox, value):
    box.setCurrentIndex(box.findData(value))
    box.activated.emit(box.currentIndex())


def write(dialog, ranges):
    dialog.pages.scope.ranges.clear()
    QTest.keyClicks(dialog.pages.scope.ranges, ranges)


def tidy(sides):
    return [tuple(row) for row in sides]


# -- how pages lie on the paper --------------------------------------------------

@case(224, PLACES, "พิมพ์ทีละหน้า ทั้งสี่ขนาด กับหน้าเล็ก หน้า A4 แนวนอน และหน้า A3", "ขนาดบนกระดาษถูกต้อง อยู่กลางกระดาษ และแนวกระดาษตามหน้า")
def test_sizes(desk):
    sizes = [(300, 400), WIDE, (842, 1191)]
    desk.load(sizes)
    free = [(595 - 2 * EDGE, 842 - 2 * EDGE), (842 - 2 * EDGE, 595 - 2 * EDGE), (595 - 2 * EDGE, 842 - 2 * EDGE)]
    fill = [min(f[0] / s[0], f[1] / s[1]) for f, s in zip(free, sizes)]
    for number, wanted in enumerate((fill, [1, 1, fill[2]], [1, 1, None], [.5, .5, .5])):
        def work(d):
            list(d.ways.way.fits.values())[number].click()
            if number == 3:
                d.ways.way.percent.setValue(50)
        for (width, height, places), size, scale in zip(oracle.paper(desk.print(work)), sizes, wanted):
            assert (width > height) == (size[0] > size[1])
            if scale is None or scale == 1 and size == WIDE:
                continue   # the frame of the page is cut off at the edge of the paper
            [place] = places
            assert place.box[2] - place.box[0] == pytest.approx(size[0] * scale, abs=8 * scale + 1.5), number
            assert (place.box[0] + place.box[2]) / 2 == pytest.approx(width / 2, abs=1)
            assert (place.box[1] + place.box[3]) / 2 == pytest.approx(height / 2, abs=1)


@pytest.mark.parametrize("count", oracle.SEVERAL)
@case(225, PLACES, "พิมพ์ 2, 4, 6 และ 9 หน้าในแผ่นเดียว บนกระดาษแนวตั้งและแนวนอน", "เรียงซ้ายไปขวาแล้วลงล่าง ไม่ทับกัน ไม่หลุดขอบ")
def test_several(desk, count):
    desk.load([TALL, WIDE, TALL, TALL, (300, 300), TALL, TALL, WIDE, TALL, TALL, TALL])
    for direction, lying in (("tall", False), ("wide", True)):
        def work(d):
            pick(choose(d, SEVERAL).count, count)
            d.paper.direction.setCurrentIndex(1 + lying)
            d.paper.direction.activated.emit(1 + lying)
        columns, rows = oracle.SEVERAL[count][lying]
        paper, printed = oracle.paper(desk.print(work)), []
        for width, height, places in paper:
            assert (width > height) == lying
            cells = {}
            for p in places:
                spot = int((p.box[1] + p.box[3]) / 2 / (height / rows)) * columns + int((p.box[0] + p.box[2]) / 2 / (width / columns))
                cells[spot] = p.number
                assert p.box[0] >= EDGE - 1 and p.box[1] >= EDGE - 1 and p.box[2] <= width - EDGE + 1 and p.box[3] <= height - EDGE + 1
            assert sorted(cells) == list(range(len(places)))
            printed += [cells[spot] for spot in sorted(cells)]
        assert printed == list(range(1, 12)), direction


@pytest.mark.parametrize("pages, bound", oracle.BOOKLET)
@case(226, PLACES, "พับเป็นเล่ม 8, 5, 4 และ 1 หน้า เข้าเล่มซ้ายและขวา", "ลำดับหน้าบนแต่ละด้านถูกต้อง หน้าว่างอยู่ท้ายเล่ม")
def test_booklet(desk, pages, bound):
    desk.load([TALL] * pages)
    desk.print(lambda d: getattr(choose(d, BOOKLET), bound).click())
    assert tidy(oracle.numbers(desk.path)) == oracle.BOOKLET[pages, bound]


@pytest.mark.parametrize("bound", ("left", "right"))
@case(227, PLACES, "จำลองการพับและเย็บเล่ม 13 หน้าที่พิมพ์ออกมา แล้วเปิดอ่านทีละหน้า", "อ่านได้ 1 ถึง 13 ตามลำดับ และหน้าหลังตรงกับหน้าหน้า")
def test_folded(desk, bound):
    desk.load([TALL] * 13)
    desk.print(lambda d: getattr(choose(d, BOOKLET), bound).click())
    halves = []
    for width, _, places in oracle.paper(desk.path):
        half = {p.box[0] > width / 2 - 5: p.number for p in places}
        halves.append((half.get(False), half.get(True)))
    first, last = [], []
    for front, back in zip(halves[::2], halves[1::2]):   # the outermost sheet first, turned over on its short edge
        near, far = (1, 0) if bound == "left" else (0, 1)
        first += [front[near], back[far]]
        last = [back[near], front[far]] + last
    assert [n for n in first + last if n] == list(range(1, 14)) and first[0] == 1


@pytest.mark.parametrize("across, glue, size", [(2, True, TALL), (2, False, WIDE), (3, True, WIDE), (3, False, TALL)])
@case(228, PLACES, "พิมพ์โปสเตอร์ 4 และ 9 แผ่น มีและไม่มีขอบทากาว แล้วนำแผ่นมาต่อกัน", "ต่อแล้วได้ภาพเดียวกับหน้าจริง ไม่ขาดไม่เกิน")
def test_poster(desk, tmp_path, across, glue, size):
    desk.load([size])

    def work(d):
        way = choose(d, POSTER)
        pick(way.across, across)
        way.glue.setChecked(glue)
    sheets = pypdfium2.PdfDocument(desk.print(work))
    assert len(sheets) == across ** 2
    width, height = sheets[0].get_size()
    area, shared = (width - 2 * EDGE, height - 2 * EDGE), 72 / 2.54 if glue else 0
    step = area[0] - shared, area[1] - shared
    whole = step[0] * (across - 1) + area[0], step[1] * (across - 1) + area[1]
    joined = Image.new("RGB", tuple(round(v) for v in whole), "white")
    for n, sheet in enumerate(sheets):
        picture = sheet.render(scale=1).to_pil().convert("RGB").crop((EDGE, EDGE, round(width) - EDGE, round(height) - EDGE))
        joined.paste(picture, (round(n % across * step[0]), round(n // across * step[1])))
    scale = min(whole[0] / size[0], whole[1] / size[1])
    page = pypdfium2.PdfDocument(tmp_path / "doc.pdf")[0].render(scale=scale).to_pil().convert("RGB")
    wanted = Image.new("RGB", joined.size, "white")
    wanted.paste(page, (round((whole[0] - size[0] * scale) / 2), round((whole[1] - size[1] * scale) / 2)))
    small = tuple(v // 6 for v in joined.size)
    apart = np.abs(np.asarray(joined.resize(small, Image.Resampling.BOX)).astype(int) - np.asarray(wanted.resize(small, Image.Resampling.BOX)).astype(int)).max(2)
    assert (apart > 110).mean() < 0.002, f"{(apart > 110).mean():.3%}"


@pytest.mark.parametrize("way", range(4))
@case(229, PLACES, "พิมพ์หน้าที่หมุน 90, 180 และ 270 องศา ด้วยการวางทั้งสี่แบบ", "ทุกหน้าหันเหมือนที่เห็นบนจอ")
def test_rotated(desk, way):
    desk.load([TALL] * 4, (0, 90, 180, 270))
    sheets = oracle.paper(desk.print(lambda d: choose(d, way)))
    if way == POSTER:
        assert [w > h for w, h, _ in sheets] == [n % 2 == 1 for n in range(4) for _ in range(4)]
        return
    assert {p.number: p.turned for _, _, places in sheets for p in places} == {1: 0, 2: 90, 3: 180, 4: 270}


# -- order and number of sheets ------------------------------------------------------

@pytest.mark.parametrize("both, by_set", oracle.SETS)
@case(230, ORDER, "พิมพ์ 3 หน้า 2 ชุด หน้าเดียวและสองด้าน ครบทีละชุดและไม่ครบทีละชุด", "ลำดับถูกต้อง ชุดที่สองไม่ขึ้นหลังแผ่นสุดท้ายของชุดแรก")
def test_sets(desk, both, by_set):
    desk.load([TALL] * 3)

    def work(d):
        d.printing.sets.setValue(2)
        d.printing.set_by_set.setChecked(by_set)
        if both:
            d.paper.both.click()
    desk.print(work)
    assert tidy(oracle.numbers(desk.path)) == oracle.SETS[both, by_set]


@pytest.mark.parametrize("both", (True, False))
@case(231, ORDER, "เริ่มพิมพ์จากหน้าสุดท้าย ทั้งหน้าเดียวและสองด้าน", "แผ่นสุดท้ายออกก่อน ด้านหน้าและหลังยังอยู่คู่กัน")
def test_backwards(desk, both):
    desk.load([TALL] * 3)
    desk.print(lambda d: (d.pages.last_first.click(), both and d.paper.both.click()))
    assert tidy(oracle.numbers(desk.path)) == oracle.BACKWARDS[both]


@case(232, ORDER, "พิมพ์หน้าคี่ หน้าคู่ ช่วงหน้า และช่วงหน้ารวมกับคี่คู่", "ได้เฉพาะหน้าที่เลือก นับคี่คู่ตามเลขหน้าในเอกสาร")
def test_which_pages(desk):
    desk.load([TALL] * 7)

    def chosen(ranges, odd):
        def work(d):
            if ranges:
                QTest.keyClicks(d.pages.scope.ranges, ranges)
            pick(d.pages.subset, odd)
        return [n for row in oracle.numbers(desk.print(work)) for n in row]
    assert chosen("", 1) == [1, 3, 5, 7] and chosen("", 0) == [2, 4, 6]
    assert chosen("2-5, 7", None) == [2, 3, 4, 5, 7] and chosen("2-5, 7", 1) == [3, 5, 7] and chosen("2-5", 0) == [2, 4]


@pytest.mark.parametrize("way", range(4))
@case(233, ORDER, "เทียบจำนวนแผ่นในบรรทัดสรุปกับกระดาษที่ออกมาจริง ทุกแบบ หน้าเดียว สองด้าน และหลายชุด", "ตัวเลขตรงกันทุกครั้ง")
def test_sheet_count(desk, way):
    desk.load([TALL] * 5)
    for both in (False, True):
        for sets in (1, 3):
            def work(d):
                choose(d, way)
                d.printing.sets.setValue(sets)
                if d.paper.both.isEnabled() and d.paper.both.isChecked() != both:
                    d.paper.both.click()
                desk.duplex = d.paper.both.isChecked()
            sides = len(pypdfium2.PdfDocument(desk.print(work)))
            sheets = (sides + 1) // 2 if desk.duplex else sides
            assert f"5 หน้า {sets} ชุด" in desk.summary and f"จำนวน {sheets} แผ่น" in desk.summary, (desk.summary, sides)


@pytest.mark.parametrize("way", range(3))
@case(234, ORDER, "เปิดดูตัวอย่างก่อนพิมพ์ทุกแผ่น แล้วเทียบกับกระดาษที่พิมพ์จริง", "หน้าในตัวอย่างตรงกับกระดาษทุกด้าน")
def test_preview_is_true(desk, way):
    desk.load([TALL, WIDE, TALL, TALL, TALL], (0, 0, 90))
    desk.print(lambda d: (choose(d, way), d.pages.last_first.click()))
    assert desk.previewed == [sorted(row) for row in oracle.numbers(desk.path)]


# -- the window ---------------------------------------------------------------------------

@case(235, WINDOW, "พิมพ์เลขหน้าผิด เลขหน้าเกิน และเลือกหน้าคู่ในไฟล์หน้าเดียว แล้วแก้ให้ถูก", "ปุ่มพิมพ์กดไม่ได้ มีข้อความบอก และใช้ได้อีกเมื่อแก้แล้ว")
def test_wrong_pages(desk, said):
    desk.load([TALL])

    def work(d):
        for text in ("9", "abc", "2-1", "0", ","):
            write(d, text)
            pump()
            assert not d.go.isEnabled() and d.summary.text() and d.summary.property("wrong"), text
            QTest.keyClick(d, Qt.Key.Key_Return)
            assert d.isVisible() and d.job is None
        write(d, "1")
        pump()
        assert d.go.isEnabled()
        pick(d.pages.subset, 0)
        assert not d.go.isEnabled() and "ไม่มีหน้าคู่" in d.summary.text()
        d.stop.click()
    desk.show(work)
    assert not said and not desk.path.exists()


@case(236, WINDOW, "ตั้งสองด้าน พลิกด้านสั้น แนวนอน แล้วสลับไปพับเป็นเล่ม โปสเตอร์ และกลับมา", "ค่าที่เลือกไว้กลับมาเหมือนเดิม และปุ่มที่ไม่เกี่ยวกดไม่ได้")
def test_choices_come_back(desk):
    desk.load([TALL] * 3)

    def work(d):
        d.paper.both.click()
        d.paper.short.click()
        pick(d.paper.direction, d.paper.direction.itemData(2))
        before = d.paper.duplex, d.paper.direction.currentIndex()
        for way in (BOOKLET, POSTER, BOOKLET, SEVERAL, POSTER, ONE):
            choose(d, way)
            fixed = way in (BOOKLET, POSTER)
            assert d.paper.both.isEnabled() != fixed and d.paper.direction.isEnabled() != fixed
            assert d.paper.both.isChecked() == (way != POSTER)
        assert (d.paper.duplex, d.paper.direction.currentIndex()) == before
        d.stop.click()
    desk.show(work)


@case(237, WINDOW, "เปลี่ยนไปเครื่องพิมพ์ที่ไม่มีสีและพิมพ์สองด้านไม่ได้ แล้วเปลี่ยนกลับ", "ตัวเลือกที่ทำไม่ได้กดไม่ได้พร้อมเหตุผล การพับเป็นเล่มมีคำเตือน")
def test_poor_printer(desk):
    desk.load([TALL] * 4)

    def work(d):
        d.paper.both.click()
        pick(d.printing.color, QPrinter.ColorMode.Color)
        d.printing.names.setCurrentText("Plain")
        pump()
        assert not d.paper.both.isEnabled() and not d.paper.both.isChecked() and "สองด้าน" in d.paper.both.toolTip()
        assert d.printing.color.currentData() is None
        way = choose(d, BOOKLET)
        assert "คนละแผ่น" in way.about.text() and "จำนวน 2 แผ่น" in d.summary.text()
        choose(d, ONE)
        d.printing.names.setCurrentText("Good")
        pump()
        assert d.paper.both.isEnabled()
        d.stop.click()
    desk.show(work)


@pytest.mark.parametrize("language", ("th", "en"))
@case(238, WINDOW, "เปิดหน้าสั่งพิมพ์ในหน้าจอเล็กสุด 1024×600 และ 1366×768 ทั้งไทยและอังกฤษ", "ปุ่มพิมพ์และตัวอย่างเห็นตลอด ข้อความไม่ถูกตัด และภาษาอังกฤษไม่มีไทยปน")
def test_small_screen(win, desk, language):
    switch(win, language)
    desk.load([TALL] * 3)

    def work(d):
        for size in ((1000, 540), (1340, 700), (760, 500)):
            d.resize(*size)
            for way in range(4):
                choose(d, way)
                pump()
                assert d.rect().contains(d.go.geometry()) and d.preview.width() >= 260, size
                for w in [w for kind in (QLabel, QAbstractButton) for w in d.ways.findChildren(kind) if w.isVisible() and not isinstance(w, QToolButton)]:
                    if not (isinstance(w, QLabel) and w.wordWrap()):
                        assert w.width() >= w.sizeHint().width() - 2, (size, w.text(), w.width(), w.sizeHint().width())
                if language == "en":
                    assert not {t for t in all_words(d) if THAI.search(t)}
        d.stop.click()
    desk.show(work)


@case(239, WINDOW, "เปิดหน้าสั่งพิมพ์กับไฟล์ 1,500 หน้า แล้วเปลี่ยนตัวเลือกไปมา", "เปิดใน 3 วินาที และตอบสนองใน 1 วินาทีทุกตัวเลือก")
def test_many_pages(win, desk, raw):
    path = raw("big.pdf", *[lambda p: p.insert_text((72, 100), "x")] * 1500)
    win.load(path)
    pump()
    start = time.time()

    def work(d):
        assert time.time() - start < 3, f"เปิด {time.time() - start:.1f} วินาที"
        for act in (lambda: choose(d, SEVERAL), lambda: choose(d, BOOKLET), lambda: choose(d, POSTER), d.pages.last_first.click,
                    lambda: d.printing.sets.setValue(50), d.preview.next.click):
            at = time.time()
            act()
            pump(50)
            assert time.time() - at < 1.05, f"{time.time() - at:.1f} วินาที"
        d.stop.click()
    desk.show(work)


# -- printing ------------------------------------------------------------------------------

@case(240, SAFE, "พิมพ์โดยไม่เอาไฮไลต์ ในไฟล์ที่มีทั้งไฮไลต์และลายเซ็น", "ไฮไลต์ไม่ออก ลายเซ็นออก และเอกสารไม่เปลี่ยน")
def test_without_highlights(win, desk, cat, make, tmp_path):
    d = Document(cat, make("a.pdf", ["ข้อความที่ไฮไลต์"]))
    d.add_highlight({0: [tuple(item(d, "ข้อความ").bbox)]}, YELLOW)
    d.add_signature(0, BOX, ink())
    d.save(tmp_path / "m.pdf")
    win.load(str(tmp_path / "m.pdf"))
    before = win.document.to_bytes()

    def look():
        return pypdfium2.PdfDocument(desk.path)[0].render(scale=1).to_pil().convert("RGB")
    desk.print()
    assert tinted(look()) > 100 and tinted(look(), "blue") > 500
    desk.print(lambda w: w.pages.highlights.click())
    assert tinted(look()) == 0 and tinted(look(), "blue") > 500
    assert not win.document.dirty and len(win.document.highlights(0)) == 1 and len(win.document.to_bytes()) == len(before)


@pytest.mark.parametrize("way", range(4))
@case(241, SAFE, "เลือกพิมพ์ขาวดำ ด้วยการวางทั้งสี่แบบ", "กระดาษและตัวอย่างไม่มีสีเลย")
def test_gray(desk, way):
    desk.load([TALL] * 2)

    def work(d):
        choose(d, way)
        pick(d.printing.color, QPrinter.ColorMode.GrayScale)
        d.preview.paper.draw_now()
        shot = d.preview.paper.grab().toImage()
        colors = [shot.pixelColor(x, y) for x in range(0, shot.width(), 3) for y in range(0, shot.height(), 3)]
        assert not [c for c in colors if c.red() - c.blue() > 60]
        d.preview.go_to(0)
    monkey = desk.preview_numbers
    desk.preview_numbers = lambda d: None    # the red frames are gray now
    desk.print(work)
    desk.preview_numbers = monkey
    for page in pypdfium2.PdfDocument(desk.path):
        dots = np.asarray(page.render(scale=1).to_pil().convert("RGB")).astype(int)
        assert (dots.max(2) - dots.min(2)).max() < 12


@case(242, SAFE, "พิมพ์ข้อความค้างไว้ในช่องแก้ไข แล้วกดพิมพ์ทันที", "ข้อความที่เพิ่งพิมพ์ออกบนกระดาษ")
def test_typed_text(win, desk, make):
    from kit import click
    win.load(make("a.pdf", ["เดิม"]))
    desk.print()
    before = np.asarray(pypdfium2.PdfDocument(desk.path)[0].render(scale=1).to_pil().convert("L"))
    win.a_text.trigger()
    pump()
    click(win, 150, 400)
    win.view.editor.setPlainText("ข้อความใหม่ที่เพิ่งพิมพ์")
    pump()
    desk.print()
    after = np.asarray(pypdfium2.PdfDocument(desk.path)[0].render(scale=1).to_pil().convert("L"))
    assert (after[360:440] < 128).sum() > (before[360:440] < 128).sum() + 50


@case(243, SAFE, "ยกเลิกกลางทางตอนพิมพ์ 60 หน้า และพิมพ์ลงที่ที่เขียนไม่ได้", "หยุดพิมพ์ มีข้อความบอก และสั่งพิมพ์ใหม่ได้")
def test_stop_and_fail(win, desk, said, monkeypatch):
    desk.load([TALL] * 60)
    from pdfthai.printing.job import PrintJob
    run, drawn = PrintJob.run, []

    def stopped(job, progress):
        run(job, lambda done: drawn.append(done) or done < 5)
    monkeypatch.setattr(PrintJob, "run", stopped)
    monkeypatch.setattr(desk, "preview_numbers", lambda d: None)
    desk.print()
    assert drawn[-1] == 5
    monkeypatch.setattr(PrintJob, "run", run)
    path = desk.path
    monkeypatch.setattr(Device, "printer", lambda self, size=None, driver=None: _nowhere())
    desk.print()
    assert said and THAI.search(said[-1])
    assert win.isVisible() and win.a_print.isEnabled() and path


def _nowhere():
    p = QPrinter(QPrinter.PrinterMode.HighResolution)
    p.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    p.setOutputFileName("/no/such/folder/x.pdf")
    return p


@case(244, SAFE, "เลือกกระดาษ A3, A5 และ Letter", "กระดาษที่ออกมาเป็นขนาดนั้น และหน้าพอดีกระดาษ")
def test_paper_sizes(desk):
    desk.load([TALL, WIDE])
    for name, (w, h) in {"A3": (842, 1191), "A5": (420, 595), "Letter": (612, 792)}.items():
        def work(d):
            d.paper.sizes.setCurrentIndex(next(n for n in range(d.paper.sizes.count()) if d.paper.sizes.itemText(n).startswith(name)))
        for (width, height, places), wanted in zip(oracle.paper(desk.print(work)), ((w, h), (h, w))):
            assert (width, height) == pytest.approx(wanted, abs=2) and len(places) == 1, name
        assert f"กระดาษ {name}" in desk.summary


@case(245, SAFE, "พิมพ์ข้อความเล็ก 6 พอยต์ลง A4 และแบบ 4 หน้าในแผ่นเดียว", "ภาพที่ส่งไปพิมพ์ละเอียดอย่างน้อย 290 จุดต่อนิ้ว")
def test_sharp(win, desk, make):
    win.load(make("a.pdf", ["ตัวเล็ก"], ["ก"], ["ข"], ["ค"], size=6))
    for way in (ONE, SEVERAL):
        desk.print(lambda d: choose(d, way))
        for shown in pymupdf.open(desk.path)[0].get_image_info():
            assert shown["width"] / (pymupdf.Rect(shown["bbox"]).width / 72) >= 290
