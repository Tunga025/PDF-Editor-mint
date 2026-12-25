"""Put a tested disk image on the download-macos branch: python3 packaging/macos/publish.py ARTIFACTS_FOLDER

GitHub Actions runs this after every test has passed.
"""
import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT))
from pdfthai import LABEL  # noqa: E402

BRANCH = "download-macos"
SITE = ROOT / "build" / "site"


def git(*command, check=True):
    return subprocess.run(["git", *map(str, command)], cwd=SITE if SITE.exists() else HERE, check=check).returncode


def main(got):
    image, = (got / "dmg").glob("*.dmg")
    name = f"PDFThai-macOS-{LABEL.lower().replace(' ', '-')}.dmg"
    if git("fetch", "--depth=1", "origin", f"{BRANCH}:refs/remotes/origin/{BRANCH}", check=False) == 0:
        git("worktree", "add", "-B", BRANCH, SITE, f"origin/{BRANCH}")
    else:
        git("worktree", "add", "--orphan", "-b", BRANCH, SITE)
    shutil.copy(image, SITE / name)
    shutil.copy(got / "pictures-macos-26" / "editing.png", SITE / "screenshot.png")
    for folder in got.glob("pictures-*"):
        for picture in folder.glob("*.png"):
            target = SITE / "test-pictures" / f"{folder.name[9:]}-{picture.name}"
            target.parent.mkdir(exist_ok=True)
            shutil.copy(picture, target)
    page = (HERE / "download-page.md").read_text("utf-8")
    for word, value in (("LABEL", LABEL), ("FILE", name), ("HASH", hashlib.sha256(image.read_bytes()).hexdigest())):
        page = page.replace(word, value)
    (SITE / "README.md").write_text(page, "utf-8")
    git("add", "-A")
    git("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
        "commit", "-m", f"PDF Thai {LABEL} for macOS")
    git("push", "origin", BRANCH)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
