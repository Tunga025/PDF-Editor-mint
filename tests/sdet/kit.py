from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from pdfthai.document import Document

DATA = Path(__file__).resolve().parents[1] / "data"


def case(number, group, title, expected):
    def mark(f):
        f.case = {"id": f"TC-{number:03d}", "group": group, "title": title, "expected": expected}
        return f
    return mark


def pump(ms=30):
    QApplication.processEvents()
    QTest.qWait(ms)


def wait(done, seconds=8, what="รอผลนานเกินกำหนด"):
    for _ in range(int(seconds * 100)):
        QApplication.processEvents()
        if done():
            return
        QTest.qWait(10)
    raise AssertionError(what)


def spot(w, x, y, page=0):
    return w.view.mapFromScene(w.view.pages[page].mapToScene(QPointF(x, y)))


def click(w, x, y, page=0, twice=False):
    act = QTest.mouseDClick if twice else QTest.mouseClick
    act(w.view.viewport(), Qt.MouseButton.LeftButton, pos=spot(w, x, y, page))


def drag(w, a, b):
    port = w.view.viewport()
    QTest.mousePress(port, Qt.MouseButton.LeftButton, pos=a)
    QTest.mouseMove(port, a + QPoint(15, 15))
    QTest.mouseMove(port, (a + b) / 2)
    QTest.mouseMove(port, b)
    QTest.mouseRelease(port, Qt.MouseButton.LeftButton, pos=b)


def texts(d, p=0):
    return [i.text for i in d.text_items(p)]


def item(d, text, p=0, paragraphs=False):
    found = [i for i in d.text_items(p, paragraphs) if text in i.text]
    assert found, f"ไม่พบข้อความ {text!r} ในหน้า {p + 1} พบแต่ {texts(d, p)}"
    return found[0]


def retype(d, it, runs, p=0):
    d.set_text(p, it, [runs], it.origin, it.direction)


def edit(w, old, new, page=0):
    """Double-click a line, select all, type the new text and click Done."""
    it = item(w.document, old, page)
    x, y = (it.bbox[0] + it.bbox[2]) / 2, (it.bbox[1] + it.bbox[3]) / 2
    if not w.a_select.isChecked():
        w.a_select.trigger()
    click(w, x, y, page)
    assert w.view.selection and w.view.selection[1].text == it.text, "คลิกแล้วไม่ได้เลือกข้อความที่ต้องการ"
    click(w, x, y, page, twice=True)
    assert w.view.editor, "ดับเบิลคลิกแล้วไม่เปิดกล่องแก้ไข"
    cur = w.view.editor.textCursor()
    cur.select(cur.SelectionType.Document)
    w.view.editor.setTextCursor(cur)
    w.view.editor.insert_plain(new)
    w.done.click()


def pixels(d, p=0, scale=1, clip=None):
    return d.render(p, scale, clip)[3]


def dark(d, clip, p=0, level=140):
    """How many dark pixels a region holds."""
    data = pixels(d, p, 2, clip)
    return sum(1 for i in range(0, len(data), 3) if data[i] < level)


def reopen(d, tmp_path, name="again.pdf"):
    d.save(tmp_path / name)
    return Document(d.cat, tmp_path / name)
