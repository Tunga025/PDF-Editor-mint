import sys


def report(error):
    """The window may not exist yet, so use a plain message from the system."""
    import os
    import traceback
    text = "".join(traceback.format_exception(error))
    try:
        folder = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser(
            "~/Library/Application Support" if sys.platform == "darwin" else "~"), "PDFThai", "PDFThai")
        os.makedirs(folder, exist_ok=True)
        with open(os.path.join(folder, "error.log"), "a", encoding="utf-8") as log:
            log.write(text + "\n")
    except OSError:
        pass
    if sys.platform == "win32":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, "เปิดโปรแกรมไม่สำเร็จ\n\n" + text[-900:], "PDF ไทย", 0x10)
    elif sys.platform == "darwin" and getattr(sys, "frozen", False):
        import subprocess
        subprocess.run(["osascript", "-e", "on run argv", "-e", 'display alert "เปิดโปรแกรมไม่สำเร็จ" message (item 1 of argv)',
                        "-e", "end run", text[-900:]], check=False)
    else:
        raise error


try:
    from pdfthai.app import main
    code = main()
except Exception as problem:
    report(problem)
    code = 1
sys.exit(code)
