import subprocess
import time

import pymupdf
import pytest
from PySide6.QtCore import QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog, QLabel, QToolButton, QWidget

from kit import *
from pdfthai import NAME
from pdfthai import app as ui
from pdfthai import printing
from pdfthai.document import Document, merge
from pdfthai.writer import Run

G = "จัดการหน้า"


@pytest.fixture
def five(win, make):
    win.load(make("five.pdf", *[[f"หน้า {i + 1}"] for i in range(5)]))
    return win


def order(d):
    return [(texts(d, p) or ["ว่าง"])[0].split()[-1] for p in range(d.page_count)]


@case(71, G, "เลือก 3 หน้าแล้วหมุนพร้อมกัน", "หมุนเฉพาะ 3 หน้านั้น")
def test_071(five):
    for i in (0, 2, 4):
        five.pages.item(i).setSelected(True)
    five.pages.item(1).setSelected(False)
    five.a_rotate.trigger()
    assert [five.document.geometry(i)[2] for i in range(5)] == [90, 0, 90, 0, 90]


@case(72, G, "แทรกหน้าเปล่า และแทรกไฟล์อื่นหลังหน้า 2", "ลำดับหน้าถูกต้อง")
def test_072(five, make, monkeypatch):
    other = make("o.pdf", ["แทรก A"], ["แทรก B"])
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (other, ""))
    five.pages.setCurrentRow(1)
    five.a_insert.trigger()
    assert order(five.document) == ["1", "2", "A", "B", "3", "4", "5"]
    five.pages.setCurrentRow(0)
    five.a_blank.trigger()
    assert order(five.document) == ["1", "ว่าง", "2", "A", "B", "3", "4", "5"]


@case(73, G, "แทรกไฟล์ที่เจ้าของห้ามแก้ไข", "แจ้งว่าไม่สำเร็จ และแถบล่างต้องไม่บอกว่าแทรกแล้ว")
def test_073(five, tmp_path, said, monkeypatch):
    src = pymupdf.open(DATA / "chrome.pdf")
    src.save(tmp_path / "ro.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="", permissions=0)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(tmp_path / "ro.pdf"), ""))
    five.a_insert.trigger()
    assert said and five.document.page_count == 5
    status = five.statusBar().currentMessage()
    assert "แล้ว" not in status, f"แทรกไม่สำเร็จ แต่แถบล่างขึ้นว่า {status!r}"


@case(74, G, "ลบหน้าที่เลือก และลองลบทุกหน้า", "ลบได้ แต่ห้ามลบจนหมด")
def test_074(five, said):
    five.pages.setCurrentRow(1)
    five.a_drop.trigger()
    assert order(five.document) == ["1", "3", "4", "5"]
    five.pages.selectAll()
    five.a_drop.trigger()
    assert five.document.page_count == 4 and said


@case(75, G, "ย้ายหน้า 5 ไปหน้าแรก ในไฟล์ที่มีสารบัญและลิงก์", "ลำดับถูก สารบัญและลิงก์ยังชี้หน้าเดิม")
def test_075(win, make):
    p = make("t.pdf", *[[f"หน้า {i + 1}"] for i in range(5)])
    d = pymupdf.open(p)
    d.set_toc([[1, "บทสี่", 4]])
    d[0].insert_link({"kind": pymupdf.LINK_GOTO, "from": pymupdf.Rect(55, 200, 200, 220), "page": 3})
    d.save(p + "2.pdf")
    win.load(p + "2.pdf")
    win.pages.reordered.emit([4, 0, 1, 2, 3], [4])
    assert order(win.document) == ["5", "1", "2", "3", "4"]
    toc = [(t, order(win.document)[n]) for _, t, n in win.document.contents()]
    link = [order(win.document)[n] for _, n, _ in win.document.links(1)]
    assert toc == [("บทสี่", "4")] and link == ["4"], f"สารบัญ {toc} ลิงก์ {link}"


@case(76, G, "แยกหน้า 2 และ 4 เป็นไฟล์ใหม่", "ไฟล์ใหม่มี 2 หน้า ไฟล์เดิมไม่เปลี่ยน")
def test_076(five, tmp_path, monkeypatch):
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "x.pdf"), ""))
    five.pages.clearSelection()
    for i in (1, 3):
        five.pages.item(i).setSelected(True)
    five.a_extract.trigger()
    assert order(Document(five.cat, tmp_path / "x.pdf")) == ["2", "4"] and not five.document.dirty


G = "รวมไฟล์"


@case(77, G, "รวม 3 ไฟล์ พร้อมเลื่อนลำดับ", "เรียงตามที่จัด และมีสารบัญชื่อไฟล์")
def test_077(win, make, tmp_path, monkeypatch):
    a, b, c = (make(f"{n}.pdf", [f"ไฟล์ {n}"]) for n in "กขค")
    dlg = ui.MergeDialog(win, [a, b, c])
    dlg.table.selectRow(2)
    dlg._move(-1)
    dlg._move(-1)
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *x: (str(tmp_path / "รวม.pdf"), ""))
    dlg._merge()
    d = Document(win.cat, tmp_path / "รวม.pdf")
    assert order(d) == ["ค", "ก", "ข"] and [t for _, t, _ in d.contents()] == ["ค", "ก", "ข"]


@case(78, G, "เลือกหน้า: 1-2, 5 / 4- / 3-1 / เลขไทย ๒-๓", "ได้หน้าตามที่พิมพ์")
def test_078(cat, make, tmp_path):
    p = make("f.pdf", *[[f"หน้า {i + 1}"] for i in range(5)])
    for text, want in (("1-2, 5", "125"), ("4-", "45"), ("3-1", "321"), ("๒-๓", "23"), ("1 - 2 5", "125")):
        merge([(p, text, None)], tmp_path / "o.pdf")
        assert "".join(order(Document(cat, tmp_path / "o.pdf"))) == want, text


@case(79, G, "พิมพ์ช่วงหน้าผิด: 0, 9, ก, 1--3", "แจ้งเตือนภาษาไทย บอกจำนวนหน้า ไม่สร้างไฟล์")
def test_079(win, make, said, tmp_path, monkeypatch):
    p = make("f.pdf", ["1"], ["2"])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a: (str(tmp_path / "o.pdf"), ""))
    dlg = ui.MergeDialog(win, [p, p])
    for bad in ("0", "9", "ก", "1--3"):
        said.clear()
        dlg.table.item(0, 2).setText(bad)
        dlg._merge()
        assert said and "มี 2 หน้า" in said[0], bad
    assert not (tmp_path / "o.pdf").exists()


@case(80, G, "พิมพ์แค่เครื่องหมายจุลภาค , ในช่องหน้าที่ใช้", "แจ้งว่าเลขหน้าไม่ถูกต้อง")
def test_080(win, make, said, tmp_path, monkeypatch):
    a, b = make("a.pdf", ["A"]), make("b.pdf", ["B"])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *x: (str(tmp_path / "o.pdf"), ""))
    dlg = ui.MergeDialog(win, [a, b])
    dlg.table.item(0, 2).setText(",")
    dlg._merge()
    n = Document(win.cat, tmp_path / "o.pdf").page_count if (tmp_path / "o.pdf").exists() else None
    assert said and "ไม่ถูกต้อง" in said[0], f"ไม่มีคำเตือน ไฟล์แรกถูกข้ามไปเงียบ ๆ ได้ไฟล์รวม {n} หน้า"


@case(81, G, "รวม PDF แนวตั้ง แนวนอน รูปภาพ และไฟล์ที่มีรหัสผ่าน", "รวมได้ครบ ขนาดหน้าเดิม")
def test_081(cat, make, raw, tmp_path):
    a = make("a.pdf", ["A"])
    doc = pymupdf.open()
    doc.new_page(width=842, height=595)
    doc.save(tmp_path / "l.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="u", owner_pw="o")
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 100, 50))
    pix.clear_with(90)
    pix.save(tmp_path / "i.png")
    merge([(a, "", None), (tmp_path / "l.pdf", "", "u"), (tmp_path / "i.png", "", None)], tmp_path / "m.pdf")
    d = Document(cat, tmp_path / "m.pdf")
    assert [round(d.geometry(i)[0]) for i in range(2)] == [595, 842] and d.page_count == 3


@case(82, G, "บันทึกไฟล์รวมทับไฟล์ต้นทาง", "ได้ไฟล์รวมที่สมบูรณ์")
def test_082(cat, make):
    a, b = make("a.pdf", ["A"]), make("b.pdf", ["B"])
    merge([(a, "", None), (b, "", None)], a)
    assert order(Document(cat, a)) == ["A", "B"]


@case(83, G, "รวมแบบฟอร์มเดียวกัน 2 ชุดที่กรอกค่าต่างกัน", "ค่าที่กรอกของแต่ละชุดยังถูกต้อง")
def test_083(cat, raw, tmp_path):
    def form(value):
        def draw(p):
            w = pymupdf.Widget()
            w.field_name, w.field_type, w.rect, w.field_value = "name", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(100, 100, 250, 120), value
            p.add_widget(w)
        return draw
    a, b = raw("a.pdf", form("Somchai")), raw("b.pdf", form("Malee"))
    merge([(a, "", None), (b, "", None)], tmp_path / "m.pdf")
    d = pymupdf.open(tmp_path / "m.pdf")
    got = [[w.field_value for w in p.widgets()] for p in d]
    assert got == [["Somchai"], ["Malee"]], got


G = "บันทึก"


@case(84, G, "แก้แล้วบันทึก จากนั้นตรวจโครงสร้างไฟล์ด้วย qpdf", "ไม่มีข้อผิดพลาดหรือคำเตือน")
def test_084(five, tmp_path):
    edit(five, "หน้า 1", "น้ำใจ Office")
    five.a_rotate.trigger()
    assert five.save() and not five.document.dirty
    r = subprocess.run(["qpdf", "--check", five.document.path], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


@case(85, G, "ดิสก์เต็มระหว่างบันทึก (จำลอง)", "ไฟล์เดิมไม่เสีย มีข้อความแจ้ง งานยังอยู่ ไม่มีไฟล์ขยะ")
def test_085(five, said, monkeypatch, tmp_path):
    before = five.document.path.read_bytes()
    edit(five, "หน้า 1", "ใหม่")
    def broken(*a, **k):
        with open(a[1], "wb") as f:
            f.write(b"half")
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pymupdf.Document, "save", broken)
    assert not five.save()
    assert said and "ไฟล์เดิมไม่ถูกเปลี่ยน" in said[0]
    assert five.document.path.read_bytes() == before and five.document.dirty and not list(tmp_path.glob("*.tmp"))


@case(86, G, "บันทึกแล้วตรวจว่าข้อความที่ลบไม่ค้างอยู่ในไฟล์", "ไม่พบข้อความเดิมในไฟล์")
def test_086(cat, raw, tmp_path):
    d = Document(cat, raw("s.pdf", lambda p: (p.insert_text((60, 100), "TOPSECRET-9981"), p.insert_text((60, 200), "public"))))
    d.delete_text(0, item(d, "TOPSECRET"))
    d.save(tmp_path / "o.pdf")
    doc = pymupdf.open(tmp_path / "o.pdf")
    blob = b"".join((doc.xref_stream(x) or b"") if doc.xref_is_stream(x) else b"" for x in range(1, doc.xref_length()))
    assert b"9981" not in blob and "TOPSECRET".encode().hex().encode() not in blob.lower()


@case(87, G, "ปิดโปรแกรมทั้งที่ยังไม่บันทึก: กดยกเลิก / ไม่บันทึก / บันทึก", "ทำตามปุ่มที่กดทุกแบบ")
def test_087(five, said):
    edit(five, "หน้า 1", "แก้ก่อนปิด")
    path = five.document.path
    said.answer = "ยกเลิก"
    assert not five.close() and five.isVisible()
    said.answer = "ไม่บันทึก"
    assert five.close() and "แก้ก่อนปิด" not in texts(Document(five.cat, path))
    five.show()
    said.answer = "บันทึก"
    assert five.close() and "แก้ก่อนปิด" in texts(Document(five.cat, path))


@case(88, G, "แก้และบันทึกไฟล์เดิม 20 รอบ", "ไฟล์ไม่บวมเกิน 2 เท่าของการแก้รอบแรก")
def test_088(cat, make, tmp_path):
    p, sizes = make("g.pdf", ["รอบ 0"]), []
    for i in range(1, 21):
        d = Document(cat, p)
        retype(d, item(d, "รอบ"), [Run(f"รอบ {i}")])
        d.save()
        sizes.append((tmp_path / "g.pdf").stat().st_size)
    assert sizes[-1] < 2 * sizes[0], f"{sizes[0] / 1024:.0f} KB เป็น {sizes[-1] / 1024:.0f} KB"


G = "พิมพ์"


def print_job(printer, document, pages):
    from pdfthai.printing.device import Device
    from pdfthai.printing.layout import OnePage
    from pdfthai.printing.pictures import PagePictures
    from pdfthai.printing.plan import Plan
    pictures = PagePictures(document)
    return printing.PrintJob(printer, pictures, Plan(OnePage(Device.paper_in(printer)), pages, pictures.sizes))


def paper(tmp_path):
    from PySide6.QtPrintSupport import QPrinter
    pr = QPrinter(QPrinter.PrinterMode.HighResolution)
    pr.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
    pr.setOutputFileName(str(tmp_path / "out.pdf"))
    return pr


@case(89, G, "พิมพ์หน้า 2-3 และ 5 ของเอกสาร", "ออก 3 หน้า เนื้อหาตรงกับหน้าจอ")
def test_089(five, tmp_path):
    five.run_print_job(print_job(paper(tmp_path), five.document, [1, 2, 4]))
    out = pymupdf.open(tmp_path / "out.pdf")
    assert out.page_count == 3 and "3 หน้า" in five.statusBar().currentMessage()
    for n, pno in enumerate((1, 2, 4)):
        want = five.document.doc[pno].get_pixmap(dpi=36, colorspace=pymupdf.csGRAY)
        got = out[n].get_pixmap(dpi=36, colorspace=pymupdf.csGRAY)
        assert abs(sum(255 - v for v in want.samples) - sum(255 - v for v in got.samples)) < 0.35 * sum(255 - v for v in want.samples)


@case(90, G, "พิมพ์เอกสารที่มีทั้งหน้าตั้ง หน้านอน และหน้าหมุน", "กระดาษหันตามแต่ละหน้า")
def test_090(five, tmp_path):
    five.document.rotate_pages([1, 3], 90)
    five.run_print_job(print_job(paper(tmp_path), five.document, [0, 1, 2, 3]))
    turns = printing.job.SYSTEM.turns_paper_while_printing      # on macOS the page turns on the paper instead
    assert [p.rect.width > p.rect.height for p in pymupdf.open(tmp_path / "out.pdf")] == [False, turns, False, turns]


@case(91, G, "ในหน้าต่างพิมพ์ เลือกระบุหน้า แล้วพิมพ์แค่ ,", "แจ้งว่าเลขหน้าไม่ถูกต้อง")
def test_091(five):
    dlg = printing.PrintDialog(five, five.document, 0, [])
    dlg.pages.scope.some.setChecked(True)
    for bad in ("", "9", "x", ","):
        dlg.pages.scope.ranges.setText(bad)
        dlg.pages.scope.changed.emit()
        assert "เลขหน้าไม่ถูกต้อง" in dlg.summary.text() and not dlg.go.isEnabled(), bad


@case(92, G, "กดพิมพ์เมื่อเครื่องไม่มีเครื่องพิมพ์ หรือไฟล์ห้ามพิมพ์", "แจ้งเตือน / ปุ่มพิมพ์กดไม่ได้")
def test_092(win, said, tmp_path, monkeypatch):
    src = pymupdf.open(DATA / "chrome.pdf")
    src.save(tmp_path / "np.pdf", encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw="o", user_pw="", permissions=int(pymupdf.PDF_PERM_MODIFY))
    win.load(str(tmp_path / "np.pdf"))
    assert not win.a_print.isEnabled()
    win.load(str(DATA / "chrome.pdf"))
    monkeypatch.setattr(printing, "printer_names", lambda: [])
    win.a_print.trigger()
    assert "ไม่พบเครื่องพิมพ์" in said[-1]


G = "หน้าตาโปรแกรม"


@case(93, G, "เมนู ปุ่ม และคำอธิบายเป็นภาษาไทย ตัวเลขเป็นอารบิก", "ไม่มีคำอังกฤษหลุด (ยกเว้น PDF ชื่อปุ่มลัด) ไม่มีเลขไทย")
def test_093(five):
    import re
    dlg, pr = ui.MergeDialog(five, []), printing.PrintDialog(five, five.document, 0, [])
    seen = [a.text() for a in five.actions()] + [a.toolTip() for a in five.actions()]
    for w in [five, dlg, pr]:
        for c in w.findChildren(QWidget):
            for name in ("text", "toolTip", "placeholderText"):
                f = getattr(c, name, None)
                if callable(f):
                    try:
                        seen.append(f())
                    except TypeError:
                        pass
    recent = {str(b.toolTip()) for b in five.findChildren(QWidget, "row")} | {b.text() for b in five.findChildren(QWidget, "row")}
    seen = [t.replace(NAME, "") for t in seen if t not in recent]  # file names are the person's own
    ok = r"PDF|Ctrl|Shift|Tab|Esc|Enter|F\d+|Windows|macOS|Nuttachat|Kumnerdpetch|Demo|Sarabun|Delete|Del|\bB\b|\bI\b|JPG|PNG|\d KB|np\.pdf|five\.pdf|chrome\.pdf"
    seen = [t for t in seen if t != "English"]  # a language goes by its own name on the switch
    print([t for t in seen if t and "pdf" in t])
    words = {m for t in seen if t and "/" not in t.replace("/ 5", "") for m in re.findall(r"[A-Za-z]{2,}", re.sub(ok, "", t))}
    fonts = {x for f in five.cat.families() for x in re.findall(r"[A-Za-z]{2,}", f)}
    assert not words - fonts, f"คำอังกฤษ: {sorted(words - fonts)}"
    assert not [t for t in seen if t and set(t) & set("๐๑๒๓๔๕๖๗๘๙")]


@case(94, G, "ชื่อผู้จัดทำ Nuttachat Kumnerdpetch", "เห็นในโปรแกรม แต่ไม่ติดไปในไฟล์ PDF")
def test_094(five, tmp_path):
    name = "Nuttachat Kumnerdpetch"
    five.show_home()
    assert any(name in w.text() and w.isVisible() for w in five.home.findChildren(QLabel))
    five.document.save(tmp_path / "o.pdf")
    d = pymupdf.open(tmp_path / "o.pdf")
    assert name not in d[0].get_text() + str(d.metadata)


@case(95, G, "ใช้บนจอเล็ก หน้าต่างกว้าง 1024 พิกเซล", "ปุ่มบนแถบเครื่องมือเห็นครบ ไม่ถูกซ่อน")
def test_095(five):
    five.resize(1024, 700)
    five.a_select.trigger()
    pump(100)
    assert five.width() <= 1024, f"หน้าต่างย่อได้แคบสุด {five.width()} พิกเซล"
    hidden = [b.text() for bar in (five.title_row, five.tab_row, five.ribbon._stack.currentWidget()) for b in bar.findChildren(QToolButton)
              if b.text() and b.isEnabled() and (not b.isVisible() or b.visibleRegion().isEmpty())]
    assert not hidden, f"ปุ่มที่หายไป: {hidden}"


G = "ความเร็ว"


@pytest.fixture(scope="module")
def big(tmp_path_factory, cat):
    one = pymupdf.open(DATA / "libreoffice.pdf")
    doc = pymupdf.open()
    for _ in range(500):
        doc.insert_pdf(one)
    p = tmp_path_factory.mktemp("big") / "big.pdf"
    doc.save(p, garbage=3, deflate=True)
    return str(p)


@case(96, G, "เปิดไฟล์ 500 หน้า และค้นหาทั้งไฟล์", "เปิดใน 5 วินาที ค้นหาใน 15 วินาที")
def test_096(win, big):
    t = time.time()
    win.load(big)
    opened = time.time() - t
    t = time.time()
    win.a_find.trigger()
    win.find.box.setText("ผู้ใหญ่")
    win.find._start()
    wait(lambda: not win.view._todo, 60)
    found = time.time() - t
    assert len(win.view.hits) == 1000
    assert opened < 5 and found < 15, f"เปิด {opened:.1f} วินาที ค้นหา {found:.1f} วินาที"


@case(97, G, "แก้ 1 บรรทัดในไฟล์ 500 หน้า", "เสร็จใน 2 วินาที")
def test_097(win, big):
    win.load(big)
    win.a_select.trigger()
    it = item(win.document, "กล้องถ่ายรูป")
    t = time.time()
    win.view._run(lambda: win.document.set_text(0, it, [[Run("กล้องใหม่")]], it.origin), "x")
    pump(0)
    spent = time.time() - t
    assert spent < 2, f"ใช้ {spent:.1f} วินาที"
