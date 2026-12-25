"""Small line icons drawn from SVG so they stay sharp on any display."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

INK, ACCENT = "#28374a", "#c8452f"

_PATHS = {
    "open": '<path d="M3 19V5h6l2 3h9v3"/><path d="M3 19l3-8h16l-3 8z"/>',
    "save": '<path d="M4 4h13l3 3v13H4z"/><path d="M8 4v5h7V4M7 20v-7h10v7"/>',
    "merge": '<path d="M4 3h7v7H4zM4 14h7v7H4z"/><path class="a" d="M14 6.500h3v11h-3M17 12h4"/>',
    "undo": '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5 5 0 010 10H9"/>',
    "redo": '<path d="M16 5l4 4-4 4"/><path d="M20 9H10a5 5 0 000 10h5"/>',
    "select": '<path d="M6 3l12 10-5.500.8L16 20l-2.500 1-3-6.300L6 18z"/>',
    "text": '<path d="M5 7V4h14v3M12 4v16M9 20h6"/><path class="a" d="M19 14v6M16 17h6"/>',
    "erase": '<path d="M9 19l-5-5L14 4l6 6-9 9z"/><path d="M9 9l6 6"/><path class="a" d="M9 20h12"/>',
    "delete": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/><path class="a" d="M10 11v5M14 11v5"/>',
    "rotate": '<path d="M19 12a7 7 0 11-2-5"/><path d="M19 3v5h-5"/>',
    "blank": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 11v6M9 14h6"/>',
    "insert": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 10v7M9 14l3 3 3-3"/>',
    "extract": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 17v-7M9 13l3-3 3 3"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
}


def icon(name: str) -> QIcon:
    result = QIcon()
    for mode, ink, accent in ((QIcon.Mode.Normal, INK, ACCENT), (QIcon.Mode.Disabled, "#b4bcc6", "#b4bcc6")):
        body = _PATHS[name].replace('class="a"', f'stroke="{accent}"')
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{ink}" '
               f'stroke-width="1.700" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')
        renderer = QSvgRenderer(QByteArray(svg.encode()))
        for size in (20, 24, 40, 48, 72):
            pix = QPixmap(size, size)
            pix.fill(Qt.GlobalColor.transparent)
            painter = QPainter(pix)
            renderer.render(painter)
            painter.end()
            result.addPixmap(pix, mode)
    return result
