"""How the pages of a document go on paper. Everything is measured in points, from the upper left corner."""
from dataclasses import dataclass, replace
from enum import Enum

CM = 72 / 2.54
CELL_GAP = 8        # white around each page when several share a side
TOLERANCE = 1       # a page this little larger than the paper still counts as the same size


class Direction(Enum):
    AUTO = "auto"
    TALL = "tall"
    WIDE = "wide"


class Fit(Enum):
    FILL = "fill"          # as large as the paper allows
    SHRINK = "shrink"      # only pages larger than the paper get smaller
    ACTUAL = "actual"
    OWN = "own"            # a percentage


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    width: float
    height: float


@dataclass(frozen=True)
class Paper:
    """A sheet of paper. Printers can't print on the edges, which are the same left and right, and at top and bottom."""
    width: float
    height: float
    edge_x: float = 0
    edge_y: float = 0
    turned: bool = False    # lies on its side, compared with how the printer describes this paper

    @property
    def wide(self):
        return self.width > self.height

    @property
    def printable(self):
        return Box(self.edge_x, self.edge_y, self.width - 2 * self.edge_x, self.height - 2 * self.edge_y)

    def facing(self, wide):
        """The same paper, lying (wide) or standing."""
        if self.wide == wide:
            return self
        return Paper(self.height, self.width, self.edge_y, self.edge_x, not self.turned)


@dataclass(frozen=True)
class Place:
    """One page on a side of paper. Only what falls inside the area is printed."""
    page: int
    area: Box
    x: float         # where the upper left corner of the page is, also when that is outside the area
    y: float
    scale: float
    framed: bool = False


@dataclass(frozen=True)
class Side:
    """One side of a sheet of paper."""
    paper: Paper
    places: tuple = ()
    folded: bool = False


def _fit(size, area):
    return min(area.width / size[0], area.height / size[1])


def _fitted(page, size, area, framed=False):
    """The page as large as the area allows, in the middle of it."""
    scale = _fit(size, area)
    width, height = size[0] * scale, size[1] * scale
    box = Box(area.x + (area.width - width) / 2, area.y + (area.height - height) / 2, width, height)
    return Place(page, box, box.x, box.y, scale, framed)


def _is_wide(size):
    return size[0] > size[1]


@dataclass(frozen=True)
class Layout:
    """A way to put pages on paper. Each kind answers sides() in its own way."""
    paper: Paper
    direction: Direction = Direction.AUTO

    sides_in_view = 1       # so many sides belong together and are looked at together
    needs_both_sides = False
    one_sided = False

    def sides(self, pages, sizes) -> list[Side]:
        """pages: numbers from 0, in the order to print. sizes: (width, height) of every page of the document, upright."""
        raise NotImplementedError

    def _paper_for(self, wide):
        """The paper as the person wants it, or as suits when that is left to the program."""
        if self.direction is not Direction.AUTO:
            wide = self.direction is Direction.WIDE
        return self.paper.facing(wide)


@dataclass(frozen=True)
class OnePage(Layout):
    """Each page on a side of its own."""
    fit: Fit = Fit.FILL
    percent: int = 100

    def sides(self, pages, sizes):
        return [self._side(page, sizes[page]) for page in pages]

    def _side(self, page, size):
        paper = self._paper_for(_is_wide(size))
        scale = self._scale(size, paper)
        x, y = (paper.width - size[0] * scale) / 2, (paper.height - size[1] * scale) / 2
        return Side(paper, (Place(page, paper.printable, x, y, scale),))

    def _scale(self, size, paper):
        too_large = size[0] > paper.width + TOLERANCE or size[1] > paper.height + TOLERANCE
        if self.fit is Fit.FILL or (self.fit is Fit.SHRINK and too_large):
            return _fit(size, paper.printable)
        return self.percent / 100 if self.fit is Fit.OWN else 1


@dataclass(frozen=True)
class SeveralPages(Layout):
    """Smaller pages, several on each side, from left to right and then down."""
    count: int = 4
    framed: bool = True

    CHOICES = (2, 4, 6, 9)
    _LONG_WAY = {2: 2, 4: 2, 6: 3, 9: 3}    # pages along the long edge of the paper

    def sides(self, pages, sizes):
        paper = self._paper_for(wide=self.count in (2, 6))
        cells = self._cells(paper)
        groups = [pages[n:n + self.count] for n in range(0, len(pages), self.count)]
        return [Side(paper, tuple(_fitted(page, sizes[page], cell, self.framed) for page, cell in zip(group, cells)))
                for group in groups]

    def _cells(self, paper):
        along = self._LONG_WAY[self.count]
        across = self.count // along
        columns, rows = (along, across) if paper.wide else (across, along)
        area = paper.printable
        width, height = area.width / columns, area.height / rows
        return [Box(area.x + column * width + CELL_GAP, area.y + row * height + CELL_GAP, width - 2 * CELL_GAP, height - 2 * CELL_GAP)
                for row in range(rows) for column in range(columns)]


@dataclass(frozen=True)
class Booklet(Layout):
    """Two pages on each side, in such an order that the folded stack of sheets reads as a book."""
    bound_right: bool = False

    needs_both_sides = True

    def sides(self, pages, sizes):
        paper = self.paper.facing(wide=True)
        halves = self._halves(paper)
        return [Side(paper, tuple(_fitted(page, sizes[page], half) for page, half in zip(pair, halves) if page is not None), folded=True)
                for pair in self._pairs(pages)]

    def _halves(self, paper):
        edge = max(paper.edge_x, paper.edge_y)
        width, height = paper.width / 2 - 2 * edge, paper.height - 2 * edge
        return Box(edge, edge, width, height), Box(paper.width / 2 + edge, edge, width, height)

    def _pairs(self, pages):
        """The left and right page of each side: front, back, front, back. None is an empty half."""
        filled = list(pages) + [None] * (-len(pages) % 4)
        for first in range(0, len(filled) // 2, 2):
            last = len(filled) - 1 - first
            for left, right in ((last, first), (first + 1, last - 1)):
                pair = filled[left], filled[right]
                yield pair[::-1] if self.bound_right else pair


@dataclass(frozen=True)
class Poster(Layout):
    """One page made large, over several sheets to put together. The sheets go row by row."""
    across: int = 2          # sheets next to each other, and as many rows
    glue_edge: bool = True   # neighbouring sheets repeat a strip, to glue them on

    CHOICES = (2, 3)
    one_sided = True

    @property
    def sides_in_view(self):
        return self.across ** 2

    def sides(self, pages, sizes):
        return [side for page in pages for side in self._sheets(page, sizes[page])]

    def _sheets(self, page, size):
        paper = self.paper.facing(_is_wide(size))
        area, shared = paper.printable, CM if self.glue_edge else 0
        step_x, step_y = area.width - shared, area.height - shared
        whole = Box(0, 0, step_x * (self.across - 1) + area.width, step_y * (self.across - 1) + area.height)
        poster = _fitted(page, size, whole)
        spots = [(column * step_x, row * step_y) for row in range(self.across) for column in range(self.across)]
        return [Side(paper, (replace(poster, area=area, x=area.x + poster.x - left, y=area.y + poster.y - top),))
                for left, top in spots]
