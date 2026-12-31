"""The links of a page, each in the place where the page shows it now."""
import pymupdf

from .pagenotes import numbers


def read(page) -> list[dict]:
    """page.get_links() with each "from" as insert_link takes it.

    PyMuPDF keeps the places from when the page was loaded, so they are wrong once the rotation is switched off.
    """
    links = page.get_links()
    for link in links:
        link["from"] = _place(page, link)
    return links


def _place(page, link) -> pymupdf.Rect:
    corners = numbers(page.parent, link["xref"], "Rect", (0, 0, 0, 0)) if link.get("xref") else (0, 0, 0, 0)
    if not any(corners):
        return link["from"]
    return (pymupdf.Rect(corners).normalize() * page.transformation_matrix).normalize()
