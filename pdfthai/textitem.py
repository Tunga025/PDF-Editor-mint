"""A piece of text on a page as the person chooses it."""
from dataclasses import dataclass, field
from enum import IntEnum


UNREADABLE = "\ufffd"   # stands for a letter that a file does not name


class Unit(IntEnum):
    """How much text a click chooses."""
    LINE = 0
    PARAGRAPH = 1
    WORD = 2


@dataclass
class TextItem:
    """A piece of text on a page: a word, a line, or a paragraph of several lines."""
    bbox: tuple                 # unrotated page coordinates
    origin: tuple               # baseline start of the first line
    direction: tuple
    lines: list                 # [[Run, ...], ...]
    strips: list                # Strip objects that tell which glyphs belong to this item
    substituted: tuple = ()     # original font names that are not available here
    leading: float = 0.0
    indent: float = 0.0         # extra space before the first line of a paragraph
    width: float = 0.0          # wrap width; 0 for a single line
    paragraphs: list = field(default_factory=list)
    hidden: bool = False        # the letters that are seen belong to a picture
    inked: bool = False         # whether hidden text has got the colour of those letters
    justified: float = 0.0      # width that the lines fill, 0 when not justified
    seen: tuple = ()            # the part of bbox that is not cut off, empty when nothing is seen
    note: int = 0               # the xref of the form field or note that holds the text, 0 for the page itself
    unit: Unit = Unit.LINE
    rest: object = None         # for a word: gives what follows it in its line, None at the end of the line
    places: list = field(default_factory=list)  # for letters read from a picture: the boxes around their ink
    read: object = None         # for such letters: gives the scans.ReadLine that they are after a move by (x, y)

    @property
    def is_unreadable(self) -> bool:
        """Whether the file does not say which letters these are."""
        return UNREADABLE in self.text

    def is_same(self, other) -> bool:
        """Whether other, perhaps from another reading of the page, is this very text."""
        return other is not None and self.origin == other.origin and self.text == other.text

    @property
    def text(self) -> str:
        return "\n".join("".join(r.text for r in line) for line in self.lines)


def around(boxes) -> tuple:
    """The box around all boxes."""
    if not boxes:
        return ()
    return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
