"""Windows 10 and 11."""
import os
import subprocess
import sys
from pathlib import Path

from .. import NAME
from .base import System
from ..language import tr


class Windows(System):
    can_choose_default_program = True

    def font_folders(self):
        folders = [Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"]
        if os.environ.get("LOCALAPPDATA"):
            folders.append(Path(os.environ["LOCALAPPDATA"]) / "Microsoft" / "Windows" / "Fonts")
        return folders

    def log_folder(self):
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "PDFThai" / "PDFThai"

    def show_start_error(self, text):
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, tr("เปิดโปรแกรมไม่สำเร็จ\n"
                                                  "\n"
                                                  "{}", text), NAME, 0x10)
        return True

    def create_application(self, arguments):
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PDFThai.Editor")
        return super().create_application(arguments)

    def let_window_come_forward(self):
        import ctypes
        anyone = -1
        ctypes.windll.user32.AllowSetForegroundWindow(anyone)

    def printer_settings(self):
        from .windows_printer import DriverSettings
        try:
            return DriverSettings()
        except (OSError, AttributeError):  # a library or a function in it is missing
            return None

    def update_obstacle(self):
        if (Path(sys.executable).parent / "Uninstall.exe").exists():
            return None
        return super().update_obstacle()

    def install_update(self, path):
        """The installer waits for this program to close, and opens it again when it is done."""
        subprocess.Popen([str(path), "/UPDATE"], cwd=Path(path).parent, close_fds=True,
                         creationflags=subprocess.DETACHED_PROCESS)
        return True

    def choose_default_program(self, window):
        """Windows lets only the person choose; open its page for that."""
        from PySide6.QtWidgets import QMessageBox
        QMessageBox.information(window, NAME, tr("หน้าตั้งค่าของ Windows จะเปิดขึ้น\n"
                                                 "ค้นหา .pdf ในหน้านั้น แล้วเลือก {}", NAME))
        os.startfile("ms-settings:defaultapps")
