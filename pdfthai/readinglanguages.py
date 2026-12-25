"""The languages in which letters can be read from pictures. Thai and English come with the program, the others are fetched."""
import hashlib
import json
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QLocale

from .language import current_language, tr
from .languagenames import THAI
from .settings import reading_languages
from .system import SYSTEM

BUNDLED = Path(__file__).resolve().parent.parent / "data" / "tessdata"
USUAL = ("tha", "eng")
# Languages that Qt does not know by these names: in the language itself, and in English.
_NAMES = {
    "aze_cyrl": ("Азәрбајҹан", "Azerbaijani, Cyrillic"), "bod": ("བོད་སྐད་", "Tibetan"),
    "chi_sim": ("简体中文", "Chinese, simplified"), "chi_tra": ("繁體中文", "Chinese, traditional"),
    "ces": ("Čeština", "Czech"), "cym": ("Cymraeg", "Welsh"), "kmr": ("Kurmancî", "Kurdish, Kurmanji"),
    "srp_latn": ("Srpski", "Serbian, Latin"), "uzb_cyrl": ("Ўзбекча", "Uzbek, Cyrillic"),
    "nor": ("Norsk", "Norwegian"), "fil": ("Filipino", "Filipino"), "msa": ("Bahasa Melayu", "Malay"), "hat": ("Kreyòl ayisyen", "Haitian Creole"),
    "que": ("Runa Simi", "Quechua"), "ton": ("Lea faka-Tonga", "Tongan"), "eng": ("English", "English"), "spa": ("Español", "Spanish"), "tir": ("ትግርኛ", "Tigrinya"),
}


@lru_cache(maxsize=1)
def _catalogue() -> dict:
    return json.loads((BUNDLED / "languages.json").read_text("ascii"))


def folder() -> Path:
    """Where fetched languages are kept. An update of the program leaves it alone."""
    return SYSTEM.log_folder() / "tessdata"


def every_code() -> list[str]:
    """All languages by name, with Thai and English first."""
    others = sorted((code for code in _catalogue()["files"] if code not in USUAL), key=lambda code: name(code).casefold())
    return [*USUAL, *others]


def name(code) -> str:
    """The name in the language of the program, and in the language itself."""
    own, english = _NAMES.get(code) or _names_of_qt(code)
    here = THAI[code] if current_language() == "th" else english
    return here if own.casefold() == here.casefold() else f"{here} ({own})"


def is_meant(code, words) -> bool:
    """Whether a search for words means this language."""
    own, english = _NAMES.get(code) or _names_of_qt(code)
    return any(words.casefold() in name.casefold() for name in (own, english, THAI[code]))


def _names_of_qt(code) -> tuple[str, str]:
    language = QLocale.codeToLanguage(code)
    if language in (QLocale.Language.AnyLanguage, QLocale.Language.C):
        return code, code
    english = QLocale.languageToString(language)
    return QLocale(language).nativeLanguageName() or english, english


def size(code) -> int:
    """The size of the language file in bytes."""
    return _catalogue()["files"][code][0]


def file_of(code) -> Path | None:
    """The language file on this computer, None when it has to be fetched first."""
    places = (home / f"{code}.traineddata" for home in (BUNDLED, folder()))
    return next((path for path in places if path.exists()), None)


def chosen() -> list[str]:
    """The languages to read, only those that are ready."""
    wanted = [code for code in reading_languages(USUAL) if code in _catalogue()["files"] and file_of(code)]
    return wanted or list(USUAL)


def fetch(code, progress):
    """Fetch a language file. progress(bytes) answers False to stop. True when the file is in place."""
    length, checksum = _catalogue()["files"][code]
    folder().mkdir(parents=True, exist_ok=True)
    path = folder() / f"{code}.traineddata"
    part = path.with_suffix(".part")
    going = [True]

    def note(done, _total):
        going[0] = progress(done) and done <= length
        return going[0]
    try:
        if not SYSTEM.download(_catalogue()["source"] + path.name, part, note) and not going[0]:
            return False
        if part.stat().st_size != length or hashlib.sha256(part.read_bytes()).hexdigest() != checksum:
            raise OSError(tr("ไฟล์ภาษาที่ได้มาไม่ครบ ลองอีกครั้ง"))
        part.replace(path)
        return True
    finally:
        part.unlink(missing_ok=True)
