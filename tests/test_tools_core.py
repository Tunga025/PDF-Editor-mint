"""The work behind the tools: splitting, compressing, passwords, watermarks and signatures."""
import pymupdf
import pytest

from pdfthai import compression, protection, splitting, stamps, watermark
from pdfthai.document import Document, NotAllowed, PasswordNeeded
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run

CAT = Catalogue()


def pages(tmp_path, count=5, rotation=0, name="เอกสาร.pdf"):
    pdf = pymupdf.open()
    for n in range(count):
        page = pdf.new_page(width=595, height=842)
        page.insert_text((60, 100), f"Page {n + 1} of the file", fontsize=16)
        page.set_rotation(rotation)
    pdf.save(tmp_path / name)
    return Document(CAT, tmp_path / name)


def picture(width=60, height=30, alpha=True):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, width, height), alpha)
    pix.set_rect(pix.irect, (0, 0, 200, 255) if alpha else (0, 0, 200))
    pix.set_rect(pymupdf.IRect(0, 0, width // 2, height // 2), (220, 0, 0, 255) if alpha else (220, 0, 0))
    return pix.tobytes("png")


@pytest.mark.parametrize("plan, expected", [
    (splitting.EveryFewPages(1), [[0], [1], [2], [3], [4]]), (splitting.EveryFewPages(2), [[0, 1], [2, 3], [4]]),
    (splitting.ChosenRanges("1-3, ๔ - ๕"), [[0, 1, 2], [3, 4]]), (splitting.ChosenRanges("5,1"), [[4], [0]])])
def test_split_plans(tmp_path, plan, expected):
    document = pages(tmp_path)
    assert plan.groups(5) == expected
    files = splitting.split(document, plan, tmp_path, "งาน")
    assert [Document(CAT, f).page_count for f in files] == [len(g) for g in expected]
    again = splitting.split(document, plan, tmp_path, "งาน")
    assert not set(files) & set(again) and all(f.exists() for f in files + again)


@pytest.mark.parametrize("text", ["", ",", "0", "6", "a"])
def test_split_refuses_nonsense(text):
    with pytest.raises(ValueError):
        splitting.ChosenRanges(text).groups(5)


def test_compression_makes_pictures_smaller_and_keeps_text(tmp_path):
    import random
    random.seed(1)
    width, height = 1600, 1200
    noise = bytes(min(255, max(0, (x * 255 // width) + random.randint(-12, 12))) for _ in range(height) for x in range(width) for _ in range(3))
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_image((50, 200, 450, 500), pixmap=pymupdf.Pixmap(pymupdf.csRGB, width, height, noise, False))
    pdf.save(tmp_path / "big.pdf")
    document = Document(CAT, tmp_path / "big.pdf")
    document.set_text(0, None, [[Run("ข้อความน้ำใจ")]], (60, 100))
    sizes = [len(compression.compressed(document, level)) for level in compression.LEVELS]
    assert sizes[0] > sizes[1] * 2 > sizes[2] * 2
    compression.write(compression.compressed(document, compression.LEVELS[2]), tmp_path / "small.pdf")
    assert [i.text for i in Document(CAT, tmp_path / "small.pdf").text_items(0)] == ["ข้อความน้ำใจ"]
    assert document.dirty  # the open document itself is untouched


@pytest.mark.parametrize("password", ["abc123", "รหัสลับ ๑๒๓"])
def test_password_is_needed_to_open(tmp_path, password):
    document = pages(tmp_path)
    protection.save_protected(document, protection.Protection(password), tmp_path / "ล็อก.pdf")
    with pytest.raises(PasswordNeeded):
        Document(CAT, tmp_path / "ล็อก.pdf")
    with pytest.raises(PasswordNeeded):
        Document(CAT, tmp_path / "ล็อก.pdf", "wrong")
    opened = Document(CAT, tmp_path / "ล็อก.pdf", password)
    assert opened.page_count == 5 and opened.can_edit
    import pypdfium2
    assert len(pypdfium2.PdfDocument(tmp_path / "ล็อก.pdf", password=password)) == 5
    assert b"Page 1" not in (tmp_path / "ล็อก.pdf").read_bytes()


def test_limits_hold_for_the_reader(tmp_path):
    limits = protection.Protection("abc", may_print=False, may_copy=False, may_edit=False)
    protection.save_protected(pages(tmp_path), limits, tmp_path / "l.pdf")
    opened = Document(CAT, tmp_path / "l.pdf", "abc")
    assert not (opened.can_edit or opened.can_copy or opened.can_print)
    with pytest.raises(NotAllowed):
        protection.save_protected(opened, limits, tmp_path / "m.pdf")


@pytest.mark.parametrize("password", ["", "x" * 41])
def test_unusable_passwords_are_refused(tmp_path, password):
    with pytest.raises(ValueError):
        protection.save_protected(pages(tmp_path), protection.Protection(password), tmp_path / "n.pdf")
    assert not (tmp_path / "n.pdf").exists()


def look(document, pno):
    return document.doc[pno].get_pixmap(dpi=50).samples


STAMPS = {"text": lambda: stamps.TextStamp(catalogue=CAT, text="ห้ามเผยแพร่ น้ำ"),
          "flat": lambda: stamps.TextStamp(angle=0, catalogue=CAT, text="DRAFT", color=(1, 0, 0)),
          "picture": lambda: stamps.PictureStamp(picture=picture()), "opaque": lambda: stamps.PictureStamp(picture=picture(alpha=False))}


@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
@pytest.mark.parametrize("behind", (False, True))
@pytest.mark.parametrize("kind", STAMPS)
def test_watermark_goes_on_and_comes_off(tmp_path, kind, behind, rotation):
    document = pages(tmp_path, 3, rotation)
    clean = [look(document, n) for n in range(3)]
    document.add_watermark(STAMPS[kind](), [0, 2], behind)
    assert look(document, 0) != clean[0] and look(document, 1) == clean[1] and look(document, 2) != clean[2]
    upright = pages(tmp_path, 1, name="u.pdf")
    if rotation in (0, 180):  # the same drawing as a person sees it, whatever way the page is stored
        upright.add_watermark(STAMPS[kind](), [0], behind)
        middle = pymupdf.IRect(60, 150, 350, 450)
        a, b = (d.doc[0].get_pixmap(dpi=50, clip=pymupdf.Rect(60, 200, 535, 640)).samples for d in (document, upright))
        assert sum(abs(x - y) > 60 for x, y in zip(a, b)) < 0.01 * len(a), middle
    marks = watermark.find(document)
    assert [m.kind for m in marks] == ["named"] and list(marks[0].places) == [0, 2]
    document.remove_watermarks(marks, range(3))
    assert [look(document, n) for n in range(3)] == clean


def test_watermark_is_stored_once(tmp_path):
    document = pages(tmp_path, 60)
    before = len(document.to_bytes())
    document.add_watermark(STAMPS["text"](), range(60))
    assert len(document.to_bytes()) - before < 60_000


@pytest.mark.parametrize("rotation", (0, 90, 180, 270))
def test_picture_is_placed_the_right_way_up(tmp_path, rotation):
    document = pages(tmp_path, 1, rotation)
    rect = (100, 300, 220, 360) if rotation in (0, 180) else (100, 300, 160, 420)
    document.place_picture(0, rect, picture(), rotation)
    page = document.doc[0]
    seen = pymupdf.Rect(rect) * page.rotation_matrix
    pix = page.get_pixmap()
    assert pix.pixel(int(seen.x0 + 8), int(seen.y0 + 8)) == (220, 0, 0)
    assert pix.pixel(int(seen.x1 - 8), int(seen.y1 - 8)) == (0, 0, 200)


def test_a_damaged_part_that_nothing_uses_does_not_stop_the_work(tmp_path, monkeypatch):
    real = pymupdf.Document.tobytes

    def picky(pdf, **options):  # MuPDF reads every object when it leaves none out
        if not options.get("garbage"):
            raise RuntimeError("array not closed before end of file")
        return real(pdf, **options)
    document = pages(tmp_path, 2)
    before = look(document, 0)
    monkeypatch.setattr(pymupdf.Document, "tobytes", picky)
    document.rotate_pages([0], 90)
    document.undo()
    assert look(document, 0) == before and document.copy().page_count == 2


def test_errors_for_programmers_become_plain_words():
    from pdfthai.messages import explained
    assert "เสียหาย" in explained("<pymupdf.mupdf.FzErrorSyntax; proxy of <Swig Object>")
    assert explained(ValueError("ไฟล์นี้ไม่มีหน้าเลย")) == "ไฟล์นี้ไม่มีหน้าเลย"


@pytest.mark.parametrize("plan, contents", [([0, 2], [(1, "a", 0), (2, "c", 1)]), ([2, 0], [(1, "a", 1), (2, "c", 0)])])
def test_extracted_pages_keep_their_links_and_contents(tmp_path, plan, contents):
    source = pages(tmp_path, 4)
    source.doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "page": 2, "to": pymupdf.Point(50, 300), "from": pymupdf.Rect(60, 90, 200, 110)})
    source.doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "page": 3, "to": pymupdf.Point(0, 0), "from": pymupdf.Rect(60, 190, 200, 210)})
    source.doc.set_toc([[1, "a", 1], [2, "b", 2], [3, "c", 3], [1, "d", 4]])
    source.save(tmp_path / "linked.pdf")
    linked = Document(CAT, tmp_path / "linked.pdf")
    linked.extract_pages(plan, tmp_path / "part.pdf")
    part = Document(CAT, tmp_path / "part.pdf")
    links = part.doc[plan.index(0)].get_links()
    assert [(link["page"], round(link["to"].y)) for link in links] == [(plan.index(2), 300)]
    assert part.contents() == contents


@pytest.mark.parametrize("kind", ["words", "picture"])
@pytest.mark.parametrize("rotation", [0, 90])
@pytest.mark.parametrize("angle", [0.0, 45.0, -30.0])
def test_repeated_watermark_covers_the_page_and_comes_off(tmp_path, kind, rotation, angle):
    document = pages(tmp_path, 1, rotation)
    before = document.render(0, 0.5)
    options = {"angle": angle, "opacity": 1.0, "layout": stamps.Repeated()}
    stamp = (stamps.TextStamp(catalogue=CAT, text="SAMPLE ตัวอย่าง", color=(1, 0, 0), **options) if kind == "words"
             else stamps.PictureStamp(picture=picture(), **options))
    document.add_watermark(stamp, [0])
    width, height, stride, data = document.render(0, 0.5)
    marked = [(at // 3 % (stride // 3), at // stride) for at in range(0, len(data), 3) if data[at + 1] < 90 and max(data[at:at + 3]) > 150]
    for column in range(3):
        for row in range(3):
            assert any(column <= 3 * x / width < column + 1 and row <= 3 * y / height < row + 1 for x, y in marked)
    marks = watermark.find(document)
    assert len(marks) == 1 and marks[0].sure
    document.remove_watermarks(marks, [0])
    assert document.render(0, 0.5) == before


@pytest.mark.parametrize("dark", (0.3, 0.5, 0.65))
def test_a_sharp_shadow_is_taken_away_with_the_paper(dark):
    from PySide6.QtGui import QColor, QImage, QPainter, QPen
    from pdfthai.signature import without_paper
    photo = QImage(900, 500, QImage.Format.Format_RGB32)
    photo.fill(QColor(240, 236, 225))
    shade = QColor.fromRgbF((1 - dark) * 0.94, (1 - dark) * 0.92, (1 - dark) * 0.88)
    painter = QPainter(photo)
    painter.fillRect(450, 0, 450, 500, shade)
    for left, ink in ((0, QColor("#1f3a93")), (450, QColor(12, 18, 50))):
        painter.setPen(QPen(ink, 8))
        painter.drawLine(left + 60, 250, left + 390, 260)
    painter.end()
    clean = without_paper(photo)
    assert all(clean.pixelColor(x, y).alpha() == 0 for x in range(0, 900, 7) for y in (*range(0, 235, 9), *range(275, 500, 9)))
    assert clean.pixelColor(200, 254).alpha() > 240 and clean.pixelColor(650, 254).alpha() > 240
