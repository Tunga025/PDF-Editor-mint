"""Replacing the installed Mac app with a newer one from a disk image.

A running app can't swap itself. So the new app is checked and laid beside the old one first,
and a small shell script makes the swap once this program has quit.
"""
import os
import plistlib
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

from ..language import tr
from .base import UpdateError

# When the person stays in the program after all, the script gives up. When anything fails, the old app comes back
# and the disk image opens, so that the person can drag the new one over.
_SWAP = """
process=$1 app=$2 new=$3 old=$4 image=$5 opener=$6 tries=$7
while kill -0 "$process" 2>/dev/null; do
  tries=$((tries - 1)); [ "$tries" -gt 0 ] || { rm -rf "$new"; exit 0; }
  sleep 0.2
done
[ -d "$new" ] || exit 0
give_up() { rm -rf "$new"; "$opener" "$app"; "$opener" "$image"; exit 1; }
mv "$app" "$old" || give_up
mv "$new" "$app" || { mv "$old" "$app"; give_up; }
"$opener" "$app" || { mv "$app" "$new"; mv "$old" "$app"; give_up; }
rm -rf "$old" "$image"
"""
_RENAME = """
while kill -0 "$1" 2>/dev/null; do sleep 0.2; done
[ -d "$2" ] && [ ! -e "$3" ] && mv "$2" "$3"
"""
_SECONDS_TO_QUIT = 120


def installed_app(executable=None) -> Path | None:
    """The .app this program runs from, or None when it runs from its source."""
    folder = Path(executable or sys.executable).resolve().parent
    app = folder.parent.parent
    return app if folder.name == "MacOS" and app.suffix == ".app" else None


def obstacle(app: Path | None) -> str | None:
    """Why the app can't replace itself, for the person to read; None when it can."""
    if app is None:
        return tr("โปรแกรมนี้ไม่ได้เปิดจากแอปที่ติดตั้งไว้ จึงอัปเดตเองไม่ได้")
    # macOS runs an app that was never moved out of its download from a hidden, read-only place.
    if app.is_relative_to("/Volumes") or "AppTranslocation" in app.parts:
        return tr("ลากโปรแกรมไปไว้ใน Applications ก่อน แล้วเปิดจากที่นั่น จึงจะอัปเดตได้")
    if not (os.access(app.parent, os.W_OK) and os.access(app, os.W_OK)):
        return tr("บัญชีนี้ไม่มีสิทธิ์เปลี่ยนโปรแกรมที่ติดตั้งไว้ ให้ดาวน์โหลดมาติดตั้งเอง")
    return None


def take_new_name(app: Path | None, name: str, process=None):
    """An update keeps the file name of the app it replaces. After this program has quit the app gets its present name.

    Nothing happens while an update waits for the same moment, or when another app has that name already.
    """
    if obstacle(app) or app.name == f"{name}.app" or _beside(app, "new").exists():
        return None
    return _start_script(_RENAME, process or os.getpid(), app, app.with_name(f"{name}.app"))


def _beside(app, kind):
    return app.with_name(f".{app.stem}-{kind}.app")


def _start_script(script, *arguments):
    """Runs on by itself when this program is gone."""
    return subprocess.Popen(["/bin/sh", "-c", script, "update", *map(str, arguments)], start_new_session=True,
                            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class MacUpdate:
    def __init__(self, app: Path, image: Path):
        self._app, self._image = app, image
        self._new, self._old = _beside(app, "new"), _beside(app, "old")

    def prepare(self):
        """Lay the new app beside the installed one. Raises UpdateError and leaves nothing behind when it is not right."""
        self.cancel()
        shutil.rmtree(self._old, ignore_errors=True)
        try:
            with self._opened_image() as folder:
                _run("/usr/bin/ditto", self._only_app(folder), self._new)
            self._check()
        except (OSError, subprocess.CalledProcessError) as error:
            self.cancel()
            raise UpdateError(tr("ไฟล์อัปเดตไม่สมบูรณ์ ลองใหม่อีกครั้ง")) from error
        except UpdateError:
            self.cancel()
            raise

    def swap_after_quit(self, process=None, opener="/usr/bin/open", seconds=_SECONDS_TO_QUIT):
        """Returns at once; the swap waits until this program is gone."""
        return _start_script(_SWAP, process or os.getpid(), self._app, self._new, self._old, self._image, opener,
                             int(seconds * 5))

    def cancel(self):
        """Without the new app the waiting script does nothing."""
        shutil.rmtree(self._new, ignore_errors=True)

    @contextmanager
    def _opened_image(self):
        folder = Path(tempfile.mkdtemp(prefix="PDFEditorMint-update-"))
        _run("/usr/bin/hdiutil", "attach", self._image, "-nobrowse", "-readonly", "-mountpoint", folder)
        try:
            yield folder
        finally:
            subprocess.run(["/usr/bin/hdiutil", "detach", str(folder), "-force"], capture_output=True, check=False)
            folder.rmdir()

    @staticmethod
    def _only_app(folder):
        apps = list(folder.glob("*.app"))
        if len(apps) != 1:
            raise UpdateError(tr("ไฟล์อัปเดตไม่สมบูรณ์ ลองใหม่อีกครั้ง"))
        return apps[0]

    def _check(self):
        _run("/usr/bin/codesign", "--verify", "--deep", "--strict", self._new)
        old, new = _information(self._app), _information(self._new)
        same_program = old["CFBundleIdentifier"] == new.get("CFBundleIdentifier")
        if not same_program or _version(new) <= _version(old):
            raise UpdateError(tr("ไฟล์ที่ดาวน์โหลดมาไม่ใช่เวอร์ชันใหม่ของโปรแกรมนี้"))


def _information(app):
    return plistlib.loads((app / "Contents" / "Info.plist").read_bytes())


def _version(information):
    return [int(number) for number in information["CFBundleShortVersionString"].split(".")]


def download(url: str, path: Path, progress) -> bool:
    """Fetch with macOS's own curl, which knows the certificates this Mac trusts; the packaged Python has none.

    progress(done, total) hears how far it is and returns False to stop. True means the file is complete.
    """
    headers = path.with_name(path.name + ".headers")
    command = ["/usr/bin/curl", "--fail", "--silent", "--location", "--proto", "=https", "--proto-redir", "=https",
               "--connect-timeout", "20", "--speed-limit", "1", "--speed-time", "60",
               "--dump-header", str(headers), "--output", str(path), url]
    with subprocess.Popen(command, stdin=subprocess.DEVNULL) as curl:
        while _still_running(curl):
            if progress(_size(path), _announced_size(headers)) is False:
                curl.terminate()
    headers.unlink(missing_ok=True)
    return curl.returncode == 0


def _still_running(process, seconds=0.1):
    try:
        process.wait(seconds)
    except subprocess.TimeoutExpired:
        return True
    return False


def _size(path):
    return path.stat().st_size if path.exists() else 0


def _announced_size(headers):
    """The last length counts: the answers before it only point to another address. 0 when it is not known yet."""
    text = headers.read_text("latin-1") if headers.exists() else ""
    lengths = re.findall(r"^content-length: *(\d+)", text, re.IGNORECASE | re.MULTILINE)
    return int(lengths[-1]) if lengths else 0


def _run(*command):
    return subprocess.run([str(part) for part in command], capture_output=True, check=True)
