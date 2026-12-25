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
explain_hang() {  # what the program is doing, for the log
  local id; id=$(pgrep -f "$app/Contents/MacOS/PDFThai" | head -1)
  ps -o pid,etime,time,%cpu,state -p "$id"; uptime
  screencapture -x "$out/stuck.png" || true
  osascript -e 'tell application "System Events" to get {name, role} of every window of (every process whose visible is true)' || true
  sample "$id" 3 -mayDie 2>/dev/null | sed -n '/Call graph/,/Total number/p' | cut -c1-170 | head -150
}
running() { pgrep -f "$app/Contents/MacOS/PDFThai" >/dev/null; }

open "$app"
shot start 12; echo "start: $(ps -o time=,%cpu= -p "$(pgrep -f "$app/Contents/MacOS/PDFThai" | head -1)")"
running || { echo "the program did not stay open"; exit 1; }
open -a "$app" "$file"          # the same event Finder sends for a double click
shot reading 6
osascript -e 'tell application "System Events" to keystroke "2" using command down' || echo "no keyboard access"
shot editing 3
running || { echo "the program stopped after opening a file"; exit 1; }
# Qt answers "cancelled" and then closes by itself, so what counts is whether the program is gone.
osascript -e 'with timeout of 30 seconds' -e 'tell application id "com.pdfthai.editor" to quit' -e 'end timeout' || true
for _ in $(seq 20); do running || break; sleep 0.5; done
if running; then explain_hang; echo "the program did not quit"; exit 1; fi
defaults export com.pdfthai.PDFThai "$out/settings.plist"
python3 - "$out/settings.plist" <<'PY'
import json, plistlib, sys, unicodedata
with open(sys.argv[1], "rb") as file:
    recent = json.loads(plistlib.load(file)["recent"])
newest = unicodedata.normalize("NFC", recent[0][0])
print("last file opened:", newest)
assert "น้ำผู้ใหญ่" in newest
PY
for log in "$HOME/Library/Application Support/PDFThai/PDFThai/error.log"; do
  if [ -e "$log" ]; then cat "$log"; exit 1; fi
done
echo "smoke test passed"
