"""Font catalogue: bundled Thai fonts plus the fonts installed on the computer."""
import json
import os
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTCollection, TTFont

BUNDLED = Path(__file__).resolve().parent.parent / "fonts"
DEFAULT_FAMILY = "Sarabun"

# MuPDF cuts long font names, so the last word may be incomplete.
_STYLES = (r"(ps|mt|regular|normal|roman|bold|italic|oblique|it|bd)*"
           r"(p|m|bol?|b|i|ital?i?|o|obl?i?q?u?|r|reg?u?l?a?)?")
_SANS = ("Arial", "Liberation Sans", "Arimo", "Helvetica")
_SERIF = ("Times New Roman", "Liberation Serif", "Tinos")
_MONO = ("Courier New", "Liberation Mono", "Cousine")
_TWINS = (("helvetica", _SANS), ("arial", _SANS), ("liberationsans", _SANS), ("arimo", _SANS),
          ("timesnewroman", _SERIF), ("times", _SERIF), ("liberationserif", _SERIF), ("tinos", _SERIF),
          ("nimbusroman", _SERIF), ("nimbussans", _SANS),
          ("couriernew", _MONO), ("courier", _MONO), ("liberationmono", _MONO),
          ("calibri", ("Calibri", "Carlito")), ("carlito", ("Carlito", "Calibri")),
          ("cambria", ("Cambria", "Caladea")), ("caladea", ("Caladea", "Cambria")))


@dataclass(frozen=True)
class Face:
    family: str
    bold: bool
    italic: bool
    path: str
    index: int = 0
    thai: bool = False


def _read_faces(path: str) -> list[Face]:
    faces = []
    if path.lower().endswith(".ttc"):
        fonts = TTCollection(path, lazy=True).fonts
    else:
        fonts = [TTFont(path, lazy=True)]
    for i, f in enumerate(fonts):
        if "fvar" in f or not ("glyf" in f or "CFF " in f):
            continue
        os2 = f["OS/2"]
        if os2.fsType & 0x000F == 2:  # the font forbids embedding
            continue
        names = f["name"]
        family = names.getName(1, 3, 1, 0x409) or names.getName(1, 3, 0, 0x409)
        family = family.toUnicode() if family else names.getDebugName(1)
        cmap = f.getBestCmap()
        if not family or family.startswith(".") or not cmap or 0x41 not in cmap:  # a dot marks macOS's private fonts
            continue
        faces.append(Face(family, bool(os2.fsSelection & 32), bool(os2.fsSelection & 1),
                          path, i, 0x0E01 in cmap and 0x0E48 in cmap))
    return faces


def system_dirs() -> list[Path]:
    if sys.platform == "win32":
        dirs = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
        if os.environ.get("LOCALAPPDATA"):
            dirs.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Fonts")
        return dirs
    if sys.platform == "darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"]
    return [Path("/usr/share/fonts")]


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9\u0e00-\u0e7f]", "", name.lower())


class Catalogue:
    def __init__(self):
        self.faces: dict[str, list[Face]] = {}
        self._add_dir(BUNDLED, {})

    def _add_dir(self, folder: Path, cache: dict) -> dict:
        seen = {}
        if not folder.is_dir():
            return seen
        for p in sorted(folder.rglob("*")):
            if p.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            try:
                stamp = f"{p.stat().st_mtime_ns}:{p.stat().st_size}"
                hit = cache.get(str(p))
                if hit and hit[0] == stamp:
                    faces = [Face(*row) for row in hit[1]]
                else:
                    faces = _read_faces(str(p))
            except Exception:  # a damaged font file must not stop the program
                continue
            seen[str(p)] = [stamp, [[f.family, f.bold, f.italic, f.path, f.index, f.thai] for f in faces]]
            for f in faces:
                group = self.faces.setdefault(f.family, [])
                if not any((g.bold, g.italic) == (f.bold, f.italic) for g in group):
                    group.append(f)
        return seen

    def load_system(self, cache_file: Path | None = None):
        cache = {}
        if cache_file and cache_file.exists():
            try:
                cache = json.loads(cache_file.read_text("utf-8"))
            except ValueError:
                pass
        seen = {}
        for d in system_dirs():
            seen.update(self._add_dir(d, cache))
        if cache_file and seen != cache:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(json.dumps(seen), "utf-8")

    def families(self) -> list[str]:
        """Families that can write Thai first, then the rest."""
        thai = sorted(f for f, g in self.faces.items() if any(x.thai for x in g))
        return thai + sorted(f for f in self.faces if f not in thai)

    def face(self, family: str, bold=False, italic=False) -> Face:
        group = self.faces.get(family) or self.faces[DEFAULT_FAMILY]
        return min(group, key=lambda f: 2 * (f.bold != bold) + (f.italic != italic))

    def _first(self, names):
        return next((n for n in names if n in self.faces), None)

    def match(self, pdf_name: str, thai=True, serif=False, mono=False) -> tuple[str, bool]:
        """Map a font name found in a PDF to (family, exact match?).

        thai, serif and mono describe the text and font, to choose the best
        replacement when the font is not on this computer.
        """
        name = _key(re.sub(r"^[A-Z]{6}\+", "", pdf_name))
        name = re.sub(r"(psmt|mt)$", "", name)
        by_key = sorted(((_key(f), f) for f in self.faces), key=lambda kv: -len(kv[0]))
        for key, fam in by_key:
            rest = name[len(key):] if name.startswith(key) else None
            if rest is not None and re.fullmatch(_STYLES, rest):
                return fam, True
        # Fonts made to the same measurements as a well-known one.
        for start, twins in _TWINS:
            rest = name[len(start):] if name.startswith(start) else None
            if rest is not None and re.fullmatch(_STYLES, rest) and (fam := self._first(twins)):
                return fam, True
        for hint, fam in (("sarabun", "Sarabun"), ("kanit", "Kanit"), ("prompt", "Prompt"),
                          ("mitr", "Mitr"), ("krub", "Krub")):
            if hint in name and fam in self.faces:
                return fam, False
        # Another weight of an installed family, such as Medium or Condensed.
        for key, fam in by_key:
            if len(key) >= 5 and name.startswith(key) and (not thai or any(f.thai for f in self.faces[fam])):
                return fam, False
        if not thai:
            fam = self._first(_MONO if mono or "courier" in name else _SERIF if serif else _SANS)
            if fam:
                return fam, False
        return DEFAULT_FAMILY, False


@lru_cache(maxsize=64)
def hb_font(path: str, index: int):
    face = hb.Face(hb.Blob.from_file_path(path), index)
    return hb.Font(face), face.upem


@lru_cache(maxsize=64)
def coverage(path: str, index: int) -> dict[int, int]:
    return TTFont(path, fontNumber=index, lazy=True).getBestCmap()
