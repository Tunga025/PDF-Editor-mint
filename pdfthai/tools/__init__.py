"""The tools of the program, in the order in which people see them."""
from .base import Tool
from .files import Compress, ExtractPages, Merge, SetPassword, Split
from .pages import AddWatermark, DeletePages, Edit, RemoveWatermark, Rotate, Sign

TOOLS: tuple[Tool, ...] = (
    Edit(), Sign(), AddWatermark(), RemoveWatermark(),
    Rotate(), ExtractPages(), DeletePages(),
    Merge(), Split(), Compress(), SetPassword(),
)

__all__ = ["TOOLS", "Tool", "AddWatermark", "Compress", "DeletePages", "Edit", "ExtractPages", "Merge", "RemoveWatermark",
           "Rotate", "SetPassword", "Sign", "Split"]
