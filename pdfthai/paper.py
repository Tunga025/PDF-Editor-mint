"""Taking the paper out of a picture of a signature, and all that lies around the paper."""
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage, QPainter

from . import inkparts
from .ruling import DARK, LIGHT, Box

PAPER_MAP = 240         # dots along the longer side of the small picture that shows only the paper
THICKEST_LINE = 9       # dots in that small picture; half the width of ink that is told from a shadow
PAPER_EDGE = 3          # dots in that small picture; what lies so near to the edge of the paper is its shadow
DARKEST_PAPER = 0.28    # a part of the light of the paper; whatever is darker is no shadow
OTHER_COLOR = 0.045     # the part of red, green or blue in all the light; more difference is not paper
INK, NO_INK = 110, 200  # shades of evenly lit ink, on white paper
FAINTEST_INK = 185
SPECK = 0.02            # a part of the ink of the largest piece
STROKE = 0.25           # a part of the length of the largest piece; longer ones are never specks
PALEST = 100            # how solid the clearest dot of a piece is at least, from 0 to 255
QUIET = 12              # shades; grain that is stronger could be taken for ink
MOST_SMOOTHING = 4      # dots that are made one, at most, to be rid of grain
MOST_MARKS = 60         # pieces; no signature has more dots and marks, so most of the small ones are grain
ABOVE_GRAIN = 10        # times the ink of the larger pieces of grain; what has more is a dot of the signature
FAR = 0.2               # a part of the size of the signature


def trimmed(image: QImage) -> QImage | None:
    """The image without its empty edges, or None when nothing is drawn on it."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    stride, data = image.bytesPerLine(), bytes(image.constBits())
    rows = [data[y * stride + 3:(y + 1) * stride:4] for y in range(image.height())]  # how solid each dot is
    used = [y for y, row in enumerate(rows) if any(row)]
    if not used:
        return None
    left = min(len(rows[y]) - len(rows[y].lstrip(b"\0")) for y in used)
    right = max(len(rows[y].rstrip(b"\0")) for y in used)
    return image.copy(QRect(left, used[0], right - left, used[-1] - used[0] + 1))


def _spread(gray: bytes, width: int, height: int, reach: int, pick) -> bytes:
    """Give every dot the lightest (pick is max) or darkest (min) shade within reach of it."""
    def along(data, length):
        lines = (data[at:at + length] for at in range(0, len(data), length))
        return b"".join(bytes(pick(line[max(0, x - reach):x + reach + 1]) for x in range(length)) for line in lines)

    def turned(data, length):
        return b"".join(data[x::length] for x in range(length))

    across = along(gray, width)
    return turned(along(turned(across, width), height), height)


def _small(image: QImage) -> QImage:
    return image.scaled(PAPER_MAP, PAPER_MAP, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _bare_paper(gray: QImage) -> QImage:
    """The paper as it would look without the ink, shadows included.

    Lines of ink are thin: when the light dots grow they cover the ink, and when the dark
    ones grow back by as much, the shadows stand where they were and the ink is gone.
    """
    small = _small(gray).convertToFormat(QImage.Format.Format_Grayscale8)
    width, height, stride = small.width(), small.height(), small.bytesPerLine()
    data = bytes(small.constBits())
    shades = b"".join(data[y * stride:y * stride + width] for y in range(height))
    lightest = sorted(shades)[len(shades) * 7 // 10]
    paper = _spread(_spread(shades, width, height, THICKEST_LINE, max), width, height, THICKEST_LINE, min)
    paper = bytes(max(shade, lightest * 2 // 5) for shade in paper)  # a large blot of ink is not a shadow
    picture = QImage(paper, width, height, width, QImage.Format.Format_Grayscale8)
    return picture.scaled(gray.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _on_white(image: QImage) -> QImage:
    whole = QImage(image.size(), QImage.Format.Format_RGB32)
    whole.fill(Qt.GlobalColor.white)
    painter = QPainter(whole)
    painter.drawImage(0, 0, image)
    painter.end()
    return whole


def _evenly_lit(image: QImage) -> QImage:
    """The picture in grey with the light of the paper divided out, so that all of the paper is white.

    Pictures taken in the dark are full of grain. They are smoothed, but no more than it takes.
    """
    gray = _on_white(image).convertToFormat(QImage.Format.Format_Grayscale8)
    light = _bare_paper(gray).convertToFormat(QImage.Format.Format_RGB32)
    light.invertPixels()
    even = _divided(gray, light)
    for dots in range(2, MOST_SMOOTHING + 1):
        if _grain(_rows(even)) <= QUIET:
            break
        even = _divided(_smoothed(gray, dots), light)
    return even


def _divided(gray: QImage, inverted_light: QImage) -> QImage:
    even = gray.convertToFormat(QImage.Format.Format_RGB32)
    painter = QPainter(even)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_ColorDodge)  # divides by the inverse
    painter.drawImage(0, 0, inverted_light)
    painter.end()
    return even.convertToFormat(QImage.Format.Format_Grayscale8)


def _smoothed(gray: QImage, dots: int) -> QImage:
    exact, smooth = Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation
    few = gray.scaled(max(1, gray.width() // dots), max(1, gray.height() // dots), exact, smooth)
    return few.scaled(gray.size(), exact, smooth)


def _grain(even: bytes) -> int:
    """How much the shades of the paper differ from dot to dot. Ink covers too little of a picture to count."""
    return _shade_at(even, 1 / 2) - _shade_at(even, 1 / 6)


def _shade_at(even: bytes, part: float) -> int:
    """The shade that this part of all dots are darker than, or as dark as."""
    left = part * len(even)
    for shade in range(256):
        left -= even.count(shade)
        if left <= 0:
            return shade
    return 255


def _outside(image: QImage) -> QImage | None:
    """What isn't paper, such as the table under it, as white dots in a small picture. None when there is only paper."""
    small = _small(_on_white(image)).convertToFormat(QImage.Format.Format_RGB888)
    width, height, stride = small.width(), small.height(), small.bytesPerLine()
    data = bytes(small.constBits())
    dots = [(data[at], data[at + 1], data[at + 2]) for y in range(height) for at in range(y * stride, y * stride + 3 * width, 3)]
    lights = [sum(dot) + 1 for dot in dots]
    bright = sorted(lights)[len(lights) * 7 // 10]
    paper = [dot for dot, light in zip(dots, lights) if light >= bright]
    whole = sum(map(sum, paper)) + 1
    red, green = (sum(dot[n] for dot in paper) / whole for n in (0, 1))
    like = bytes(255 * (light > DARKEST_PAPER * bright and abs(dot[0] / light - red) < OTHER_COLOR and abs(dot[1] / light - green) < OTHER_COLOR)
                 for dot, light in zip(dots, lights))
    like = _spread(_spread(like, width, height, THICKEST_LINE, max), width, height, THICKEST_LINE, min)  # ink lies on paper
    others = [part for part in inkparts.parts(like, width, Box(0, 0, width, height)) if _touches_edge(part.box, width, height)]
    if not others:
        return None
    mask = bytearray(width * height)
    for y, first, end in (run for part in others for run in part.runs):
        mask[y * width + first:y * width + end] = b"\xff" * (end - first)
    mask = _spread(bytes(mask), width, height, PAPER_EDGE, max)
    return QImage(mask, width, height, width, QImage.Format.Format_Grayscale8).copy()


def _touches_edge(box, width, height) -> bool:
    return not (box.x0 and box.y0) or box.x1 == width or box.y1 == height


def _solidity(even: bytes) -> bytes:
    """How solid to draw each shade: from ink to nothing well below white, so that edges stay smooth.

    A faint pen counts as ink too, so its lines don't become paler still.
    """
    count = [even.count(shade) for shade in range(NO_INK)]
    darkest = sum(count) // 4
    typical = next((shade for shade in range(NO_INK) if sum(count[:shade + 1]) > darkest), 0)
    ink = min(FAINTEST_INK, max(INK, typical + (NO_INK - typical) // 4))
    return bytes(min(255, max(0, (NO_INK - shade) * 255 // (NO_INK - ink))) for shade in range(256))


def _only_signature(solid: bytes, width: int, height: int, away: bytes) -> bytes:
    """Take away what isn't part of the signature: dirt, what is left of printed lines, and things that lie across the edge
    of the paper, such as a pen. away has a white dot wherever there is no paper."""
    pieces = inkparts.parts(solid.translate(_IS_INK), width, Box(0, 0, width, height))
    pieces = [piece for piece in pieces if _is_clear(piece, solid, width)]
    told = [(piece, _reaches(piece, away, width, height)) for piece in pieces]
    longest = max((_length(piece.box) for piece, is_crossing in told if not is_crossing), default=0)
    kept = _near_the_largest([piece for piece, is_crossing in told if not is_crossing or _length(piece.box) > longest])
    left = bytearray(len(solid))
    for y, first, end in (run for piece in kept for run in piece.runs):
        left[y * width + first:y * width + end] = solid[y * width + first:y * width + end]
    return bytes(left)


def _reaches(piece, away, width, height) -> bool:
    """Whether a piece touches what isn't paper."""
    if not away:
        return False
    return any(0xFF in away[row * width + max(0, first - 2):row * width + end + 2]
               for y, first, end in piece.runs for row in (max(0, y - 2), min(height - 1, y + 2)))


def _is_clear(piece, solid, width) -> bool:
    return any(max(solid[y * width + first:y * width + end]) > PALEST for y, first, end in piece.runs)


def _near_the_largest(pieces) -> list:
    """The large pieces, and the small ones that aren't far from them, such as dots and marks."""
    if len(pieces) < 2:
        return pieces
    amounts = [sum(end - first for _, first, end in piece.runs) for piece in pieces]
    most = max(amounts)
    longest = max(_length(piece.box) for piece, amount in zip(pieces, amounts) if amount > 0.5 * most)
    large = [piece for piece, amount in zip(pieces, amounts)
             if amount > SPECK * most or _length(piece.box) > STROKE * longest]
    grain = ABOVE_GRAIN * sorted(amounts)[len(amounts) * 19 // 20] if len(pieces) > MOST_MARKS else 0
    main = [piece.box for piece in large]
    x0, y0, x1, y1 = min(b.x0 for b in main), min(b.y0 for b in main), max(b.x1 for b in main), max(b.y1 for b in main)
    room = round(FAR * max(x1 - x0, y1 - y0))
    return large + [piece for piece, amount in zip(pieces, amounts)
                    if grain < amount <= SPECK * most and _length(piece.box) <= STROKE * longest
                    and piece.box.x0 < x1 + room and piece.box.x1 > x0 - room
                    and piece.box.y0 < y1 + room and piece.box.y1 > y0 - room]


def _length(box) -> int:
    return max(box.x1 - box.x0, box.y1 - box.y0)


_IS_INK = LIGHT + DARK * 255    # nothing at all is light, whatever is drawn is dark


def _rows(image: QImage) -> bytes:
    """The dots of a grey picture without the filling at the end of its rows."""
    data, stride, width = bytes(image.constBits()), image.bytesPerLine(), image.width()
    return b"".join(data[y * stride:y * stride + width] for y in range(image.height()))


def without_paper(image: QImage) -> QImage:
    """Leave only the ink of a photographed or scanned signature, see-through everywhere else."""
    image = image.convertToFormat(QImage.Format.Format_ARGB32)
    width, height = image.width(), image.height()
    outside = _outside(image)
    even = _rows(_evenly_lit(image))
    away = b""
    if outside is not None:
        away = _rows(outside.scaled(image.size(), Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation))
        even = bytes(map(max, even, away))
    solid = _only_signature(even.translate(_solidity(even)), width, height, away)
    data, stride = bytearray(image.constBits()), image.bytesPerLine()
    for y in range(height):
        dots = slice(y * stride + 3, y * stride + 4 * width, 4)
        data[dots] = bytes(map(min, data[dots], solid[y * width:(y + 1) * width]))
    return QImage(bytes(data), width, height, stride, QImage.Format.Format_ARGB32).copy()
