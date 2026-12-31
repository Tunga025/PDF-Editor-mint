"""Dates as people write them: in Thai with the year of the Buddhist era, in English with that of the common era."""
from PySide6.QtCore import QDate, QDateTime, QLocale

from .language import THAI, current_language, tr

BUDDHIST = 543
_THAI = QLocale(QLocale.Language.Thai)
_ENGLISH = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
MINUTE, HOUR = 60, 3600


def _is_thai() -> bool:
    return current_language() == THAI


def long_date(day: QDate) -> str:
    """31 ธันวาคม 2569, or 31 December 2026."""
    if _is_thai():
        return f"{day.day()} {_THAI.monthName(day.month())} {day.year() + BUDDHIST}"
    return f"{day.day()} {_ENGLISH[day.month() - 1]} {day.year()}"


def short_date(day: QDate) -> str:
    """28 ธ.ค. 2569, or Dec 28, 2026."""
    if _is_thai():
        return f"{day.day()} {_THAI.monthName(day.month(), QLocale.FormatType.ShortFormat)} {day.year() + BUDDHIST}"
    return f"{_ENGLISH[day.month() - 1][:3]} {day.day()}, {day.year()}"


def _clock(moment: QDateTime) -> str:
    time = moment.time()
    if _is_thai():
        return f"{time.hour()}:{time.minute():02}"
    return f"{(time.hour() - 1) % 12 + 1}:{time.minute():02} {'AM' if time.hour() < 12 else 'PM'}"


def how_long_ago(seconds, now=None) -> str:
    """When something was, for a list of files. Both count from 1970."""
    then = QDateTime.fromSecsSinceEpoch(int(seconds))
    now = QDateTime.fromSecsSinceEpoch(int(now)) if now is not None else QDateTime.currentDateTime()
    passed, days = then.secsTo(now), then.date().daysTo(now.date())
    if 0 <= passed < MINUTE:
        return tr("เมื่อสักครู่")
    if 0 <= passed < HOUR:
        return tr("1 นาทีที่แล้ว") if passed < 2 * MINUTE else tr("{} นาทีที่แล้ว", passed // MINUTE)
    if days == 0:
        return tr("วันนี้ {}", _clock(then))
    if days == 1:
        return tr("เมื่อวาน {}", _clock(then))
    return short_date(then.date())
