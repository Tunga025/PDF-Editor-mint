"""Thai text helpers: repair text extracted from PDFs and find legal line breaks."""
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "words_th.txt"

# Old Thai Windows fonts keep shifted vowels/tone marks in the private use area.
_PUA = {0xF700: 0x0E10, 0xF70F: 0x0E0D, 0xF710: 0x0E31, 0xF711: 0x0E4D, 0xF712: 0x0E47}
_PUA.update({0xF701 + i: 0x0E34 + i for i in range(4)})
_PUA.update({0xF705 + i: 0x0E48 + i for i in range(5)})
_PUA.update({0xF70A + i: 0x0E48 + i for i in range(5)})
_PUA.update({0xF713 + i: 0x0E48 + i for i in range(5)})
_PUA.update({0xF718 + i: 0x0E38 + i for i in range(3)})

_TONE = "\u0e48-\u0e4c"
_VOWEL = "\u0e31\u0e34-\u0e3a\u0e47"
_DEPENDENT = "\u0e31-\u0e3a\u0e47-\u0e4e"


def normalize(text: str) -> str:
    """Return text in standard Unicode order, undoing common PDF extraction damage."""
    text = text.translate(_PUA).replace("\u00a0", " ").replace("\u200b", "")
    text = re.sub(f" +(?=[{_DEPENDENT}])", "", text)
    text = re.sub(f"\u0e4d([{_TONE}]?)\u0e32", "\\1\u0e33", text)
    text = re.sub(f"([{_TONE}])\u0e4d\u0e32", "\\1\u0e33", text)
    text = re.sub(f"([{_TONE}])([{_VOWEL}])", r"\2\1", text)
    text = re.sub(f"\u0e33([{_TONE}])", "\\1\u0e33", text)
    return text.replace("\u0e40\u0e40", "\u0e41")


@lru_cache(maxsize=1)
def _words():
    words = set(DATA.read_text("utf-8").split()) if DATA.exists() else set()
    return words, max(map(len, words), default=0)


_CLUSTER = re.compile(
    "[\u0e40-\u0e44]?[\u0e01-\u0e2e](?:[\u0e31\u0e34-\u0e3a\u0e47-\u0e4e]*)[\u0e30\u0e32\u0e33\u0e45]?"
    "(?:[\u0e01-\u0e2e]\u0e4c)?|.", re.S)


def _split_thai(run: str) -> list[str]:
    """Fewest-unknown-characters segmentation over character clusters."""
    words, longest = _words()
    cuts = [0]
    for m in _CLUSTER.finditer(run):
        cuts.append(m.end())
    n = len(cuts)
    best = [(0, 0, 0)] + [(10 ** 9, 0, 0)] * (n - 1)  # unknown chars, words, previous cut
    for i in range(n - 1):
        unk, cnt, _ = best[i]
        for j in range(i + 1, n):
            piece = run[cuts[i]:cuts[j]]
            known = piece in words
            if not known and j > i + 1:
                if len(piece) > longest:
                    break
                continue
            cand = (unk + (0 if known else len(piece)), cnt + 1, i)
            if cand[:2] < best[j][:2]:
                best[j] = cand
    out, j = [], n - 1
    while j > 0:
        i = best[j][2]
        out.append(run[cuts[i]:cuts[j]])
        j = i
    return out[::-1]


def segments(text: str) -> list[str]:
    """Split text into unbreakable pieces; joining them gives the text back."""
    out = []
    for m in re.finditer("[\u0e01-\u0e2e\u0e30-\u0e3a\u0e40-\u0e4e]+|\\s+|[^\\s\u0e01-\u0e2e\u0e30-\u0e3a\u0e40-\u0e4e]+", text):
        piece = m.group()
        thai = "\u0e01" <= piece[0] <= "\u0e4e" and piece[0] != "\u0e3f"
        # English may break after a hyphen or slash inside a word.
        parts = _split_thai(piece) if thai else re.findall(r".+?(?:(?<=[^\W\d_][-/])(?=[^\W\d_]{2})|$)", piece, re.S)
        # Closing punctuation and the repeat mark must not start a line.
        if out and parts[0][0] in "\u0e46\u0e2f.,;:!?)]}\u201d\u2019%/\"'" and not out[-1].isspace():
            out[-1] += parts.pop(0)
        elif out and out[-1][-1] in "([{\u201c\u2018" and not parts[0].isspace():
            out[-1] += parts.pop(0)
        out.extend(parts)
    return out
