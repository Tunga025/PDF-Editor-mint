"""Line icons: the pictures of the design, and a few more drawn in the same way. All can take any colour."""
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .theme import ART, ORANGE, PALE, SOFT

PICTURES = ART / "icons"
DRAWN = 96              # dots along the side of a picture
STROKE = 1.9
SIZES = (18, 24, 36, 48, 72, DRAWN)

# The names used in the program for the pictures of the design that are called something else there.
_FILES = {"open": "folder", "edit": "edittext", "text": "addtext", "delete": "trash", "blank": "plus", "find": "search",
          "stamp": "drop", "language": "globe", "insert": "insert file", "close": "x", "in": "zoomin", "out": "zoomout",
          "note": "comment"}

_PATHS = {
    "unmark": '<path d="M9 13l-2-2 8-8 5 5-8 8-3-3zM7 11l-1 4-2 2h5l1.500-1.500"/><path d="M15 16l5 5M20 16l-5 5"/>',
    "insert": '<path d="M5 3h9l5 5v13H5z"/><path d="M12 10v7M9 14l3 3 3-3"/>',
    "extract": '<path d="M5 3h9l5 5v13H5z"/><path d="M12 17v-7M9 13l3-3 3 3"/>',
    "read": '<path d="M12 6c-2-1.700-5-2-8-2v14c3 0 6 .3 8 2 2-1.700 5-2 8-2V4c-3 0-6 .3-8 2z"/><path d="M12 6v14"/>',
    "one page": '<path d="M5.500 2.500h13v19h-13z"/><path d="M9 7h6M9 11h6M9 15h4"/>',
    "several pages": '<path d="M5.500 2.500h13v19h-13z"/><path d="M12 2.500v19M5.500 12h13"/>',
    "booklet": '<path d="M12 6c-2.500-2-6-2.300-9.500-2.300v14.500c3.500 0 7 .3 9.500 2.300 2.500-2 6-2.300 9.500-2.300V3.700C18 3.700 14.500 4 12 6z"/><path d="M12 6v14.500"/>',
    "poster": '<path d="M4.500 2h6.500v9H4.500zM13 2h6.500v9H13zM4.500 13h6.500v9H4.500zM13 13h6.500v9H13z"/>',
    "previous": '<path d="M15 5l-7 7 7 7"/>',
    "next": '<path d="M9 5l7 7-7 7"/>',
    "full": '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    "watermark": '<path d="M5 3h9l5 5v13H5z"/><path d="M8.500 18l7-7M8.500 13l2.500-2.500M13 18l2.500-2.500"/>',
    "minus": '<path d="M5 12h14"/>',
    "wide": '<path d="M4 4v16M20 4v16"/><path d="M7.500 12h9M10 9l-3 3 3 3M14 9l3 3-3 3"/>',
    "whole": '<path d="M6 3h12v18H6z"/><path d="M12 7v10M9.500 9.500L12 7l2.500 2.500M9.500 14.500L12 17l2.500-2.500"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
    "arrow": '<path d="M5 19L19 5M10 5h9v9"/>',
    "line": '<path d="M5 19L19 5"/>',
    "square": '<path d="M4 6h16v12H4z"/>',
    "circle": '<ellipse cx="12" cy="12" rx="9" ry="7"/>',
    "field": '<path d="M3 8h18v9H3z"/><path d="M7 10.500v4"/>',
    "calendar": '<path d="M4 6h16v14H4zM4 10.500h16M8 3.500v4M16 3.500v4"/>',
    "pen": '<path d="M4 20l1.200-4.800L16 4.500a2.100 2.100 0 013 3L8.500 18.500z"/><path d="M14 6.500l3 3"/>',
    "insert file": '<path d="M5 3h9l5 5v13H5z"/><path d="M12 10v7M9 14l3 3 3-3"/>',
    "contents": '<path d="M4 6h3M10 6h10M4 12h3M10 12h10M4 18h3M10 18h10"/>',
    "heart": '<path d="M12 20C6 15.500 3 12.500 3 8.800A4.800 4.800 0 0112 6.600 4.800 4.800 0 0121 8.800C21 12.500 18 15.500 12 20z"/>',
    "spacing": '<path d="M10 6h10M10 12h10M10 18h10M5 5v14M3 7.500L5 5l2 2.500M3 16.500L5 19l2-2.500"/>',
}


@lru_cache(maxsize=None)
def _shape(name) -> QPixmap:
    """The icon in black, at its largest."""
    name = _FILES.get(name, name)
    path: Path = PICTURES / f"{name}.png"
    if path.exists():
        return QPixmap(str(path))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#000" '
           f'stroke-width="{STROKE}" stroke-linecap="round" stroke-linejoin="round">{_PATHS[name]}</svg>')
    picture = QPixmap(DRAWN, DRAWN)
    picture.fill(Qt.GlobalColor.transparent)
    painter = QPainter(picture)
    QSvgRenderer(QByteArray(svg.encode())).render(painter)
    painter.end()
    return picture


def tinted(name, color, size) -> QPixmap:
    """The icon in a colour, size dots wide."""
    picture = _shape(name).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    painter = QPainter(picture)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(picture.rect(), QColor(color))
    painter.end()
    return picture


@lru_cache(maxsize=None)
def icon(name: str, color=SOFT, chosen=ORANGE) -> QIcon:
    """The icon in its usual colour, in another one while its button is chosen, and pale while the button can't be used."""
    result = QIcon()
    looks = ((QIcon.Mode.Normal, QIcon.State.Off, color), (QIcon.Mode.Normal, QIcon.State.On, chosen),
             (QIcon.Mode.Active, QIcon.State.On, chosen), (QIcon.Mode.Disabled, QIcon.State.Off, PALE),
             (QIcon.Mode.Disabled, QIcon.State.On, PALE))
    for mode, state, ink in looks:
        for size in SIZES:
            result.addPixmap(tinted(name, ink, size), mode, state)
    return result


