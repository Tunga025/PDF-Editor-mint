"""Thai text helpers: repair text extracted from PDFs and find legal line breaks."""
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "words_th.txt"

# Old Thai Windows fonts keep shifted vowels/tone marks in the private use area. STANDARD gives the ordinary ones.
STANDARD = {0xF700: 0x0E10, 0xF70F: 0x0E0D, 0xF710: 0x0E31, 0xF711: 0x0E4D, 0xF712: 0x0E47}
STANDARD.update({0xF701 + i: 0x0E34 + i for i in range(4)})
STANDARD.update({0xF705 + i: 0x0E48 + i for i in range(5)})
STANDARD.update({0xF70A + i: 0x0E48 + i for i in range(5)})
STANDARD.update({0xF713 + i: 0x0E48 + i for i in range(5)})
STANDARD.update({0xF718 + i: 0x0E38 + i for i in range(3)})

_TONE = "\u0e48-\u0e4c"
_VOWEL = "\u0e31\u0e34-\u0e3a\u0e47"
_DEPENDENT = "\u0e31-\u0e3a\u0e47-\u0e4e"


def normalize(text: str) -> str:
    """Return text in standard Unicode order, undoing common PDF extraction damage."""
    text = text.translate(STANDARD).replace("\u00a0", " ").replace("\u200b", "")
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


_WRAP = "\u200b"   # takes no room
_THAI_LETTER = re.compile("[\u0e01-\u0e2f\u0e30-\u0e3a\u0e40-\u0e4e]")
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


def with_places_to_wrap(text: str) -> str:
    """Mark where Thai text may go on in the next line. Qt finds that by itself only on Linux."""
    pieces = segments(text)
    marks = (_WRAP if _THAI_LETTER.match(before[-1]) and _THAI_LETTER.match(after) else ""
             for before, after in zip(pieces, pieces[1:] + [" "]))
    return "".join(piece + mark for piece, mark in zip(pieces, marks))


# -- words as people choose them ---------------------------------------------------

_OPENING, _CLOSING = "([{\u201c\u2018\"'", ")]}\u201d\u2019\"'.,;:!?"
_KINDS = re.compile("[\u3040-\u309f]+|[\u30a0-\u30ff]+|[\u3400-\u9fff]+|[^\u3040-\u30ff\u3400-\u9fff]+")


_SHORTENED = re.compile("(?:[\u0e01-\u0e2e]{1,4}\\.)+")


def clusters(chars) -> list[tuple[str, int, int]]:
    """Letters with the marks that belong to them: [(text in standard order, first, end), ...] for a list of characters."""
    out = []
    for n, char in enumerate(chars):
        plain = char.translate(STANDARD)
        joins = out and (re.match(f"[{_DEPENDENT}]", plain) and not out[-1][0].isspace() or plain == "\u0e32" and "\u0e4d" in out[-1][0])
        if joins:
            out[-1] = out[-1][0] + plain, out[-1][1], n + 1
        else:
            out.append((plain, n, n + 1))
    return [(normalize(text) if len(text) > 1 else text, first, end) for text, first, end in out]


def with_sara_am(text) -> str:
    """Put SARA AM where SARA AA has been read under a tone mark and only SARA AM makes a word.

    Its circle is easily missed there. Where both make a word of the same length only NO NU gets it: water is far
    more common in documents than an aunt.
    """
    for found in list(re.finditer("(?<=[\u0e01-\u0e2e][\u0e48\u0e49])\u0e32", text)):
        at = found.start()
        other = text[:at] + "\u0e33" + text[at + 1:]
        gain = _longest_word(other, at) - _longest_word(text, at)
        if gain > 0 or gain == 0 and text[at - 2:at] == "\u0e19\u0e49":
            text = other
    return text


def _longest_word(text, at) -> int:
    """The length of the longest known word that has the letter at this place."""
    known, longest = _words()
    return max((end - start for start in range(max(0, at - longest), at + 1)
                for end in range(at + 1, min(len(text), start + longest) + 1) if text[start:end] in known), default=0)


def words(texts) -> list[tuple[int, int]]:
    """Cut clusters into the words that a click chooses: [(first, end), ...]. Spaces belong to no word."""
    ends, position = {}, 0
    for n, text in enumerate(texts):
        position += len(text)
        ends[position] = n + 1
    out, first, position = [], 0, 0
    for piece in _choosable("".join(texts)):
        position += len(piece)
        end = ends.get(position)
        if end is None:
            continue  # a cut inside a cluster does not count
        if "".join(texts[first:end]).strip():
            out.append((first, end))
        first = end
    return out


def _choosable(text) -> list[str]:
    """The pieces of a text. Punctuation around a word is a piece of its own, and so is a run of unknown Thai letters."""
    known, _ = _words()
    out, unknown = [], False
    for segment in segments(text):
        for piece in _without_punctuation(segment):
            strange = bool(re.fullmatch("[\u0e01-\u0e4e]+", piece)) and piece not in known
            shortened = out and _SHORTENED.fullmatch(piece) and _SHORTENED.fullmatch(out[-1])
            if strange and unknown or shortened:
                out[-1] += piece
            else:
                out += _KINDS.findall(piece)
            unknown = strange
    return out


def _without_punctuation(piece) -> list[str]:
    inner = piece.lstrip(_OPENING)
    before = piece[:len(piece) - len(inner)]
    word = inner.rstrip(_CLOSING)
    if not re.search(r"[^\W\d_]{2}", word) or "." in word:  # numbers and shortened words keep their points
        word = inner.rstrip(_CLOSING.replace(".", ""))
    return [part for part in (before, word, inner[len(word):]) if part]


# Letters, digits and marks that end where the line ends. Any other sign may reach below it.
_STANDING = re.compile("[\u0e01-\u0e0c\u0e11-\u0e23\u0e25\u0e27-\u0e37\u0e40-\u0e44\u0e47-\u0e59A-IK-PR-Za-fhik-or-xz0-9.%-]+")


def ends_at_the_line(text) -> bool:
    """Whether surely nothing of text reaches below the line it stands on."""
    return bool(_STANDING.fullmatch(text))
