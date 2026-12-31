"""What the program needs to know about the computer. Windows and macOS each fill in their own answers.

These defaults also serve Linux, where the program is developed and tested.
"""
import urllib.request
from pathlib import Path

from ..language import tr


class UpdateError(Exception):
    """The new version could not be fetched or is not what it should be."""


class System:
    name = "Windows"
    undo_key = "Ctrl+Z"
    finish_key = "Ctrl+Enter"
    pixels_per_point = None  # None: the screen decides
    can_choose_default_program = False
    sets_window_icon = True
    starts_again_for_files = True       # a double click on a file starts the program a second time
    turns_paper_while_printing = True   # pages of one print job may lie and stand
    update_home = "https://github.com/Tunga025/PDF-Editor-mint"   # new versions come from here and nowhere else
    shortcuts = {
        "merge": "Ctrl+M", "next": "F3", "previous": "Shift+F3", "full screen": "F11",
        "next file": "Ctrl+Tab", "previous file": "Ctrl+Shift+Tab", "read": "F5", "select": "F6", "text": "F7", "remove watermark": "F8", "highlight": "F9",
    }

    def font_folders(self) -> list[Path]:
        return [Path("/usr/share/fonts")]

    def log_folder(self) -> Path:
        return Path.home() / "PDFThai" / "PDFThai"

    def show_start_error(self, text: str) -> bool:
        """Tell the person without using a window of our own. False means it could not be shown."""
        return False

    def shortcut_text(self, sequence) -> str:
        return sequence.toString()

    def create_application(self, arguments):
        from PySide6.QtWidgets import QApplication
        return QApplication(arguments)

    def connect_window(self, application, window):
        """Called once the main window is on the screen."""

    def let_window_come_forward(self):
        """Allow the window that is open already to put itself in front of the others."""

    def build_menu_bar(self, window):
        """Windows keeps every command in the tool bar, so there is nothing to build."""

    def join_title_row(self, window, row):
        """Called before the window is shown, when its first row is ready to take the place of the title bar."""

    # -- printers --------------------------------------------------------

    def printer_settings(self):
        """Opens the settings window of a printer: ask(window, printer name, settings) and give(QPrinter, settings).

        None when this computer has no such window. Its own print window is then used instead.
        """
        return None

    # -- new versions ----------------------------------------------------

    @property
    def update_manifest(self) -> str:
        """Address of the small file that tells which version is the newest."""
        return self.update_home + "/raw/download/latest.json"

    @property
    def update_page(self) -> str:
        """The page for people who have to download a version themselves."""
        return self.update_home + "/tree/download"

    def download(self, url, path, progress) -> bool:
        """Save an address as a file. False when it is not complete, for instance because progress(done, total) answered False."""
        with urllib.request.urlopen(url, timeout=20) as source, open(path, "wb") as target:
            total, done = int(source.headers.get("Content-Length") or 0), 0
            while part := source.read(1 << 16):
                target.write(part)
                done += len(part)
                if not progress(done, total):
                    return False
        return True

    def update_obstacle(self) -> str | None:
        """Why this copy of the program cannot replace itself, in words for people. None when it can."""
        return tr("ติดตั้งเวอร์ชันใหม่จากในโปรแกรมนี้ไม่ได้")

    def install_update(self, path) -> bool:
        """Start what installs the file once the program has closed and then opens it again. Raises UpdateError.

        It can take a while, so it is called in a second thread.
        """
        return False

    def choose_default_program(self, window):
        """Help the person make this the program that opens PDF files."""
