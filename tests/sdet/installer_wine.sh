#!/bin/bash
# TC-098..100: installer checks under Wine. Usage: xvfb-run -a bash installer_wine.sh NEW.exe OLD.exe
# Uses a throwaway WINEPREFIX. Starting the program itself in Wine also needs stub icuuc.dll and mscms.dll.
export LANG=C.UTF-8 LC_ALL=C.UTF-8 WINEDEBUG=-all WINEPREFIX=$(mktemp -d)
new=$(realpath "$1") old=$(realpath "$2") root=$(realpath "$(dirname "$0")/../..")
wineboot -i >/dev/null 2>&1
home="$WINEPREFIX/drive_c/users/$(whoami)"; dir="$home/AppData/Local/Programs/PDFThai"
key='HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\PDFThai'
version() { wine reg query "$key" /v DisplayVersion 2>/dev/null | tr -d '\r' | sed -n 's/.*REG_SZ *//p'; }
links() { find "$home" -name '*.lnk' | wc -l; }
check() { if [ "$2" = "$3" ]; then echo "PASS $1"; else echo "FAIL $1: wanted '$3', got '$2'"; fi; }

wine "$new" /S
check "TC-098 program files match the source" "$(cd "$dir/app" && diff -rq . "$root" | grep -v -e __pycache__ -e "Only in $root")" ""
check "TC-098 shortcuts" "$(links)" 2
echo mine > "$dir/myfile.txt"
wine "$dir/Uninstall.exe" /S; sleep 8
check "TC-100 only the person's file is left" "$(ls "$dir")" myfile.txt
check "TC-100 shortcuts removed" "$(links)" 0
check "TC-100 registry removed" "$(version)" ""
rm -rf "$dir"
wine "$old" /S
wine reg add 'HKCU\Software\PDFThai\PDFThai' /v folder /d keep /f >/dev/null 2>&1
echo stale > "$dir/app/pdfthai/stale.py"
wine "$new" /S
check "TC-099 one entry with the new version" "$(version)" "$(sed -n "s/^LABEL = \"\(.*\)\".*/\1/p" "$root/pdfthai/__init__.py")"
check "TC-099 old files gone" "$(ls "$dir/app/pdfthai" | grep -c stale)" 0
check "TC-099 only the shortcuts with the new name" "$(find "$home" -name "*.lnk" -printf "%f\n" | sort -u)" "$(sed -n "s/^NAME = \"\(.*\)\"  .*/\1/p" "$root/pdfthai/__init__.py").lnk"
check "TC-099 settings kept" "$(wine reg query 'HKCU\Software\PDFThai\PDFThai' /v folder | tr -d '\r' | sed -n 's/.*REG_SZ *//p')" keep
wineserver -k; rm -rf "$WINEPREFIX"
