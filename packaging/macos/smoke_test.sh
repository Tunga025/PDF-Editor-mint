#!/bin/bash
# Install the built disk image like a person would, open a PDF from Finder's side and take pictures.
# Usage: packaging/macos/smoke_test.sh IMAGE.dmg PICTURES_FOLDER
set -euo pipefail
image=$1 out=$2
here=$(cd "$(dirname "$0")" && pwd)
app="/Applications/PDF ไทย.app"
mkdir -p "$out"
sw_vers; uname -m
mount=$(hdiutil attach "$image" -nobrowse | grep -o '/Volumes/.*')
ditto "$mount/PDF ไทย.app" "$app"
hdiutil detach "$mount" >/dev/null
codesign --verify --deep --strict "$app"
file="$HOME/Documents/ทดสอบ น้ำผู้ใหญ่.pdf"
mkdir -p "$HOME/Documents"; cp "$here/../../tests/data/chrome.pdf" "$file"

shot() { sleep "$2"; screencapture -x "$out/$1.png" || echo "no picture: $1"; }
running() { pgrep -f "$app/Contents/MacOS/PDFThai" >/dev/null; }

open "$app"
shot start 12
running || { echo "the program did not stay open"; exit 1; }
open -a "$app" "$file"          # the same event Finder sends for a double click
shot reading 6
osascript -e 'tell application "System Events" to keystroke "2" using command down' || echo "no keyboard access"
shot editing 3
running || { echo "the program stopped after opening a file"; exit 1; }
# Qt answers "cancelled" and then closes by itself, so what counts is whether the program is gone.
osascript -e 'tell application id "com.pdfthai.editor" to quit' || true
for _ in $(seq 20); do running || break; sleep 0.5; done
if running; then echo "the program did not quit"; exit 1; fi
defaults read com.pdfthai.PDFThai recent | tee "$out/recent.txt"
python3 - "$out/recent.txt" <<'PY'
import json, sys, unicodedata
rows = json.loads(open(sys.argv[1], encoding="utf-8").read())
assert "น้ำผู้ใหญ่" in unicodedata.normalize("NFC", rows[0][0]), rows
PY
for log in "$HOME/Library/Application Support/PDFThai/PDFThai/error.log"; do
  if [ -e "$log" ]; then cat "$log"; exit 1; fi
done
echo "smoke test passed"
