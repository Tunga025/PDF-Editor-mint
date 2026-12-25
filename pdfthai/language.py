"""The language of the interface: Thai, as it is written in the code, or English."""
from string import Formatter

from .english import ENGLISH

THAI, ENGLISH_CODE = "th", "en"
LANGUAGES = {THAI: "ไทย", ENGLISH_CODE: "English"}  # each by its own name, so that anyone finds theirs


class _Wording(Formatter):
    """Fills in the blanks. {0:page} counts in English: 1 page, 2 pages."""

    def format_field(self, value, spec):
        if not spec:
            return str(value)
        return f"{value} {spec}" if value == 1 else f"{value} {spec}s"


class _Choice:
    """The language in use. Only the functions below read or change it."""

    def __init__(self):
        self.code = THAI
        self.wording = _Wording()


_choice = _Choice()


def current_language() -> str:
    return _choice.code


def use_language(code):
    """Words that are asked for from now on are in this language. An unknown one means Thai."""
    _choice.code = code if code in LANGUAGES else THAI


def tr(thai: str, *values) -> str:
    """The words in the chosen language, with values in the places marked {}."""
    words = thai if _choice.code == THAI else ENGLISH.get(thai, thai)
    return _choice.wording.format(words, *values) if values else words
