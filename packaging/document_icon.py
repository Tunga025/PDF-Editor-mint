"""Makes the icons that PDF files get in the file manager: document.ico for Windows and document.icns for the Mac.

Run it after changing look/document.png: python packaging/document_icon.py
Small icons show only the page and a large "PDF", because the dog and the cat turn into a grey spot there.
"""
from pathlib import Path

from PIL import Image, ImageDraw

HERE = Path(__file__).parent
PICTURE = HERE / "look" / "document.png"
WINDOWS_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256)
MAC_SIZES = (16, 32, 64, 128, 256, 512, 1024)
LARGEST_SIMPLE = 32             # dots; above this the animals can be made out

PAGE = (118, 19, 906, 1005)     # the sheet inside the picture, which has empty edges
INSIDE = (176, 290, 848, 946)   # the part of the paper with the animals and the word
WORD = (340, 784, 690, 932)     # the word PDF
PAPER = (255, 255, 250, 255)
SIMPLE_WORD_WIDTH = 640


def simple(picture) -> Image.Image:
    """The page with nothing but the word, as large as the paper allows."""
    page = picture.copy()
    ImageDraw.Draw(page).rectangle(INSIDE, fill=PAPER)
    word = picture.crop(WORD)
    word = word.resize((SIMPLE_WORD_WIDTH, round(word.height * SIMPLE_WORD_WIDTH / word.width * 1.35)), Image.Resampling.LANCZOS)
    left = (PAGE[0] + PAGE[2] - word.width) // 2
    top = (INSIDE[1] + INSIDE[3] - word.height) // 2
    page.paste(word, (left, top))
    return page


def at_size(picture, size) -> Image.Image:
    """An icon of this size. The page fills its height, so that no dot is lost."""
    page = (simple(picture) if size <= LARGEST_SIMPLE else picture).crop(PAGE)
    width = round(size * page.width / page.height)
    icon = Image.new("RGBA", (size, size))
    icon.paste(page.resize((width, size), Image.Resampling.LANCZOS), ((size - width) // 2, 0))
    return icon


def with_few_colors(icon) -> Image.Image:
    """Takes much less room, which is scarce in the file for the Mac."""
    return icon.quantize(256, Image.Quantize.FASTOCTREE)


def save_icons(folder):
    picture = Image.open(PICTURE).convert("RGBA")
    for_windows = [at_size(picture, size) for size in reversed(WINDOWS_SIZES)]
    for_windows[0].save(folder / "document.ico", sizes=[icon.size for icon in for_windows], append_images=for_windows[1:])
    for_mac = [with_few_colors(at_size(picture, size)) for size in reversed(MAC_SIZES)]
    for_mac[0].save(folder / "document.icns", append_images=for_mac[1:])


if __name__ == "__main__":
    save_icons(HERE)
