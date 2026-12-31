"""Save a copy of a document that needs a password."""
import math
import secrets
from dataclasses import dataclass

import pymupdf

from .document import NotAllowed, save_atomically
from .language import tr

LONGEST_PASSWORD = 40  # characters; MuPDF takes no more


@dataclass(frozen=True)
class Protection:
    password: str
    may_print: bool = True
    may_copy: bool = True
    may_edit: bool = True

    def problem(self) -> str | None:
        """What is wrong with the password, in words for the person."""
        if not self.password:
            return tr("ใส่รหัสผ่านก่อน")
        if len(self.password) > LONGEST_PASSWORD or len(self.password.encode()) > 127:
            return tr("รหัสผ่านยาวเกินไป ใช้ได้ไม่เกิน {} ตัวอักษร", LONGEST_PASSWORD)
        return None

    @property
    def permissions(self) -> int:
        allowed = pymupdf.PDF_PERM_ACCESSIBILITY
        if self.may_print:
            allowed |= pymupdf.PDF_PERM_PRINT | pymupdf.PDF_PERM_PRINT_HQ
        if self.may_copy:
            allowed |= pymupdf.PDF_PERM_COPY
        if self.may_edit:
            allowed |= (pymupdf.PDF_PERM_MODIFY | pymupdf.PDF_PERM_ANNOTATE | pymupdf.PDF_PERM_FORM
                        | pymupdf.PDF_PERM_ASSEMBLE)
        return allowed

    @property
    def owner_password(self) -> str:
        """The owner's password lifts all limits, so with limits it must differ from the one to open the file."""
        unlimited = self.may_print and self.may_copy and self.may_edit
        return self.password if unlimited else secrets.token_urlsafe(24)


def strength(password) -> float:
    """How hard a password is to guess, from 0 to 1. Longer ones and ones of more kinds of letters are harder."""
    kinds = (str.islower, str.isupper, str.isdigit, lambda letter: not letter.isalnum() or not letter.isascii())
    pool = sum(size for size, kind in zip((26, 26, 10, 33), kinds) if any(map(kind, password)))
    guesses = len(password) * math.log2(pool) * len(set(password)) / len(password) if password else 0
    return min(1.0, guesses / 80)


def save_protected(document, protection: Protection, target):
    if not document.can_edit:
        raise NotAllowed(str(document.path))
    if protection.problem():
        raise ValueError(protection.problem())
    data = document.to_bytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=protection.password,
                             owner_pw=protection.owner_password, permissions=protection.permissions)
    save_atomically(data, target)
