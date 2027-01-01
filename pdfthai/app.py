"""Program start."""
import os
import sys
from pathlib import Path

from PySide6.QtCore import QLocale, QSettings, Qt
from PySide6.QtGui import QDesktopServices, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication, QDialog

from . import theme
from .crashguard import CrashGuard
from .fonts import BUNDLED, Catalogue
from .language import use_language
from .mainwindow import MainWindow
from .mergedialog import MergeDialog
from .onewindow import Reception, hand_over
from .settings import recent_files, remember_file, saved_language
from .system import SYSTEM
from .thaiqt import ThaiTranslator
from .watermarkdialog import WatermarkDialog

__all__ = ["BUNDLED", "Catalogue", "MainWindow", "MergeDialog", "QDesktopServices", "QDialog",
           "QSettings", "WatermarkDialog", "main", "recent_files", "remember_file", "theme"]


def main(argv=None):
    argv = sys.argv if argv is None else argv
    # The fonts of the computer are read in a second thread. Changing between threads more
    # often than Python's usual 5 ms keeps the window quick while that goes on.
    sys.setswitchinterval(0.0005)
    QApplication.setOrganizationName("PDFThai")
    QApplication.setApplicationName("PDFThai")
    # Arabic numerals everywhere, even where Windows is set to show Thai digits.
    numerals = QLocale(QLocale.Language.Thai, QLocale.Country.Thailand)
    if numerals.zeroDigit() != "0":
        numerals = QLocale(QLocale.Language.English, QLocale.Country.UnitedStates)
    numerals.setNumberOptions(QLocale.NumberOption.OmitGroupSeparator)
    QLocale.setDefault(numerals)
    app = SYSTEM.create_application(argv)
    paths = [os.path.abspath(path) for path in argv[1:] if os.path.exists(path)]
    if paths and SYSTEM.starts_again_for_files:
        SYSTEM.let_window_come_forward()
        if hand_over(paths):
            return 0
    app.setStyle("Fusion")
    app.installTranslator(ThaiTranslator(app))
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)  # the page and the window are always light
    # The interface uses these two by name. The other fonts are read when they are first shown.
    for f in (*BUNDLED.glob("Sarabun-*.ttf"), *BUNDLED.glob("Krub-*.ttf")):
        QFontDatabase.addApplicationFont(str(f))
    theme.apply(app)
    use_language(saved_language())
    picture = Path(__file__).resolve().parent.parent / "data" / "icon.ico"  # it has simpler drawings for the small sizes
    if SYSTEM.sets_window_icon:
        app.setWindowIcon(QIcon(str(picture)))
    window = MainWindow(Catalogue())
    CrashGuard(window).install()
    window.show()
    SYSTEM.connect_window(app, window)
    window.updater.look()
    if SYSTEM.starts_again_for_files:
        reception = Reception(window)
        reception.arrived.connect(lambda _: window.come_forward())
        reception.arrived.connect(window.receive)
    window.open_files(paths)
    return app.exec()
