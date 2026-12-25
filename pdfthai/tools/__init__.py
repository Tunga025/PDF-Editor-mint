"""The tools of the program, in the order in which people see them."""
from .base import Tool
from .files import Compress, ExtractPages, Merge, NewDocument, SetPassword, Split
from .pages import AddWatermark, DeletePages, Edit, RemoveWatermark, Rotate, Sign

TOOLS: tuple[Tool, ...] = (
    Merge(), Split(), Compress(), Edit(),
    Sign(), SetPassword(), Rotate(), ExtractPages(),
    AddWatermark(), RemoveWatermark(), DeletePages(), NewDocument(),
)

__all__ = ["TOOLS", "Tool", "AddWatermark", "Compress", "DeletePages", "Edit", "ExtractPages", "Merge", "NewDocument",
           "RemoveWatermark", "Rotate", "SetPassword", "Sign", "Split"]
