"""Puts together the picture behind the installer's pages, at 250 %. cover.c makes it smaller to fit the screen."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

LOOK = Path(__file__).resolve().parent / "look"
SCALE = 2.5
LOGO, SMALL_LOGO = (352, 62, 108), (19, 15, 30)  # places and sides in dots at 100 %
CURVE = ((475, 163), (560, 148), (655, 163))  # start, control point and end of the line under the name
NAME_PLACE, NAME_SIZE = (477, 111), 32   # where its first letter stands
INK, ORANGE = "#23272e", "#f58310"
CURVE_COLOR, SHADOW_COLOR = "#FFB03C", (240, 110, 10)


def dots(length):
    return round(length * SCALE)


def picture(name):
    return Image.open(LOOK / f"{name}@250.png").convert("RGBA")


def shadow_of(shape, place, size):
    """A soft orange shadow, a little below the shape."""
    alpha = Image.new("L", size)
    alpha.paste(shape.getchannel("A").point(lambda value: value * 38 // 100), (place[0], place[1] + dots(5)))
    shadow = Image.new("RGBA", size, SHADOW_COLOR)
    shadow.putalpha(alpha.filter(ImageFilter.GaussianBlur(dots(6))))
    return shadow


def curved_line(size):
    """Drawn four times as large, for smooth edges."""
    fine = 4
    line = Image.new("L", (size[0] * fine, size[1] * fine))
    draw = ImageDraw.Draw(line)
    radius = SCALE * fine
    for step in range(1001):
        t = step / 1000
        x, y = (SCALE * fine * ((1 - t) ** 2 * a + 2 * t * (1 - t) * b + t * t * c) for a, b, c in zip(*CURVE))
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=255)
    colored = Image.new("RGBA", size, CURVE_COLOR)
    colored.putalpha(line.resize(size, Image.Resampling.BOX))
    return colored


def wordmark(name, size):
    """The program's name in large letters, its last word in orange."""
    font = ImageFont.truetype(LOOK / "Anuphan-SemiBold.ttf", dots(NAME_SIZE))
    start, _, last = name.rpartition(" ")
    mark = Image.new("RGBA", size)
    draw, (x, y) = ImageDraw.Draw(mark), map(dots, NAME_PLACE)
    draw.text((x, y), start + " ", INK, font, anchor="ls")
    draw.text((x + font.getlength(start + " "), y), last, ORANGE, font, anchor="ls")
    return mark


def save_backdrop(path, name):
    backdrop, logo = picture("window-background"), picture("logo-tile")
    place = dots(LOGO[0]), dots(LOGO[1])
    small = logo.resize((dots(SMALL_LOGO[2]),) * 2, Image.Resampling.LANCZOS)
    backdrop.alpha_composite(shadow_of(logo, place, backdrop.size))
    backdrop.alpha_composite(logo, place)
    backdrop.alpha_composite(small, (dots(SMALL_LOGO[0]), dots(SMALL_LOGO[1])))
    backdrop.alpha_composite(wordmark(name, backdrop.size))
    backdrop.alpha_composite(curved_line(backdrop.size))
    backdrop.convert("RGB").save(path)
