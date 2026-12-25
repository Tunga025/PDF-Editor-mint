"""Program start."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QLocale, QSettings, Qt, QTimer
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication, QDialog

from . import theme
from .crashguard import CrashGuard
from .fonts import BUNDLED, Catalogue
from .mainwindow import MainWindow
from .mergedialog import MergeDialog
from .settings import recent_files, remember_file
from .thaiqt import ThaiTranslator
from .watermarkdialog import WatermarkDialog

__all__ = ["Application", "BUNDLED", "Catalogue", "MainWindow", "MergeDialog", "QDesktopServices", "QDialog",
           "QSettings", "WatermarkDialog", "main", "recent_files", "remember_file", "theme"]


class Application(QApplication):
    """macOS hands over double-clicked files as events, sometimes before the window exists."""
    window, waiting = None, None

    def event(self, event):
        if event.type() == QEvent.Type.FileOpen and event.file():
            self.waiting = event.file()
            QTimer.singleShot(0, self.open_waiting)
            return True
        return super().event(event)

    def open_waiting(self):
        if self.window and self.waiting and QApplication.activeModalWidget():
            QTimer.singleShot(500, self.open_waiting)  # let the person finish the open question first
        elif self.window and self.waiting:
            path, self.waiting = self.waiting, None
            self.window.open(path)


def main(argv=None):
    argv = sys.argv if argv is None else argv
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PDFThai.Editor")
    QApplication.setOrganizationName("PDFThai")
    QApplication.setApplicationName("PDFThai")
    # Arabic numerals everywhere, even where Windows is set to show Thai digits.
    numerals = QLocale(QLocale.Language.Thai, QLocale.Country.Thailand)
    if numerals.zeroDigit() != "0":
        numerals = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    numerals.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
    QLocale.setDefault(numerals)
    app = Application(argv)
    app.setStyle("Fusion")
    app.installTranslator(ThaiTranslator(app))
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)  # the page and the window are always light
    for f in BUNDLED.glob("*.ttf"):
        QFontDatabase.addApplicationFont(str(f))
    theme.apply(app)
    picture = Path(__file__).resolve().parent.parent / "data" / "icon.png"
    app.setWindowIcon(QIcon(str(picture)))
    window = MainWindow(Catalogue())
    CrashGuard(window).install()
    window.show()
    app.window = window
    app.open_waiting()
    if len(argv) > 1 and os.path.exists(argv[1]):
        window.load(argv[1])
    return app.exec()
