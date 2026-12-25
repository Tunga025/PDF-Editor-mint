"""Ways to cut a document into several files."""
import re
from abc import ABC, abstractmethod
from pathlib import Path

from .document import parse_ranges
from .language import tr


class SplitPlan(ABC):
    """Decides which pages go into which file."""

    @abstractmethod
    def groups(self, page_count: int) -> list[list[int]]:
        """The page numbers (from 0) of every new file. Raises ValueError when they make no sense."""


class EveryFewPages(SplitPlan):
    def __init__(self, pages_per_file=1):
        self.pages_per_file = pages_per_file

    def groups(self, page_count):
        starts = range(0, page_count, self.pages_per_file)
        return [list(range(start, min(start + self.pages_per_file, page_count))) for start in starts]


class ChosenRanges(SplitPlan):
    """'1-3, 4-6' makes two files."""

    def __init__(self, text):
        self.text = text

    def groups(self, page_count):
        joined = re.sub(r"\s*-\s*", "-", self.text)
        parts = [part for part in re.split(r"[,\s]+", joined) if part]
        if not parts:
            raise ValueError(self.text)
        return [parse_ranges(part, page_count) for part in parts]


def _file_name(stem, pages, page_count):
    digits = len(str(page_count))
    first, last = pages[0] + 1, pages[-1] + 1
    numbers = f"{first:0{digits}}" if first == last else f"{first:0{digits}}-{last:0{digits}}"
    return tr("{} หน้า {}", stem, numbers)


def _free_path(folder, name):
    """A path that no file uses yet, so that nothing is overwritten."""
    path, copy = folder / f"{name}.pdf", 2
    while path.exists():
        path = folder / f"{name} ({copy}).pdf"
        copy += 1
    return path


def split(document, plan: SplitPlan, folder, stem, progress=lambda done: True) -> list[Path]:
    """Write the files of plan into folder and return their paths."""
    written = []
    for pages in plan.groups(document.page_count):
        if not progress(len(written)):
            break
        path = _free_path(Path(folder), _file_name(stem, pages, document.page_count))
        document.extract_pages(pages, path)
        written.append(path)
    return written
