"""How people can support the maker. While the QR code is missing, the program shows nothing about it."""
from pathlib import Path

from .theme import ART

QR_PICTURE: Path = ART / "promptpay.png"
ACCOUNT_NAME = "นาย ณัฐชาต กำเนิดเพ็ชร์"


def is_ready() -> bool:
    return QR_PICTURE.exists()
