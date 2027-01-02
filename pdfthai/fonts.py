"""Font catalogue: bundled Thai fonts plus the fonts installed on the computer."""
import hashlib
import json
import os
import re
import tempfile
import time
from dataclasses import astuple, dataclass
from functools import lru_cache
from itertools import chain
from pathlib import Path

import uharfbuzz as hb
from fontTools.ttLib import TTCollection, TTFont

from .system import SYSTEM

BUNDLED = Path(__file__).resolve().parent.parent / "fonts"
DEFAULT_FAMILY = "Sarabun"
REGULAR, BOLD = 400, 700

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
# What to use in place of a Thai font that is not on this computer. The fonts of the Charmonman family may
# not be passed on, but the program has a newer version of the same design. The fonts of Microsoft Office
# (Angsana, Cordia and the like) have small letters, as the national fonts do.
_THAI_HEIRS = (("thsarabun", "TH SarabunPSK"), ("thniramit", "TH Niramit AS"),
               ("sarabun", "Sarabun"), ("kanit", "Kanit"), ("prompt", "Prompt"), ("mitr", "Mitr"),
               ("krub", "Krub"), ("niramit", "Niramit"), ("kodchas", "Kodchasan"), ("k2d", "K2D"),
               ("chakrapetch", "Chakra Petch"), ("baijam", "Bai Jamjuree"), ("koho", "KoHo"),
               ("fahkwang", "Fahkwang"), ("charmonman", "Charmonman"), ("charm", "Charm"),
               ("srisakdi", "Srisakdi"), ("thmali", "Mali"), ("angsana", "Kinnari"), ("eucrosia", "Kinnari"),
               ("cordia", "TH Sarabun New"), ("browallia", "TH Sarabun New"))


@dataclass(frozen=True)
class Face:
    family: str
    bold: bool
    italic: bool
    source: str         # the font file on this computer
    number: int = 0     # its place in a collection of fonts
    thai: bool = False
    weight: int = 0     # for a variable font, the weight to take out of it

    @property
    def path(self) -> str:
        """A file that holds just this face."""
        return _fixed_weight(self.source, self.number, self.weight) if self.weight else self.source

    @property
    def index(self) -> int:
        return 0 if self.weight else self.number

    def has(self, letter) -> bool:
        return ord(letter) in _letters(self.source, self.number)


@lru_cache(maxsize=None)
def _letters(source: str, number: int) -> hb.Set:
    """The letters that a font can draw. They are kept for every font, as a search asks all fonts again and again."""
    return hb.Face(hb.Blob.from_file_path(source), number).unicodes


@lru_cache(maxsize=None)
def _fixed_weight(source: str, number: int, weight: int) -> str:
    """Make an ordinary font from a variable one, which a PDF cannot hold. It is kept for the next time."""
    stat = os.stat(source)
    key = hashlib.sha256(f"{source}|{stat.st_mtime_ns}|{stat.st_size}|{number}|{weight}".encode()).hexdigest()[:24]
    folder = Path(tempfile.gettempdir()) / "PDFEditorMint-fonts"
    target = folder / f"{key}.ttf"
    if target.exists():
        return str(target)
    face = hb.Face(hb.Blob.from_file_path(source), number)
    wanted = hb.SubsetInput()
    wanted.keep_everything()
    wanted.flags |= hb.SubsetFlags.DOWNGRADE_CFF2
    for axis in TTFont(source, fontNumber=number, lazy=True)["fvar"].axes:
        wanted.pin_axis_location(face, axis.axisTag, weight if axis.axisTag == "wght" else axis.defaultValue)
    font = hb.subset(face, wanted).blob.data
    folder.mkdir(parents=True, exist_ok=True)
    handle, unfinished = tempfile.mkstemp(dir=folder, suffix=".tmp")
    with os.fdopen(handle, "wb") as file:
        file.write(font)
    os.replace(unfinished, target)
    return str(target)


def _weights(font) -> list[int]:
    """The weights to offer from a variable font: a regular one, and a bold one when it has it."""
    axis = next((a for a in font["fvar"].axes if a.axisTag == "wght"), None)
    if axis is None:
        return [REGULAR]
    regular = int(min(max(REGULAR, axis.minValue), axis.maxValue))
    return [regular, BOLD] if regular < BOLD <= axis.maxValue else [regular]


@lru_cache(maxsize=None)
def _read_faces(path: str) -> list[Face]:
    faces = []
    if path.lower().endswith(".ttc"):
        fonts = TTCollection(path, lazy=True).fonts
    else:
        fonts = [TTFont(path, lazy=True)]
    for i, f in enumerate(fonts):
        if not ("glyf" in f or "CFF " in f or "CFF2" in f and "fvar" in f):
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
        thai, italic = 0x0E01 in cmap and 0x0E48 in cmap, bool(os2.fsSelection & 1)
        if "fvar" in f:
            family = names.getDebugName(16) or family
            faces += [Face(family, weight >= BOLD, italic, path, i, thai, weight) for weight in _weights(f)]
            continue
        bold = bool(os2.fsSelection & 32) or names.getDebugName(2) == "Bold"   # some national fonts lack the flag
        faces.append(Face(family, bold, italic, path, i, thai))
    return faces


# Fonts of Windows and macOS that have the letters of other languages.
_WORLDWIDE = ("Tahoma", "Segoe UI", "Arial", "Segoe UI Symbol", "Segoe UI Emoji", "Microsoft YaHei", "Microsoft JhengHei",
              "Yu Gothic", "MS Gothic", "Malgun Gothic", "Nirmala UI", "Leelawadee UI", "Myanmar Text", "Ebrima", "Gadugi",
              "Microsoft Himalaya", "Mongolian Baiti", "MV Boli", "Estrangelo Edessa", "Sylfaen",
              "Thonburi", "Arial Unicode MS", "Apple Symbols", "PingFang SC", "Hiragino Sans GB", "Apple SD Gothic Neo",
              "Hiragino Sans", "Geeza Pro", "Arial Hebrew", "Kohinoor Devanagari", "Kohinoor Bangla", "Khmer Sangam MN",
              "Lao Sangam MN", "Myanmar Sangam MN", "Tamil Sangam MN", "Kefa", "Kailasa")
LONGEST_SEARCH = 1.5    # seconds; every font is opened only once, so the next search gets further


@lru_cache(maxsize=4096)
def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9\u0e00-\u0e7f]", "", name.lower())


class Catalogue:
    def __init__(self):
        self.faces: dict[str, list[Face]] = {}
        self._found: dict[tuple, str | None] = {}   # {(letter, number of families): a family that has it}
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
            seen[str(p)] = [stamp, [astuple(f) for f in faces]]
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
        for d in SYSTEM.font_folders():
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

    def face_with(self, letter, bold=False, italic=False) -> Face | None:
        """A face that can draw a letter of any language, None when there is none on this computer."""
        key = letter, len(self.faces)
        if key not in self._found:
            self._found[key] = self._family_with(letter)
        return self.face(self._found[key], bold, italic) if self._found[key] else None

    def _family_with(self, letter) -> str | None:
        """Look into the fonts made for many languages first. Opening all others can take long, so there is a limit."""
        end = time.monotonic() + LONGEST_SEARCH
        likely = [family for family in _WORLDWIDE if family in self.faces]
        likely += [family for family in self.faces if family.startswith("Noto ")]
        others = (family for family in self.faces if family not in likely)
        for family in chain(likely, others):
            if self._can_draw(family, letter):
                return family
            if time.monotonic() > end:
                break
        return None

    def _can_draw(self, family, letter) -> bool:
        try:
            return self.face(family).has(letter)
        except Exception:  # a damaged font file must not stop the program
            return False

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
        for hint, fam in _THAI_HEIRS:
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
    return TTFont(path, fontNumber=index, lazy=True).getBestCmap() or {}
