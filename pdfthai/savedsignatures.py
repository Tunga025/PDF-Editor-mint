"""The signatures that the program remembers. They are pictures in a folder of the person's own computer and go nowhere else."""
import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage

from .system import SYSTEM


@dataclass(frozen=True)
class SavedSignature:
    path: Path
    image: QImage


def png_bytes(image: QImage) -> bytes:
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(buffer.data())


def picture_bytes(image: QImage) -> bytes:
    """A photo as JPEG, which is much smaller, and everything with see-through parts as PNG."""
    if image.hasAlphaChannel():
        return png_bytes(image)
    buffer = QBuffer()
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    return bytes(buffer.data()) if image.save(buffer, "JPEG", 92) else png_bytes(image)


def folder() -> Path:
    """An update of the program leaves this folder alone; removing the program removes it."""
    return SYSTEM.log_folder() / "signatures"


def every_one() -> list[SavedSignature]:
    """The signatures, the one that was used last first. Files that can't be read are left out."""
    try:
        paths = sorted(folder().glob("*.png"), key=lambda path: path.stat().st_mtime_ns, reverse=True)
    except OSError:
        return []
    found = (SavedSignature(path, QImage(str(path))) for path in paths)
    return [signature for signature in found if not signature.image.isNull()]


def remember(image: QImage):
    """Keep a signature, or put it first when it is there already."""
    data = png_bytes(image)
    path = folder() / f"{hashlib.sha256(data).hexdigest()[:24]}.png"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        unfinished = path.with_suffix(".part")
        unfinished.write_bytes(data)
        unfinished.replace(path)
    now = time.time_ns()
    os.utime(path, ns=(now, now))


def forget(signature: SavedSignature):
    signature.path.unlink(missing_ok=True)
