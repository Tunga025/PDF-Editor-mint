"""Make a smaller copy of a document."""
from dataclasses import dataclass
from pathlib import Path

from .document import NotAllowed, save_atomically


@dataclass(frozen=True)
class CompressionLevel:
    title: str
    hint: str
    picture_dpi: int = 0        # 0 leaves the pictures as they are
    picture_quality: int = 0    # JPEG quality, 1 to 100

    def shrink_pictures(self, pdf):
        if not self.picture_dpi:
            return
        page = _page_with_negative(pdf)
        before = _colours(pdf, page)
        pdf.rewrite_images(dpi_threshold=self.picture_dpi + 10, dpi_target=self.picture_dpi, quality=self.picture_quality)
        if any(abs(old - new) > 40 for old, new in zip(before, _colours(pdf, page))):
            raise ColoursChanged


class ColoursChanged(Exception):
    """Some versions of MuPDF turn printing pictures that are stored as negatives inside out."""


def _page_with_negative(pdf) -> int | None:
    """The first page with a picture stored as a negative."""
    return next((page.number for page in pdf for picture in page.get_images()
                 if pdf.xref_get_key(picture[0], "Decode")[1].replace(" ", "").startswith("[10")), None)


def _colours(pdf, page) -> bytes:
    """The page in a few large dots."""
    if page is None:
        return b""
    pixels = pdf[page].get_pixmap(dpi=36, alpha=False)
    pixels.shrink(3)
    return bytes(pixels.samples)


LEVELS = (
    CompressionLevel("คุณภาพเดิม", "จัดเก็บข้อมูลให้แน่นขึ้น ภาพไม่เปลี่ยน"),
    CompressionLevel("สมดุล (แนะนำ)", "ลดภาพเหลือ 150 จุดต่อนิ้ว อ่านบนจอและพิมพ์ทั่วไปได้ดี", 150, 75),
    CompressionLevel("เล็กที่สุด", "ลดภาพเหลือ 96 จุดต่อนิ้ว ภาพอาจไม่คมชัด", 96, 55),
)


def compressed(document, level: CompressionLevel) -> bytes:
    """The document as it is now, unsaved changes included, in a smaller form."""
    if not document.can_edit:
        raise NotAllowed(str(document.path))
    with document.copy() as pdf:
        try:
            level.shrink_pictures(pdf)
            return _packed(pdf)
        except Exception:  # a picture that MuPDF cannot rewrite well; the file can still be packed
            pass
    with document.copy() as pdf:
        return _packed(pdf)


def _packed(pdf) -> bytes:
    return pdf.tobytes(garbage=4, deflate=True, deflate_images=True, deflate_fonts=True, use_objstms=1)


def current_size(document) -> int:
    """Bytes of the opened file, or of the document when it has no file yet."""
    if document.path and document.path.exists() and not document.dirty:
        return document.path.stat().st_size
    return len(document.to_bytes())


def write(data: bytes, target):
    save_atomically(data, Path(target))


def readable_size(size: int) -> str:
    return f"{size / 1024 ** 2:.1f} MB" if size >= 1024 ** 2 else f"{max(1, round(size / 1024))} KB"
