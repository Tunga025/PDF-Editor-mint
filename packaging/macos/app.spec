# PyInstaller recipe for the macOS app; build.py runs it.
from os.path import dirname, join, normpath
from pathlib import Path

ROOT = Path(SPECPATH).parents[1]
QT = ("QtCore", "QtGui", "QtWidgets", "QtSvg", "QtPrintSupport", "QtDBus")  # QtGui itself needs QtDBus
PLUGINS = ("platforms/libqcocoa.dylib", "styles/libqmacstyle.dylib")


def wanted(entry):
    name, source, kind = entry
    # A link is worth keeping only while the file it points at is kept.
    return used(name) and (kind != "SYMLINK" or used(normpath(join(dirname(name), source))))


def used(name):
    """PyInstaller brings all of Qt's plugins, and with them parts of Qt this program never uses."""
    for start, keep in (("PySide6/Qt/plugins/", PLUGINS), ("PySide6/Qt/lib/", tuple(f"{q}.framework" for q in QT))):
        if name.startswith(start):
            return name[len(start):].startswith(keep)
    return not name.startswith(("PySide6/Qt/translations/", "PySide6/Qt/qml/"))


a = Analysis([str(ROOT / "main.py")], pathex=[str(ROOT)],
             datas=[(str(ROOT / "fonts"), "fonts"), (str(ROOT / "data"), "data"), (str(ROOT / "LICENSES.txt"), ".")],
             excludes=["pdfthai.system.windows", "tkinter", "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtTest"])
a.binaries = [e for e in a.binaries if wanted(e)]
a.datas = [e for e in a.datas if wanted(e)]
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="PDFThai", console=False, target_arch="universal2")
app = BUNDLE(COLLECT(exe, a.binaries, a.datas, name="PDFThai"), name="PDFThai.app",
             icon=str(ROOT / "build" / "mac" / "icon.icns"), bundle_identifier="com.pdfthai.editor")
