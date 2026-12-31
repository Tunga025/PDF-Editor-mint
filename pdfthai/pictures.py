"""Reading picture files, for signatures and for pictures that go on a page."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtWidgets import QFileDialog

from .language import tr
from .messages import PICTURE_FILTER
from .settings import last_folder, remember_folder

LARGEST = 2000   # dots along the longer side; more would only make the file larger


def _pictures_to_open() -> str:
    """The filter for choosing a file. Photos of an iPhone are HEIC, which only some systems can open."""
    pictures = tr(PICTURE_FILTER)
    return pictures.replace(")", " *.heic)") if b"heic" in QImageReader.supportedImageFormats() else pictures


def ask_picture(parent, title) -> str:
    """The path of a picture that the person chooses, or nothing."""
    return QFileDialog.getOpenFileName(parent, title, last_folder(), _pictures_to_open())[0]


def read_picture(path, largest=LARGEST) -> QImage | None:
    """A picture the right way up and not larger than needed. None when it can't be opened."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)  # photos from a phone say which way is up
    image = reader.read()
    if image.isNull():
        return None
    remember_folder(path)
    if max(image.width(), image.height()) > largest:
        image = image.scaled(largest, largest, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
    return image
