"""Small line icons drawn from SVG so they stay sharp on any display."""
from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

INK, ACCENT = "#3a474f", "#2b3fae"

_PATHS = {
    "open": '<path d="M3 19V5h6l2 3h9v3"/><path d="M3 19l3-8h16l-3 8z"/>',
    "save": '<path d="M4 4h13l3 3v13H4z"/><path d="M8 4v5h7V4M7 20v-7h10v7"/>',
    "merge": '<path d="M4 3h7v7H4zM4 14h7v7H4z"/><path class="a" d="M14 6.500h3v11h-3M17 12h4"/>',
    "undo": '<path d="M8 5L4 9l4 4"/><path d="M4 9h10a5 5 0 010 10H9"/>',
    "redo": '<path d="M16 5l4 4-4 4"/><path d="M20 9H10a5 5 0 000 10h5"/>',
    "edit": '<path d="M3 5h15M3 10h10M3 15h6"/><path class="a" d="M10.500 21l1-4.200 7-7a1.900 1.900 0 012.700 2.700l-7 7z"/>',
    "language": '<circle cx="12" cy="12" r="9"/><path class="a" d="M3 12h18M12 3c-5.500 5-5.500 13 0 18M12 3c5.500 5 5.500 13 0 18"/>',
    "text": '<path d="M5 7V4h14v3M12 4v16M9 20h6"/><path class="a" d="M19 14v6M16 17h6"/>',
    "highlight": '<path d="M9 14l-2-2 9-9 5 5-9 9-3-3zM7 12l-1 4-2 2h5l1.500-1.500"/><path class="a" d="M4 21h16"/>',
    "unmark": '<path d="M9 13l-2-2 8-8 5 5-8 8-3-3zM7 11l-1 4-2 2h5l1.500-1.500"/><path class="a" d="M15 16l5 5M20 16l-5 5"/>',
    "delete": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13"/><path class="a" d="M10 11v5M14 11v5"/>',
    "rotate": '<path d="M19 12a7 7 0 11-2-5"/><path d="M19 3v5h-5"/>',
    "blank": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 11v6M9 14h6"/>',
    "insert": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 10v7M9 14l3 3 3-3"/>',
    "extract": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 17v-7M9 13l3-3 3 3"/>',
    "read": '<path d="M12 6c-2-1.700-5-2-8-2v14c3 0 6 .3 8 2 2-1.700 5-2 8-2V4c-3 0-6 .3-8 2z"/><path class="a" d="M12 6v14"/>',
    "print": '<path d="M7 9V3h10v6"/><path d="M7 17H4V9h16v8h-3"/><path class="a" d="M7 14h10v7H7z"/>',
    "one page": '<path d="M5.500 2.500h13v19h-13z"/><path class="a" d="M9 7h6M9 11h6M9 15h4"/>',
    "several pages": '<path d="M5.500 2.500h13v19h-13z"/><path class="a" d="M12 2.500v19M5.500 12h13"/>',
    "booklet": '<path d="M12 6c-2.500-2-6-2.300-9.500-2.300v14.500c3.500 0 7 .3 9.500 2.300 2.500-2 6-2.300 9.500-2.300V3.700C18 3.700 14.500 4 12 6z"/><path class="a" d="M12 6v14.500"/>',
    "poster": '<path d="M4.500 2h6.500v9H4.500zM13 2h6.500v9H13zM4.500 13h6.500v9H4.500zM13 13h6.500v9H13z"/>',
    "previous": '<path d="M15 5l-7 7 7 7"/>',
    "next": '<path d="M9 5l7 7-7 7"/>',
    "find": '<circle cx="10.500" cy="10.500" r="6.500"/><path class="a" d="M15.500 15.500L21 21"/>',
    "full": '<path d="M4 9V4h5M15 4h5v5M20 15v5h-5M9 20H4v-5"/>',
    "watermark": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M8.500 18l7-7M8.500 13l2.500-2.500M13 18l2.500-2.500"/>',
    "split": '<path d="M5 3h9l5 5v3M5 3v8M5 15v6h14v-6"/><path class="a" d="M3 13h3M9 13h2.500M14.500 13h2.500M20 13h1"/>',
    "sign": '<path d="M3 16c3-1 6-9 4.500-11S4 10 7 14s4-3 5-3 0 3 1.500 3 2-2 3.500-2 1 1.500 4 1.500"/><path class="a" d="M4 20h16"/>',
    "lock": '<path d="M5 11h14v10H5zM8 11V7a4 4 0 018 0v4"/><path class="a" d="M12 15v2.500"/>',
    "stamp": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M12 11c-1.800 2.200-2.700 3.300-2.700 4.600a2.700 2.700 0 005.400 0c0-1.300-.9-2.400-2.700-4.600z"/>',
    "file": '<path d="M5 3h9l5 5v13H5z"/><path class="a" d="M14 3v5h5"/>',
    "pages": '<path d="M8 3h7l5 5v9H8z"/><path class="a" d="M4 7v14h11"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "wide": '<path d="M4 4v16M20 4v16"/><path class="a" d="M7.500 12h9M10 9l-3 3 3 3M14 9l3 3-3 3"/>',
    "whole": '<path d="M6 3h12v18H6z"/><path class="a" d="M12 7v10M9.500 9.500L12 7l2.500 2.500M9.500 14.500L12 17l2.500-2.500"/>',
    "close": '<path d="M6 6l12 12M18 6L6 18"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "down": '<path d="M12 5v14M6 13l6 6 6-6"/>',
}


def icon(name: str) -> QIcon:
    result = QIcon()
    looks = [(QIcon.Mode.Normal, QIcon.State.Off, INK, ACCENT), (QIcon.Mode.Disabled, QIcon.State.Off, "#b3bcb9", "#b3bcb9")]
    if name in ("read", "edit", "text", "highlight"):  # white on the filled button of the tool in use
        looks += [(mode, QIcon.State.On, "#ffffff", "#ffffff") for mode in (QIcon.Mode.Normal, QIcon.Mode.Active)]
    for mode, state, ink, accent in looks:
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
            result.addPixmap(pix, mode, state)
    return result
