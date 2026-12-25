"""Build the macOS disk image on a Mac: python3 packaging/build_mac.py OUTPUT.dmg

One app for Intel and Apple silicon. Needs the universal2 Python from python.org and
    pip install pyinstaller==6.22.3 delocate==0.13.0
The parts are older than on Windows on purpose: these are the last ones that still
run on Intel Macs and on macOS 12.

macOS warns about the app until Apple has checked it. With a paid Apple Developer account that happens here:
    MAC_SIGN_NAME   the certificate in the keychain, "Developer ID Application: NAME (TEAM)"
    MAC_NOTARY_KEY, MAC_NOTARY_KEY_ID, MAC_NOTARY_ISSUER   an App Store Connect API key (path of the .p8 file, two ids)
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
from mac_signing import choose_signer, program_files, run  # noqa: E402
from pdfthai import LABEL, VERSION  # noqa: E402

WORK = ROOT / "build" / "mac"
APP = WORK / "dist" / "PDF ไทย.app"
MACOS = "12.0"
WHEELS = ["PySide6-Essentials==6.9.3", "shiboken6==6.9.3", "uharfbuzz==0.57.0", "fonttools==4.69.1"]
PYMUPDF = "pymupdf==1.28.2"  # has no single wheel for both chips, so the two are joined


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
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", WORK / "dist",
        "--workpath", WORK / "work", HERE / "mac.spec")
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


def problems(program):
    """Why this file would not run on every Mac we promise; an empty list when it would."""
    chips = read_output("lipo", "-archs", program).split()
    if not {"x86_64", "arm64"} <= set(chips):
        return [f"{program.name}: only {chips}"]
    needs = re.findall(r"(?:minos|LC_VERSION_MIN_MACOSX\n\s+cmdsize \d+\n\s+version) (\S+)",
                       read_output("otool", "-arch", "all", "-l", program))
    return [f"{program.name}: needs macOS {need}" for need in needs if version_key(need) > version_key(MACOS)]


def read_output(*command):
    return subprocess.run([str(part) for part in command], capture_output=True, text=True, check=True).stdout


def version_key(version):
    return [int(number) for number in version.split(".")]


def check():
    run("codesign", "--verify", "--deep", "--strict", APP)
    programs = list(program_files(APP))
    if not programs:
        sys.exit("no program files found in the app")
    found = [f"{path}: a link to nothing" for path in APP.rglob("*") if path.is_symlink() and not path.exists()]
    for program in programs:
        found += problems(program)
    if found:
        sys.exit("not usable on every Mac:\n" + "\n".join(found))
    print(f"{len(programs)} program files, all for Intel and Apple silicon, macOS {MACOS} or later")


def make_image(out):
    disk = WORK / "disk"
    disk.mkdir()
    run("ditto", APP, disk / APP.name)
    (disk / "Applications").symlink_to("/Applications")
    shutil.copy(HERE / "mac-readme.txt", disk / "อ่านก่อนติดตั้ง.txt")
    out.unlink(missing_ok=True)
    run("hdiutil", "create", "-volname", f"PDF ไทย {LABEL}", "-srcfolder", disk, "-fs", "HFS+", "-format", "ULMO", out)
    if out.stat().st_size >= 100_000_000:
        sys.exit("GitHub takes no file of 100 MB or more")


def main(out):
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    install()
    make_icon()
    make_app()
    signer = choose_signer()
    signer.sign_app(APP)
    check()
    image = Path(out).resolve()
    make_image(image)
    signer.approve_image(image)


if __name__ == "__main__":
    main(sys.argv[1])
