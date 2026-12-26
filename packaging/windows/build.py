"""Build the Windows installer on Linux: python3 packaging/windows/build.py OUTPUT.exe

Needs: pip, fonttools, makensis (nsis), x86_64-w64-mingw32-gcc and, for the plugin that draws the installer, i686-w64-mingw32-gcc.
"""
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

from fontTools.ttLib import TTFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from pdfthai import LABEL, NAME, VERSION  # noqa: E402

WORK = ROOT / "build"
STAGE = WORK / "stage"
PYTHON = "3.13.17"
WHEELS = ["pymupdf==1.28.2", "PySide6-Essentials==6.12.1", "shiboken6==6.12.1", "uharfbuzz==0.57.0", "fonttools==4.69.1"]
QT = ("Core", "Gui", "Network", "Widgets", "Svg", "PrintSupport")
STDLIB_SKIP = ("test/", "idlelib/", "tkinter/", "turtledemo/", "ensurepip/", "lib2to3/", "site-packages/", "venv/", "pydoc_data/")
DLL_SKIP = ("tcl", "tk", "_tkinter", "_test", "_ctypes_test", "xxlimited", "sqlite", "_sqlite")


def fetch():
    cache = WORK / "download"
    cache.mkdir(parents=True, exist_ok=True)
    python = cache / f"python-{PYTHON}.zip"
    if not python.exists():
        url = f"https://api.nuget.org/v3-flatcontainer/python/{PYTHON}/python.{PYTHON}.nupkg"
        urllib.request.urlretrieve(url, python)
    if not list(cache.glob("*.whl")):
        subprocess.run([sys.executable, "-m", "pip", "download", "-q", "-d", cache, "--platform", "win_amd64",
                        "--python-version", "3.13", "--only-binary=:all:", "--no-deps", *WHEELS], check=True)
    return python, sorted(cache.glob("*.whl"))


def put(archive, name, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(archive.read(name))


def add_python(package):
    with zipfile.ZipFile(package) as z:
        for name in z.namelist():
            if not name.startswith("tools/") or name.endswith("/"):
                continue
            rel = name[6:]
            base = rel.rsplit("/", 1)[-1]
            if rel in ("python313.dll", "python3.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
                put(z, name, STAGE / rel)
            elif rel == "LICENSE.txt":
                put(z, name, STAGE / "licenses" / "Python.txt")
            elif rel.startswith("DLLs/") and base.endswith((".pyd", ".dll")) and not base.startswith(DLL_SKIP):
                put(z, name, STAGE / "lib" / "dlls" / base)
            elif rel.startswith("Lib/") and not rel[4:].startswith(STDLIB_SKIP) and "__pycache__" not in rel:
                put(z, name, STAGE / "lib" / "std" / rel[4:])


# PNG and BMP pictures need none. JPG and WebP are what photos of signatures are.
PLUGINS = {"plugins/platforms/qwindows.dll", "plugins/styles/qmodernwindowsstyle.dll", "plugins/imageformats/qico.dll",
           "plugins/imageformats/qjpeg.dll", "plugins/imageformats/qwebp.dll"}


def wanted(name):
    if name.startswith("PySide6/"):
        rel = name[8:]
        if rel.startswith("plugins/"):
            return rel in PLUGINS
        if "/" in rel:
            return False
        if rel in ("__init__.py", "_config.py", "_git_pyside_version.py", "pyside6.abi3.dll"):
            return True
        if rel.endswith(".pyd"):
            return rel in {f"Qt{m}.pyd" for m in QT}
        if rel.startswith("Qt6"):
            return rel in {f"Qt6{m}.dll" for m in QT}
        return rel.lower().startswith(("msvcp140", "vcruntime140"))
    if name.startswith("pymupdf/layout/") or name.startswith("pymupdf/mupdf-devel/"):
        return False  # layout analysis models are not used
    return not name.endswith((".pyi", ".lib", ".h"))


def add_wheels(wheels):
    for wheel in wheels:
        with zipfile.ZipFile(wheel) as z:
            for name in z.namelist():
                low = name.lower()
                if name.endswith("/"):
                    continue
                if ".dist-info/" in name:
                    if any(k in low for k in ("license", "copying", "/metadata")):
                        put(z, name, STAGE / "licenses" / wheel.name.split("-")[0] / name.rsplit("/", 1)[-1])
                elif ".data/" not in name and wanted(name):
                    put(z, name, STAGE / "lib" / "site" / name)
    missing = [plugin for plugin in PLUGINS if not (STAGE / "lib" / "site" / "PySide6" / plugin).exists()]
    if missing:
        raise SystemExit(f"Qt no longer has {', '.join(missing)}")


def add_app():
    for part in ("pdfthai", "fonts", "data"):
        shutil.copytree(ROOT / part, STAGE / "app" / part, ignore=shutil.ignore_patterns("__pycache__", "macos*.py"))
    shutil.copy(ROOT / "main.py", STAGE / "app")
    shutil.copy(ROOT / "LICENSES.txt", STAGE / "licenses" / "README.txt")
    # Paths Python may use; nothing outside this folder is ever searched.
    (STAGE / "python313._pth").write_text("lib\\std\nlib\\dlls\nlib\\site\napp\n")


def fill_in(name):
    """A copy of a source file with the program's name and version put in. It stays beside the files it refers to."""
    text = (HERE / name).read_text("utf-8")
    for mark, value in (("@NAME@", NAME), ("@LABEL@", LABEL), ("@NUMBERS@", VERSION.replace(".", ","))):
        text = text.replace(mark, value)
    path = WORK / name
    path.write_text(text, "utf-8")
    return path


def count_families(fonts):
    names = (TTFont(path, lazy=True)["name"] for path in fonts.glob("*.ttf"))
    return len({name.getDebugName(16) or name.getDebugName(1) for name in names})


def list_files(first_percent=5, last_percent=95):
    """The lines of the installer that lay out the program's files, with how far it is in between. The fonts come last."""
    fonts = STAGE / "app" / "fonts"
    files = sorted((path for path in STAGE.rglob("*") if path.is_file()), key=lambda path: (fonts in path.parents, path.parent, path.name))
    total = sum(path.stat().st_size for path in files)
    lines, folder, done, shown = [], None, 0, 0
    for path in files:
        percent = first_percent + (last_percent - first_percent) * done // total
        if percent != shown:
            lines.append(f'!insertmacro PERCENT "" {percent}')
            shown = percent
        if path.parent != folder:
            if fonts in path.parents and (folder is None or fonts not in (folder, *folder.parents)):
                lines.append(f'!insertmacro STEP "กำลังเพิ่มฟอนต์ไทย {count_families(fonts)} แบบ"')
            folder = path.parent
            inside = str(folder.relative_to(STAGE)).replace("/", "\\")
            lines.append('SetOutPath "$INSTDIR"' if inside == "." else f'SetOutPath "$INSTDIR\\{inside}"')
        lines.append(f'File "{path}"')
        done += path.stat().st_size
    listing = WORK / "files.nsh"
    listing.write_text("\n".join(lines) + "\n", "utf-8-sig")
    return listing, round(total / 1e6, -1)


def build_plugin():
    folder = WORK / "plugin"
    folder.mkdir(exist_ok=True)
    subprocess.run(["i686-w64-mingw32-gcc", "-O2", "-s", "-shared", "-static", "-municode", HERE / "cover.c", "-o", folder / "cover.dll",
                    "-lusp10", "-lshlwapi", "-lgdi32", "-luser32", "-Wl,--kill-at"], check=True)
    return folder


def main(out):
    shutil.rmtree(STAGE, ignore_errors=True)
    python, wheels = fetch()
    add_python(python)
    add_wheels(wheels)
    add_app()
    subprocess.run([sys.executable, "-m", "compileall", "-q", "--invalidation-mode", "unchecked-hash",
                    STAGE / "lib" / "std", STAGE / "lib" / "site", STAGE / "app"], check=False)
    subprocess.run(["x86_64-w64-mingw32-windres", "-I", HERE, fill_in("launcher.rc"), "-O", "coff", "-o", WORK / "rc.o"], cwd=HERE, check=True)
    subprocess.run(["x86_64-w64-mingw32-gcc", "-O2", "-municode", "-mwindows", "-static", fill_in("launcher.c"), WORK / "rc.o",
                    "-o", STAGE / "PDFThai.exe"], cwd=HERE, check=True)
    files, megabytes = list_files()
    subprocess.run(["makensis", "-V2", "-WX", "-INPUTCHARSET", "UTF8", f"-DFILES={files}", f"-DMEGABYTES={megabytes:.0f}", f"-DPLUGIN={build_plugin()}",
                    f"-DOUT={Path(out).resolve()}", f"-DSTAGE={STAGE}", f"-DVERSION={VERSION}",
                    f"-DLABEL={LABEL}", f"-DAPP={NAME}", "installer.nsi"],
                   cwd=HERE, check=True)


if __name__ == "__main__":
    main(sys.argv[1])
