"""The tools of the program, in the order in which people see them."""
from .base import FILES, PAGES, WORDS, Tool
from .files import ExtractPages, Merge, SetPassword, Split
from .pages import AddWatermark, DeletePages, Edit, RemoveWatermark, Rotate, Sign
from .shortcuts import PRINT, SHORTCUTS

EDIT, SIGN, STAMP, UNSTAMP, ROTATE = Edit(), Sign(), AddWatermark(), RemoveWatermark(), Rotate()
EXTRACT, DELETE, MERGE, SPLIT, LOCK = ExtractPages(), DeletePages(), Merge(), Split(), SetPassword()

# The tools that do something of their own. The window has an action for each.
TOOLS: tuple[Tool, ...] = (EDIT, SIGN, STAMP, UNSTAMP, ROTATE, EXTRACT, DELETE, MERGE, SPLIT, LOCK)

# The large cards of the first screen.
FAVORED: tuple[Tool, ...] = (EDIT, MERGE, SPLIT, SIGN, LOCK, ROTATE, STAMP, PRINT)

# Everything the program can do, for the screen with all tools.
EVERY_TOOL: tuple[Tool, ...] = tuple(sorted((*TOOLS, *SHORTCUTS, PRINT), key=lambda tool: (WORDS, PAGES, FILES).index(tool.kind)))

__all__ = ["EVERY_TOOL", "FAVORED", "TOOLS", "Tool", "AddWatermark", "DeletePages", "Edit", "ExtractPages", "Merge",
           "RemoveWatermark", "Rotate", "SetPassword", "Sign", "Split"]
