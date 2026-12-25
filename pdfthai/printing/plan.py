"""The order in which finished sheets leave the printer, and how many of them there are."""
from dataclasses import dataclass, replace
from itertools import chain

from .layout import Layout, Side


def _in_groups(items, size):
    return [items[n:n + size] for n in range(0, len(items), size)]


@dataclass(frozen=True)
class View:
    """What the preview shows at once: a side of a sheet, or all sheets of a poster."""
    sides: tuple
    sheet: int       # from 1
    back: bool = False


class Plan:
    """The sides of a document, put on sheets."""

    def __init__(self, layout: Layout, pages, sizes, both_sides=False, last_first=False):
        self.pages = list(pages)
        self.both_sides = both_sides and not layout.one_sided
        self._in_view = layout.sides_in_view
        self._sheets = _in_groups(layout.sides(self.pages, sizes), 2 if self.both_sides else 1)
        if last_first:
            self._sheets.reverse()

    @property
    def sheet_count(self):
        return len(self._sheets)

    def views(self) -> list[View]:
        if self._in_view > 1:
            return [self._poster_view(n, group) for n, group in enumerate(_in_groups(self._sheets, self._in_view))]
        return [View((side,), number, back=bool(n))
                for number, sheet in enumerate(self._sheets, 1) for n, side in enumerate(sheet)]

    def _poster_view(self, number, sheets):
        """Shown as the poster hangs on the wall, also when its last sheet is printed first."""
        sides = sorted(chain.from_iterable(sheets), key=lambda side: (-side.places[0].y, -side.places[0].x))
        return View(tuple(sides), number * self._in_view + 1)

    def sides(self, sets=1, set_by_set=True) -> list[Side]:
        """Every side in the order to print. An empty back is added wherever another sheet follows a lone front."""
        if set_by_set:
            sheets = self._sheets * sets
        else:
            sheets = [sheet for sheet in self._sheets for _ in range(sets)]
        whole = [self._with_back(sheet) for sheet in sheets[:-1]]
        return list(chain.from_iterable(whole + sheets[-1:]))

    def _with_back(self, sheet):
        if self.both_sides and len(sheet) == 1:
            return [*sheet, replace(sheet[0], places=())]
        return sheet
