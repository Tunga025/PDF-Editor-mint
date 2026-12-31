"""What the person adds to a page besides text: shapes, sticky notes, links, and entries in form fields."""
import pymupdf

from . import forms, pagelinks, remarks, shapes


class Additions:
    """The additions of one open document. Every change is one step that can be undone."""

    def __init__(self, document):
        self._document = document

    def _read(self, pno, name, reader):
        """What reader finds on a page, remembered until the document changes."""
        cache, key = self._document.cache, (pno, name)
        if key not in cache:
            with self._document.flat(pno) as page:
                cache[key] = reader(page)
        return cache[key]

    def _change(self, pno, work):
        with self._document.change(), self._document.flat(pno) as page:
            work(page)

    # -- shapes ----------------------------------------------------------

    def shapes(self, pno) -> list[shapes.Shape]:
        return self._read(pno, "shapes", shapes.read)

    def add_shape(self, pno, shape):
        self._change(pno, lambda page: shapes.add(page, shape))

    def move_shape(self, pno, shape, step):
        def move(page):
            shapes.remove(page, shape.xref)
            shapes.add(page, shape.moved(*step))
        self._change(pno, move)

    def remove_shape(self, pno, shape):
        self._change(pno, lambda page: shapes.remove(page, shape.xref))

    # -- sticky notes ----------------------------------------------------

    def remarks(self, pno) -> list[remarks.Remark]:
        return self._read(pno, "remarks", remarks.read)

    def add_remark(self, pno, point, text):
        self._change(pno, lambda page: remarks.add(page, point, text))

    def change_remark(self, pno, remark, text):
        self._change(pno, lambda page: remarks.change(page, remark.xref, text))

    def remove_remark(self, pno, remark):
        self._change(pno, lambda page: remarks.remove(page, remark.xref))

    # -- links -----------------------------------------------------------

    def add_link(self, pno, box, target):
        """Lead from box to a web address (words) or to a page (its number)."""
        kind = ({"kind": pymupdf.LINK_URI, "uri": target} if isinstance(target, str) else
                {"kind": pymupdf.LINK_GOTO, "page": target, "to": pymupdf.Point(0, 0)})
        self._change(pno, lambda page: page.insert_link({"from": pymupdf.Rect(box), **kind}))

    def remove_link(self, pno, box):
        def remove(page):
            for link in [link for link in pagelinks.read(page) if tuple(link["from"]) == tuple(box)]:
                page.delete_link(link)
        self._change(pno, remove)

    # -- form fields -----------------------------------------------------

    def has_fields(self) -> bool:
        """Whether the document is a form that can be filled in."""
        return bool(self._document.doc.is_form_pdf)

    def fields(self, pno) -> list[forms.Field]:
        return self._read(pno, "fields", forms.read)

    def fill(self, pno, field, value):
        with self._document.change():
            forms.fill(self._document.cat, self._document.doc, pno, field, value)
