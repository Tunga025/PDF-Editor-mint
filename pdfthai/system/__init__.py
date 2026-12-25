"""Everything that differs between Windows and macOS lives in this package.

The rest of the program asks SYSTEM and never checks which computer it runs on.
"""
import sys

from .base import System


def _this_system() -> System:
    if sys.platform == "win32":
        from .windows import Windows
        return Windows()
    if sys.platform == "darwin":
        from .macos import MacOS
        return MacOS()
    return System()


SYSTEM = _this_system()
