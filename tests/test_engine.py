import sys
from functools import lru_cache
from pathlib import Path

import pymupdf
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pdfthai import thai
from pdfthai.document import Document, NotAllowed, PasswordNeeded, merge, parse_ranges
from pdfthai.fonts import Catalogue
from pdfthai.writer import Run, measure, wrap

THAI = "ที่นี่มีน้ำ ผู้ใหญ่ ป่าไม้ ฝั่งโน้น ญาติ ฎีกา กตัญญู ปั้น ซื้อ ค่ำ ก๊ำ"
CAT = Catalogue()


def make(tmp_path, lines, name="a.pdf", step=14, size=14.0, rotation=0):
    d = Document(CAT)
    if rotation:
        d.rotate_pages([0], rotation)
    for i, t in enumerate(lines):
        d.set_text(0, None, [[Run(t, size=size)]], (60, 100 + i * step))
    d.save(tmp_path / name)
    return tmp_path / name


def texts(d, p=0):
    return [i.text for i in d.text_items(p)]


@pytest.mark.parametrize("family", ["Sarabun", "Kanit", "Prompt", "Mitr", "Krub"])
@pytest.mark.parametrize("bold", [False, True])
def test_thai_round_trip(tmp_path, family, bold):
    d = Document(CAT)
    d.set_text(0, None, [[Run(THAI, family, bold=bold)]], (50, 100))
    d.save(tmp_path / "x.pdf")
    [item] = Document(CAT, tmp_path / "x.pdf").text_items(0)
    assert item.text == THAI
    assert (item.lines[0][0].family, item.lines[0][0].bold, item.lines[0][0].size) == (family, bold, 16)


def test_edit_middle_of_tight_lines(tmp_path):
    p = make(tmp_path, [THAI + str(i) for i in range(5)], step=12)
    d = Document(CAT, p)
    item = d.text_items(0)[2]
    d.set_text(0, item, [[Run("แก้แล้ว น้ำ")]], item.origin)
    d.save()
    assert sorted(texts(Document(CAT, p))) == sorted([THAI + "0", THAI + "1", "แก้แล้ว น้ำ", THAI + "3", THAI + "4"])


def test_delete_undo_redo(tmp_path):
    d = Document(CAT, make(tmp_path, ["หนึ่ง", "สอง"], step=30))
    d.delete_text(0, d.text_items(0)[0])
    assert texts(d) == ["สอง"] and d.dirty
    d.undo()
    assert texts(d) == ["หนึ่ง", "สอง"] and not d.dirty
    d.redo()
    assert texts(d) == ["สอง"]


@pytest.mark.parametrize("rotation,direction", [(0, (1, 0)), (90, (0, -1)), (180, (-1, 0)), (270, (0, 1))])
def test_rotated_pages(tmp_path, rotation, direction):
    d = Document(CAT)
    d.rotate_pages([0], rotation)
    d.set_text(0, None, [[Run("บรรทัดบน")], [Run("ผู้ใหญ่ น้ำ")]], (300, 400), direction)
    items = d.text_items(0)
    assert [i.text for i in items] == ["บรรทัดบน", "ผู้ใหญ่ น้ำ"]
    assert items[0].direction == direction
    assert items[0].origin == pytest.approx((300, 400), abs=0.1)
    d.delete_text(0, items[0])
    assert texts(d) == ["ผู้ใหญ่ น้ำ"]
    assert d.geometry(0)[2] == rotation


def test_cropbox_offset():
    d = Document(CAT)
    d.doc[0].set_cropbox(pymupdf.Rect(50, 70, 500, 700))
    d.set_text(0, None, [[Run("ตัดขอบ")]], (30, 40))
    assert d.text_items(0)[0].origin == pytest.approx((30, 40), abs=0.1)


def test_mixed_styles_survive():
    d = Document(CAT)
    runs = [Run("ชื่อ "), Run("สมชาย", bold=True, color=(1, 0, 0)), Run(" ใจดี", size=20)]
    d.set_text(0, None, [runs], (50, 100))
    assert [i.lines for i in d.text_items(0)] == [[runs]]


def test_paragraph_reflow():
    d = Document(CAT)
    text = "โปรแกรมนี้แก้ไขข้อความภาษาไทยได้เต็มรูปแบบและรวมไฟล์หลายไฟล์เข้าด้วยกันได้อย่างรวดเร็ว"
    d.set_text(0, None, [[Run(text)]], (50, 100), width=200)
    [item] = d.text_items(0, paragraphs=True)
    assert len(item.lines) > 2
    assert all(measure(CAT, ln) <= 200.5 for ln in item.lines)
    assert "".join("".join(r.text for r in p) for p in item.paragraphs) == text


def test_long_word_is_broken_not_lost():
    lines = wrap(CAT, [Run("ก" * 200)], 100)
    assert "".join(r.text for ln in lines for r in ln) == "ก" * 200
    assert all(measure(CAT, ln) <= 100 for ln in lines)


def test_segments_keep_text():
    t = THAI + " (abc) ต่างๆ 100% ฯลฯ"
    assert "".join(thai.segments(t)) == t


def test_normalize():
    assert thai.normalize("น\u0e49\u0e4d\u0e32") == "น้ำ"
    assert thai.normalize("น\u0e4d\u0e49\u0e32") == "น้ำ"
    assert thai.normalize("ป\uf70a\u0e32") == "ป่า"
    assert thai.normalize("ท\u0e48\u0e35 \u0e48") != ""
    assert thai.normalize("ท\u0e48\u0e35") == "ที่"


def test_merge(tmp_path):
    a = make(tmp_path, ["ไฟล์หนึ่ง"], "ก.pdf")
    b = make(tmp_path, ["ไฟล์สอง"], "ข.pdf")
    d = Document(CAT, b)
    d.insert_blank(1)
    d.save()
    merge([(b, "2,1", None), (a, "", None), (b, "๑", None)], tmp_path / "รวม.pdf")
    m = Document(CAT, tmp_path / "รวม.pdf")
    assert [texts(m, i) for i in range(4)] == [[], ["ไฟล์สอง"], ["ไฟล์หนึ่ง"], ["ไฟล์สอง"]]
    assert [t[1:] for t in m.doc.get_toc()] == [["ข", 1], ["ก", 3], ["ข", 4]]


def test_ranges():
    assert parse_ranges("1-3, 5", 6) == [0, 1, 2, 4]
    assert parse_ranges("4-", 6) == [3, 4, 5]
    for bad in ("0", "7", "x", "1-9"):
        with pytest.raises(ValueError):
            parse_ranges(bad, 6)


def test_pages(tmp_path):
    d = Document(CAT, make(tmp_path, ["หน้าแรก"]))
    d.insert_blank(1)
    d.insert_file(make(tmp_path, ["แทรก"], "b.pdf"), 1)
    assert [texts(d, i) for i in range(3)] == [["หน้าแรก"], ["แทรก"], []]
    d.reorder([2, 1, 0])
    d.delete_pages([0])
    assert [texts(d, i) for i in range(2)] == [["แทรก"], ["หน้าแรก"]]
    d.extract_pages([1], tmp_path / "e.pdf")
    assert texts(Document(CAT, tmp_path / "e.pdf")) == ["หน้าแรก"]


def test_passwords(tmp_path):
    src = pymupdf.open()
    src.new_page()
    keep = dict(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="owner")
    src.save(tmp_path / "p.pdf", user_pw="u", permissions=int(pymupdf.PDF_PERM_MODIFY), **keep)
    src.save(tmp_path / "ro.pdf", user_pw="", permissions=int(pymupdf.PDF_PERM_PRINT), **keep)
    with pytest.raises(PasswordNeeded):
        Document(CAT, tmp_path / "p.pdf")
    assert Document(CAT, tmp_path / "p.pdf", "u").page_count == 1
    locked = Document(CAT, tmp_path / "ro.pdf")
    assert (locked.can_edit, locked.can_copy, locked.can_print) == (False, False, True)
    with pytest.raises(NotAllowed):
        locked.insert_blank(0)
    with pytest.raises(NotAllowed):
        locked.save(tmp_path / "x.pdf")
    with pytest.raises(NotAllowed):
        merge([(tmp_path / "ro.pdf", "", None)], tmp_path / "x.pdf")
    assert not (tmp_path / "x.pdf").exists()


def test_failed_change_rolls_back(tmp_path):
    d = Document(CAT, make(tmp_path, ["เดิม"]))
    with pytest.raises(RuntimeError):
        with d.change():
            d.doc.delete_page(0) if d.page_count > 1 else d.doc.new_page()
            raise RuntimeError
    assert d.page_count == 1 and texts(d) == ["เดิม"] and not d.dirty


def test_erase_area(tmp_path):
    d = Document(CAT, make(tmp_path, ["ลับ", "เปิดเผย"], step=60))
    d.erase_area(0, (40, 80, 300, 110))
    assert texts(d) == ["เปิดเผย"]
    assert "ลับ" not in d.doc[0].get_text()


def test_link_survives_edit(tmp_path):
    d = Document(CAT, make(tmp_path, ["คลิกที่นี่"]))
    d.doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(55, 85, 200, 105), "uri": "https://example.com/"})
    item = d.text_items(0)[0]
    d.set_text(0, item, [[Run("กดตรงนี้")]], item.origin)
    assert [x["uri"] for x in d.doc[0].get_links()] == ["https://example.com/"]


def test_paragraph_indent_and_table_cells():
    d = Document(CAT)
    body = "เนื่องจากที่ผ่านมาบริษัทได้จัดทำระบบใหม่เพื่อเพิ่มประสิทธิภาพในการทำงานจึงขอเรียนเชิญท่านเข้าร่วมประชุม"
    d.set_text(0, None, [[Run(body)], [Run(body)]], (50, 100), width=300, indent=40)
    d.set_text(0, None, [[Run("กล้อง")]], (50, 500))
    d.set_text(0, None, [[Run("2")]], (50 + measure(CAT, [Run("กล้อง")]) + 8, 500))
    paras = d.text_items(0, paragraphs=True)
    assert [i.text for i in paras[-2:]] == ["กล้อง", "2"]
    assert paras[0].indent == pytest.approx(40, abs=0.2)
    assert paras[0].paragraphs[0][0].text == body
    item = paras[0]
    before = [ln.lines for ln in d.text_items(0)]
    d.set_text(0, item, item.paragraphs, item.origin, item.direction, item.width, item.leading, item.indent)
    assert sorted(map(str, before)) == sorted(str(ln.lines) for ln in d.text_items(0))


@pytest.mark.parametrize("name", ["chrome.pdf", "libreoffice.pdf"])
def test_files_from_other_programs(name):
    """Real Thai output of Chrome and LibreOffice: read, reflow, then remove without a trace."""
    path = Path(__file__).parent / "data" / name
    d = Document(CAT, path)
    got = texts(d)
    for t in ("บันทึกข้อความ น้ำใจผู้ใหญ่", "ข้อความฟอนต์โลมา ปั้นน้ำเป็นตัว ก้ำกึ่ง English mixed", "จำนวน", "ราคา", "2"):
        assert t in got
    body = next(i for i in d.text_items(0, True) if len(i.lines) == 3)
    assert body.text.replace("\n", "").endswith("ญาติผู้ใหญ่")
    assert "ธันวาคม ณ ห้อง" in "".join(r.text for r in body.paragraphs[0])
    for item in d.text_items(0):
        before = len(d.text_items(0))
        [same] = [i for i in d.text_items(0) if i.origin == item.origin]
        d.delete_text(0, same)
        assert len(d.text_items(0)) == before - 1
    # Only the table border is left: nothing in the heading and body area.
    w, h, stride, data = d.render(0, 1, (0, 0, 595, 200))
    assert min(data) > 250


def test_text_running_off_the_page_stays_editable():
    d = Document(CAT)
    long = "ข้อความยาวเกินขอบ " * 8 + "จบ"
    d.set_text(0, None, [[Run(long)]], (300, 100))
    [item] = d.text_items(0)
    assert item.text == long
    d.set_text(0, item, [[Run("สั้นลง")]], item.origin)
    assert texts(d) == ["สั้นลง"]


@pytest.mark.parametrize("name", ["chrome.pdf", "libreoffice.pdf"])
def test_search_and_copy(name):
    d = Document(CAT, Path(__file__).parent / "data" / name)
    page = d.page_text(0)

    def found(q):
        return [page.text(a, b) for a, b in d.find(0, q)]
    assert found("น้ำใจ") == ["น้ำใจ"]
    assert found("ผู้ใหญ่") == ["ผู้ใหญ่"] * 2
    assert found("ENGLISH  Mixed") == ["English mixed"]
    assert found("25 ธันวาคม") == ["๒๕ ธันวาคม"]
    assert found("ไม่มีคำนี้") == [] == found("  ")
    assert len(d.find(0, "ห้องประชุม")) == 1  # broken over two lines in one of the files
    assert found("215,000") == []  # neighbouring cells are not one number
    whole = page.text(0, len(page))
    assert whole.startswith("บันทึกข้อความ น้ำใจผู้ใหญ่\n") or "\nบันทึกข้อความ น้ำใจผู้ใหญ่\n" in whole
    assert "กล้องถ่ายรูป\t2\t15,000.00" in whole


def test_edited_text_keeps_its_reading_place():
    d = Document(CAT, Path(__file__).parent / "data" / "libreoffice.pdf")
    item = d.text_items(0)[0]
    d.set_text(0, item, [[Run("หัวเรื่องใหม่", size=22)]], item.origin)
    page = d.page_text(0)
    assert page.text(0, len(page)).startswith("หัวเรื่องใหม่\nเรียน ผู้จัดการ")


def test_columns_keep_their_order():
    d = Document(CAT)
    for x in (50, 320):
        for i in range(3):
            d.set_text(0, None, [[Run(f"คอลัมน์{x} แถว{i}")]], (x, 100 + 60 * i))
    page = d.page_text(0)
    got = page.text(0, len(page)).replace("\t", "\n").split("\n")
    assert got == [f"คอลัมน์{x} แถว{i}" for x in (50, 320) for i in range(3)]


def test_selection_never_splits_a_syllable():
    d = Document(CAT)
    d.set_text(0, None, [[Run("ที่นี่ น้ำ")]], (50, 100))
    page = d.page_text(0)
    x0, _, x1, _ = page.lines[0][4]
    cuts = {page.text(0, page.position(x0 + (x1 - x0) * i / 200, 95)) for i in range(201)}
    assert cuts == {"", "ที่", "ที่นี่", "ที่นี่ น้ำ", "ที่นี่ น้"} or cuts <= {"", "ที่", "ที่นี่", "ที่นี่ น้", "ที่นี่ น้ำ"}
    assert page.text(*page.word_at(x0 + 2, 95)) == "ที่นี่"


def test_links_and_contents(tmp_path):
    a = make(tmp_path, ["หนึ่ง"], "ก.pdf")
    merge([(a, "", None), (a, "", None)], tmp_path / "m.pdf")
    d = Document(CAT, tmp_path / "m.pdf")
    assert d.contents() == [(1, "ก", 0), (1, "ก", 1)]
    box = pymupdf.Rect(50, 50, 100, 80)
    d.doc[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": box, "page": 1})
    d.doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": box + (0, 50, 0, 50), "uri": "https://example.com/"})
    d.doc[0].insert_link({"kind": pymupdf.LINK_URI, "from": box + (0, 90, 0, 90), "uri": "file:///C:/x.exe"})
    assert [x[1:] for x in d.links(0)] == [(1, None), (None, "https://example.com/")]


ENGLISH = "The efficient office can't define naïve café “quotes” – €25.00 (£20) © 2026 AVATAR To. waffle"


@pytest.mark.parametrize("bold,italic", [(False, False), (True, False), (False, True), (True, True)])
@pytest.mark.parametrize("family", ["Sarabun", "Liberation Sans", "Liberation Serif", "Liberation Mono"])
def test_english_round_trip(family, bold, italic):
    cat = english_fonts(family)
    d = Document(cat)
    d.set_text(0, None, [[Run(ENGLISH, family, 11, bold=bold, italic=italic)]], (30, 100))
    [item] = d.text_items(0)
    assert item.text == ENGLISH
    r = item.lines[0][0]
    # On a computer with the real Arial or Times the twin font is used under that name.
    assert (r.bold, r.italic, r.size) == (bold, italic, 11)
    assert len(d.find(0, "OFFICE")) == 1


@lru_cache
def system_fonts():
    cat = Catalogue()
    cat.load_system()
    return cat


def english_fonts(needed="Liberation Serif"):
    cat = system_fonts()
    if needed not in cat.faces:
        pytest.skip(f"{needed} is not installed")
    return cat


@pytest.mark.parametrize("name", ["english-chrome.pdf", "english-libreoffice.pdf"])
def test_english_files(name):
    cat = english_fonts()
    d = Document(cat, Path(__file__).parent / "data" / name)
    got = texts(d)
    for t in ("Quarterly Office Report – “Final” Draft", "Item", "Qty", "Price", "Camera body", "2", "1,500.00"):
        assert t in got
    body = next(i for i in d.text_items(0, True) if i.text.startswith("The efficient"))
    text = "".join(r.text for r in body.paragraphs[0])
    assert "Our well-known customers said it’s really good and very useful, while naïve résumé café" in text
    assert text.endswith("in the first official affidavit.")
    assert not body.substituted
    assert [r.text.strip() for r in body.paragraphs[0] if r.bold] == ["really good"]
    assert [r.text.strip() for r in body.paragraphs[0] if r.italic] == ["very useful"]
    d.set_text(0, body, [[*body.paragraphs[0], Run(" Thank you for reading this annual report carefully.", body.lines[0][0].family, 12)]],
               body.origin, body.direction, body.width, body.leading, body.indent)
    again = next(i for i in d.text_items(0, True) if i.text.startswith("The efficient"))
    assert "".join(r.text for r in again.paragraphs[0]) == text + " Thank you for reading this annual report carefully."
    assert all(measure(cat, [*ln]) <= body.width + 0.5 for ln in again.lines)
    assert len(d.find(0, "well-known customers")) == 1


def test_files_without_space_characters():
    """TeX-style files move between words instead of writing spaces."""
    d = Document(CAT)
    x, words = 50.0, ["Words", "placed", "one", "by", "one"]
    for w in words:
        d.doc[0].insert_text((x, 100), w, fontname="tiro", fontsize=12)
        x += pymupdf.get_text_length(w, "tiro", 12) + 4.2
    assert texts(d) == ["Words placed one by one"]


def test_missing_english_font_gets_a_similar_one():
    cat = english_fonts()
    assert cat.match("ABCDEF+Garamond-Bold", thai=False, serif=True)[0] in ("Times New Roman", "Liberation Serif")
    assert cat.match("Futura", thai=False)[0] in ("Arial", "Liberation Sans")
    assert cat.match("Helvetica-BoldOblique", thai=False)[1]
    assert cat.match("CMTT10", thai=False, mono=True)[0] in ("Courier New", "Liberation Mono")
    assert cat.match("AngsanaUPC", thai=True) == ("Sarabun", False)


def test_english_breaks_only_between_words():
    assert thai.segments("a well-known and/or 2025-12-25 -5 x") == ["a", " ", "well-", "known", " ", "and/", "or", " ", "2025-12-25", " ", "-5", " ", "x"]


def test_justified_text_stays_justified():
    cat, name = english_fonts(), "english-chrome.pdf"  # the other file is set flush left
    assert not any(i.justified for i in Document(cat, Path(__file__).parent / "data" / "english-libreoffice.pdf").text_items(0)
                   if i.text.startswith(("known", "2026")))
    d = Document(cat, Path(__file__).parent / "data" / name)
    line = next(i for i in d.text_items(0) if i.text.startswith(("customers", "known")))
    width = line.justified
    assert width > 400
    runs = [*line.lines[0][:-1], Run(line.lines[0][-1].text.replace("€25", "€27"), line.lines[0][-1].family, 12)]
    d.set_text(0, line, [runs], line.origin)
    again = next(i for i in d.text_items(0) if i.origin == pytest.approx(line.origin, abs=0.1))
    assert "€27" in again.text
    assert again.justified == pytest.approx(width, abs=0.2)
    # A line that is cut short is set normally, not pulled apart.
    d.set_text(0, again, [[Run("Short line", again.lines[0][0].family, 12)]], again.origin)
    short = next(i for i in d.text_items(0) if i.text == "Short line")
    assert short.bbox[2] - short.bbox[0] < 80
    body = next(i for i in Document(cat, Path(__file__).parent / "data" / name).text_items(0, True)
                if i.text.startswith("The efficient"))
    assert body.justified > 400
    assert not next(i for i in d.text_items(0) if i.text.startswith("Quarterly")).justified
