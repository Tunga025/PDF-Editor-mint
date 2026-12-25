"""How the Mac app is sealed: with an Apple certificate when there is one, without when there is not."""
import os
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path

ENTITLEMENTS = Path(__file__).resolve().parent / "mac.entitlements"
PROGRAM_MARKS = (b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe")  # the first bytes of a Mac program file


def run(*command, **options):
    print("+", *command, flush=True)
    return subprocess.run([str(part) for part in command], check=True, **options)


def program_files(app):
    """Every program and library inside the app, without the links that point at them."""
    for path in app.rglob("*"):
        if path.is_file() and not path.is_symlink() and _starts_like_program(path):
            yield path


def _starts_like_program(path):
    with path.open("rb") as file:
        return file.read(4) in PROGRAM_MARKS


class Signer(ABC):
    """Seals the app, then prepares the finished disk image for other people's Macs."""

    @abstractmethod
    def sign_app(self, app):
        ...

    @abstractmethod
    def approve_image(self, image):
        ...


class PlainSigner(Signer):
    """No certificate. Apple silicon runs the app, but macOS warns the first time it is opened."""

    def sign_app(self, app):
        run("codesign", "--force", "--deep", "--sign", "-", app)

    def approve_image(self, image):
        print("not checked by Apple: macOS will warn the first time the app is opened")


class AppleSigner(Signer):
    """Signs with a Developer ID certificate and lets Apple look for malware."""

    def __init__(self, certificate, key_file, key_id, issuer):
        self._seal = ("codesign", "--force", "--timestamp", "--sign", certificate)
        self._account = ("--key", key_file, "--key-id", key_id, "--issuer", issuer)

    def sign_app(self, app):
        for part in self._parts_inside_out(app):
            run(*self._seal, "--options", "runtime", part)
        run(*self._seal, "--options", "runtime", "--entitlements", ENTITLEMENTS, app)

    def approve_image(self, image):
        run(*self._seal, image)
        run("xcrun", "notarytool", "submit", image, "--wait", *self._account)
        run("xcrun", "stapler", "staple", image)
        run("spctl", "--assess", "--type", "open", "--context", "context:primary-signature", "--verbose", image)

    @staticmethod
    def _parts_inside_out(app):
        """A seal covers what is inside it, so the innermost parts come first."""
        loose = [path for path in program_files(app) if ".framework/" not in path.as_posix()]
        frameworks = [path for path in app.rglob("*.framework") if not path.is_symlink()]
        return sorted(loose, key=lambda path: -len(path.parts)) + frameworks


def choose_signer(environment=os.environ):
    certificate = environment.get("MAC_SIGN_NAME")
    if not certificate:
        return PlainSigner()
    return AppleSigner(certificate, environment["MAC_NOTARY_KEY"], environment["MAC_NOTARY_KEY_ID"],
                       environment["MAC_NOTARY_ISSUER"])
