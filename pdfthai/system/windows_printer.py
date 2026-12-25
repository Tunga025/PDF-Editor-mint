"""The settings window of a printer driver on Windows, and passing what was chosen there to Qt."""
import ctypes
from ctypes import wintypes
from pathlib import Path

import PySide6
import shiboken6

_PROMPT, _IN, _OUT = 4, 8, 2          # DM_IN_PROMPT, DM_IN_BUFFER, DM_OUT_BUFFER
_OK = 1
_MOVEABLE = 2                         # GMEM_MOVEABLE
# Qt's own print window hands over the driver's settings with this function. Python has no name for it.
_TAKE_SETTINGS = "?setGlobalDevMode@QWin32PrintEngine@@QEAAXPEAX0@Z"


def _function(library, name, result, *arguments):
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments
    return function


class DriverSettings:
    """Opens the driver's window. The settings are a block of bytes that only the driver understands."""

    def __init__(self):
        spool, kernel = ctypes.WinDLL("winspool.drv"), ctypes.WinDLL("kernel32")
        handle, pointer = wintypes.HANDLE, ctypes.c_void_p
        self._open = _function(spool, "OpenPrinterW", wintypes.BOOL, wintypes.LPCWSTR, ctypes.POINTER(handle), pointer)
        self._close = _function(spool, "ClosePrinter", wintypes.BOOL, handle)
        self._properties = _function(spool, "DocumentPropertiesW", wintypes.LONG, wintypes.HWND, handle,
                                     wintypes.LPCWSTR, pointer, pointer, wintypes.DWORD)
        self._allocate = _function(kernel, "GlobalAlloc", pointer, wintypes.UINT, ctypes.c_size_t)
        self._lock = _function(kernel, "GlobalLock", pointer, pointer)
        self._unlock = _function(kernel, "GlobalUnlock", wintypes.BOOL, pointer)
        qt = ctypes.CDLL(str(Path(PySide6.__file__).parent / "Qt6PrintSupport.dll"))
        self._take = _function(qt, _TAKE_SETTINGS, None, pointer, pointer, pointer)

    def ask(self, window, printer_name, settings=None) -> bytes | None:
        """Show the driver's window. None when the person cancelled it, OSError when the driver has none to show."""
        printer = wintypes.HANDLE()
        if not self._open(printer_name, ctypes.byref(printer), None):
            raise ctypes.WinError()
        try:
            return self._ask(int(window.winId()), printer, printer_name, settings)
        finally:
            self._close(printer)

    def _ask(self, window, printer, name, settings):
        size = self._properties(window, printer, name, None, None, 0)
        if size <= 0:
            raise ctypes.WinError()
        chosen = ctypes.create_string_buffer(size)
        before = ctypes.create_string_buffer(settings, max(size, len(settings))) if settings else None
        answer = self._properties(window, printer, name, chosen, before, _PROMPT | _OUT | (_IN if before else 0))
        if answer < 0:
            raise ctypes.WinError()
        return chosen.raw if answer == _OK else None

    def give(self, printer, settings):
        """Set up a QPrinter with the driver's settings. Qt keeps the memory for as long as the printer is used."""
        memory = self._allocate(_MOVEABLE, len(settings))
        ctypes.memmove(self._lock(memory), settings, len(settings))
        self._unlock(memory)
        self._take(shiboken6.getCppPointer(printer.paintEngine())[0], None, memory)
