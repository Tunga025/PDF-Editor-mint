"""Build the macOS disk image on a Mac: python3 packaging/build_mac.py OUTPUT.dmg

One app for Intel and Apple silicon. Needs the universal2 Python from python.org and
    pip install pyinstaller==6.22.3 delocate==0.13.0
The parts are older than on Windows on purpose: these are the last ones that still
run on Intel Macs and on macOS 12.
"""
import plistlib
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from pdfthai import LABEL, VERSION  # noqa: E402

WORK = ROOT / "build" / "mac"
APP = WORK / "dist" / "PDF ไทย.app"
MACOS = "12.0"
WHEELS = ["PySide6-Essentials==6.9.3", "shiboken6==6.9.3", "uharfbuzz==0.57.0", "fonttools==4.69.1"]
PYMUPDF = "pymupdf==1.28.2"  # has no single wheel for both chips, so the two are joined


def run(*command, **more):
    print("+", *command, flush=True)
    return subprocess.run([str(c) for c in command], check=True, **more)


def install():
    wheels = WORK / "wheels"
    pip = (sys.executable, "-m", "pip")
    for tag in ("macosx_10_15_x86_64", "macosx_11_0_arm64"):
        run(*pip, "download", "-q", "-d", wheels, "--platform", tag, "--only-binary=:all:", "--no-deps", PYMUPDF)
    intel, = wheels.glob("*x86_64.whl")
    arm, = wheels.glob("*arm64.whl")
    run("delocate-merge", intel, arm, "-w", wheels / "both")
    joined, = (wheels / "both").glob("*.whl")
    run(*pip, "install", "-q", "--force-reinstall", "--no-deps", joined, *WHEELS)


def make_icon():
    folder = WORK / "icon.iconset"
    folder.mkdir()
    for size in (16, 32, 128, 256, 512):
        for scale, mark in ((1, ""), (2, "@2x")):
            run("sips", "-z", size * scale, size * scale, HERE / "icon-mac.png", "--out",
                folder / f"icon_{size}x{size}{mark}.png", stdout=subprocess.DEVNULL)
    run("iconutil", "-c", "icns", folder, "-o", WORK / "icon.icns")


def make_app():
    data = []
    for source, target in (("fonts", "fonts"), ("data", "data"), ("LICENSES.txt", ".")):
        data += ["--add-data", f"{ROOT / source}:{target}"]
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--name", "PDFThai",
        "--target-arch", "universal2", "--osx-bundle-identifier", "com.pdfthai.editor", "--icon", WORK / "icon.icns",
        "--exclude-module", "tkinter", "--exclude-module", "PySide6.QtNetwork", "--exclude-module", "PySide6.QtQml",
        "--distpath", WORK / "dist", "--workpath", WORK / "work", "--specpath", WORK, *data, ROOT / "main.py")
    (WORK / "dist" / "PDFThai.app").rename(APP)
    plist = APP / "Contents" / "Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update({
        "CFBundleName": "PDF ไทย", "CFBundleDisplayName": "PDF ไทย",
        "CFBundleShortVersionString": VERSION, "CFBundleVersion": VERSION,
        "CFBundleDevelopmentRegion": "th", "CFBundleLocalizations": ["th", "en"],
        "LSMinimumSystemVersion": MACOS, "LSApplicationCategoryType": "public.app-category.productivity",
        "NSHighResolutionCapable": True, "NSRequiresAquaSystemAppearance": True,
        "CFBundleDocumentTypes": [{
            "CFBundleTypeName": "PDF", "CFBundleTypeRole": "Editor", "LSHandlerRank": "Alternate",
            "LSItemContentTypes": ["com.adobe.pdf"]}],
    })
    plist.write_bytes(plistlib.dumps(info))
    # Changing Info.plist breaks the seal. "-" is a signature without a certificate; Apple silicon needs at least that.
    run("codesign", "--force", "--deep", "--sign", "-", APP)


def check():
    """Every program file must hold both chips and accept the oldest macOS we promise."""
    bad = []
    count = 0
    for f in APP.rglob("*"):
        if f.is_symlink() or not f.is_file() or f.open("rb").read(4) not in (b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe"):
            continue
        count += 1
        chips = subprocess.run(["lipo", "-archs", f], capture_output=True, text=True, check=True).stdout.split()
        if not {"x86_64", "arm64"} <= set(chips):
            bad.append(f"{f.name}: {chips}")
        load = subprocess.run(["otool", "-arch", "all", "-l", f], capture_output=True, text=True, check=True).stdout
        for m in re.findall(r"minos (\S+)|LC_VERSION_MIN_MACOSX\n\s+cmdsize \d+\n\s+version (\S+)", load):
            need = m[0] or m[1]
            if [int(n) for n in need.split(".")] > [int(n) for n in MACOS.split(".")]:
                bad.append(f"{f.name}: needs macOS {need}")
    if bad or not count:
        sys.exit("not usable on every Mac:\n" + "\n".join(bad))
    print(f"{count} program files, all for Intel and Apple silicon, macOS {MACOS} or later")


def make_image(out):
    disk = WORK / "disk"
    disk.mkdir()
    run("ditto", APP, disk / APP.name)
    (disk / "Applications").symlink_to("/Applications")
    shutil.copy(HERE / "mac-readme.txt", disk / "อ่านก่อนติดตั้ง.txt")
    out.unlink(missing_ok=True)
    run("hdiutil", "create", "-volname", f"PDF ไทย {LABEL}", "-srcfolder", disk, "-fs", "HFS+", "-format", "UDZO", out)


def main(out):
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    install()
    make_icon()
    make_app()
    check()
    make_image(Path(out).resolve())


if __name__ == "__main__":
    main(sys.argv[1])
