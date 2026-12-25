"""Printing: the print window, how pages go on the paper, and sending them to the printer.

layout and plan decide what goes where, without a window or a printer. The preview and the printer both
draw what they decided, so that the paper always looks like the preview.
"""
from .device import printer_names
from .job import PrintJob
from .window import PrintDialog

__all__ = ["PrintDialog", "PrintJob", "printer_names"]
