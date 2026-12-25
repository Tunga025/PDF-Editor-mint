"""What the program needs to know about the computer. Windows and macOS each fill in their own answers.

These defaults also serve Linux, where the program is developed and tested.
"""
from pathlib import Path


class System:
    name = "Windows"
    undo_key = "Ctrl+Z"
    finish_key = "Ctrl+Enter"
    pixels_per_point = None  # None: the screen decides
    can_choose_default_program = False
    sets_window_icon = True
    shortcuts = {
        "merge": "Ctrl+M", "next": "F3", "previous": "Shift+F3", "full screen": "F11",
        "read": "F5", "select": "F6", "text": "F7", "erase": "F8",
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

    def build_menu_bar(self, window):
        """Windows keeps every command in the tool bar, so there is nothing to build."""

    def choose_default_program(self, window):
        """Help the person make this the program that opens PDF files."""
