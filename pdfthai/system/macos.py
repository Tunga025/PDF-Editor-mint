"""macOS 12 or later, on Intel and Apple silicon."""
import subprocess
import sys
from pathlib import Path

from .. import NAME
from .base import System
from ..language import tr

_ALERT = ("on run argv", "display alert (item 1 of argv) message (item 2 of argv)", "end run")


class MacOS(System):
    name = "macOS"
    undo_key = "⌘Z"
    finish_key = "⌘↩"
    pixels_per_point = 4 / 3  # a Mac shows a point as 1 pixel; the design was made for 4/3
    can_choose_default_program = True
    turns_paper_while_printing = False  # pages turn on the paper instead
    starts_again_for_files = False  # macOS sends files to the program that is running
    sets_window_icon = False  # the Dock shows the icon of the app itself
    # Qt calls the Command key Ctrl and the Control key Meta. Cmd+M and the F keys belong to macOS.
    update_home = "https://github.com/Tunga025/PDF-Editor-mint-macOS-"
    shortcuts = {
        "merge": "Ctrl+Shift+M", "next": "Ctrl+G", "previous": "Ctrl+Shift+G", "full screen": "Meta+Ctrl+F",
        "next file": "Meta+Tab", "previous file": "Meta+Shift+Tab", "read": "Ctrl+1", "select": "Ctrl+2", "text": "Ctrl+3", "remove watermark": "Ctrl+4", "highlight": "Ctrl+5",
    }

    update_manifest = "https://raw.githubusercontent.com/Tunga025/PDF-Editor-mint-macOS-/download/latest.json"

    def update_obstacle(self):
        from .macos_update import installed_app, obstacle
        return obstacle(installed_app())

    def download(self, url, path, progress):
        from .macos_update import download
        return download(url, path, progress)

    def install_update(self, path):
        """The new app takes over once this program quits. Raises UpdateError when the file is not right."""
        from .macos_update import MacUpdate, installed_app
        update = MacUpdate(installed_app(), path)
        update.prepare()
        update.swap_after_quit()
        return True

    def font_folders(self):
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"]

    def log_folder(self):
        return Path.home() / "Library" / "Application Support" / "PDFThai" / "PDFThai"

    def show_start_error(self, text):
        if not getattr(sys, "frozen", False):  # started from a terminal, which shows the error itself
            return False
        script = [part for line in _ALERT for part in ("-e", line)]
        return subprocess.run(["osascript", *script, tr("เปิดโปรแกรมไม่สำเร็จ"), text], check=False).returncode == 0

    def shortcut_text(self, sequence):
        return sequence.toString(sequence.SequenceFormat.NativeText)

    def create_application(self, arguments):
        from .macos_window import MacApplication
        return MacApplication(arguments)

    def connect_window(self, application, window):
        from .macos_update import installed_app, take_new_name
        application.connect_window(window)
        application.aboutToQuit.connect(lambda: take_new_name(installed_app(), NAME))

    def build_menu_bar(self, window):
        from .macos_window import build_menu_bar
        build_menu_bar(window)

    def join_title_row(self, window, row):
        from .macos_window import TitleRow
        TitleRow(window, row)

    def choose_default_program(self, window):
        """macOS lets only the person choose, in Finder."""
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(window, NAME, tr("ใน Finder คลิกขวาที่ไฟล์ PDF แล้วเลือก รับข้อมูล (Get Info)\n"
                                                 "ที่หัวข้อ เปิดด้วย (Open with) เลือก {} แล้วกด เปลี่ยนทั้งหมด (Change All)", NAME))
