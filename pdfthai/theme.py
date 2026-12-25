"""The look of the program: ink blue on white paper."""
import re
from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase, QPalette

from .system import SYSTEM

ART = Path(__file__).resolve().parent.parent / "data" / "ui"

INK = "#1d2440"      # text
BLUE = "#2b3fae"     # ink blue: the current tool, the main button, what is selected
DEEP = "#22338f"
WASH = "#e8ebfa"     # tint behind chosen things
DESK = "#e9ebf2"     # behind the pages
PANEL = "#f5f6fa"
LINE = "#d9dce8"
SOFT = "#5d6583"     # secondary text
FAINT = "#a4a9bd"    # disabled

STYLE = """
* { font-family: 'IBM Plex Sans Thai', 'Leelawadee UI', 'Tahoma'; font-size: 10.5pt; color: INK; }
QMainWindow, QDialog, QMessageBox { background: #ffffff; }
QToolTip { background: INK; color: #ffffff; border: 0; padding: 5px 8px; }

QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid LINE; padding: 6px 10px; spacing: 2px; }
QToolBar#format { background: PANEL; padding: 6px 12px; spacing: 6px; }
QToolBar::separator { background: LINE; width: 1px; margin: 8px 7px; }
QToolButton { border: 1px solid transparent; border-radius: 8px; padding: 4px 9px; background: transparent; }
QToolButton:hover { background: #eff1f8; }
QToolButton:pressed { background: WASH; }
QToolButton:checked { background: WASH; color: BLUE; }
QToolButton:focus, QPushButton:focus { border-color: BLUE; }
QToolButton:disabled { color: FAINT; }
QToolButton[popupMode="1"] { padding-right: 20px; }
QToolButton::menu-button { border: 0; width: 18px; border-top-right-radius: 8px; border-bottom-right-radius: 8px; }
QToolButton::menu-button:hover { background: WASH; }
QToolButton::menu-arrow, QToolButton::menu-indicator { image: url("ART/chevron.png"); width: 11px; height: 11px; }
QToolButton[popupMode="2"] { padding-right: 20px; }
QToolButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: center right; right: 5px; }

QWidget#modes { background: #eceef6; border-radius: 11px; }
QWidget#modes QToolButton { border-radius: 8px; padding: 3px 11px; }
QWidget#modes QToolButton:hover { background: #dfe3f1; }
QWidget#modes QToolButton:checked { background: BLUE; color: #ffffff; }
QWidget#modes QToolButton:focus { border-color: DEEP; }

QPushButton { background: #ffffff; border: 1px solid #c3c8da; border-radius: 8px; padding: 6px 16px; }
QPushButton:hover { background: #eff1f8; border-color: #a9b0c9; }
QPushButton:pressed { background: WASH; }
QPushButton:default, QPushButton#main { background: BLUE; border-color: BLUE; color: #ffffff; font-weight: 500; }
QPushButton#main:hover, QPushButton:default:hover { background: DEEP; }
QPushButton#main:focus, QPushButton:default:focus { border-color: INK; }
QPushButton:disabled, QPushButton#main:disabled { background: #eceef4; border-color: #eceef4; color: FAINT; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: #ffffff; border: 1px solid #c3c8da; border-radius: 7px;
  padding: 3px 9px; selection-background-color: #b9c4f4; selection-color: INK; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: BLUE; }
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { background: transparent; border-color: LINE; color: FAINT; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox::down-arrow { image: url("ART/chevron.png"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: #ffffff; border: 1px solid #c3c8da; outline: 0;
  selection-background-color: WASH; selection-color: INK; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { border: 0; width: 20px; background: transparent; }
QAbstractSpinBox::up-arrow { image: url("ART/chevron-up.png"); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url("ART/chevron.png"); width: 10px; height: 10px; }

QTabWidget#side { background: PANEL; }
QTabWidget#side::pane { border: 0; border-right: 1px solid LINE; }
QTabWidget#side > QTabBar { background: PANEL; }
QTabWidget#side > QTabBar::tab { background: PANEL; color: SOFT; border: 0; border-bottom: 2px solid PANEL; padding: 8px 16px; }
QTabWidget#side > QTabBar::tab:selected { color: BLUE; border-bottom-color: BLUE; font-weight: 500; }
QListWidget#pages, QTreeWidget#contents { background: PANEL; border: 0; outline: 0; }
QListWidget#pages::item { border: 2px solid transparent; border-radius: 9px; padding: 6px; margin: 2px 6px; color: SOFT; }
QListWidget#pages::item:hover { background: #eaecf5; }
QListWidget#pages::item:selected { background: WASH; border-color: BLUE; color: BLUE; }
QTreeWidget#contents::item { padding: 5px 3px; }
QTreeWidget#contents::item:hover { background: #eaecf5; }
QTreeWidget#contents::item:selected { background: WASH; color: BLUE; }

QWidget#findbar { background: #ffffff; border-bottom: 1px solid LINE; }
QTableWidget { background: #ffffff; border: 1px solid LINE; border-radius: 8px; gridline-color: #eceef4;
  selection-background-color: WASH; selection-color: INK; }
QHeaderView, QTableCornerButton::section { background: PANEL; border: 0; }
QHeaderView::section { background: PANEL; color: SOFT; border: 0; padding: 7px; }

QStatusBar { background: #ffffff; border-top: 1px solid LINE; }
QStatusBar::item { border: 0; }
QStatusBar QToolButton { padding: 4px 6px; }
QLabel#quiet, QLabel#note { color: SOFT; }
QLabel#credit { color: SOFT; font-size: 9pt; padding-left: 8px; }

QScrollBar { background: transparent; border: 0; }
QScrollBar:vertical { width: 13px; } QScrollBar:horizontal { height: 13px; }
QScrollBar::handle { background: #bcc2d6; border-radius: 4px; margin: 2px; }
QScrollBar::handle:hover { background: #949cb9; }
QScrollBar::handle:vertical { min-height: 36px; } QScrollBar::handle:horizontal { min-width: 36px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QAbstractScrollArea::corner { background: transparent; border: 0; }
QSplitter::handle { background: LINE; }
QProgressBar { background: #eceef6; border: 0; border-radius: 6px; text-align: center; }
QProgressBar::chunk { background: #aab6ef; border-radius: 6px; }

QMenu { background: #ffffff; border: 1px solid #c3c8da; padding: 5px; }
QMenu::item { padding: 7px 26px 7px 10px; border-radius: 6px; }
QMenu::icon { padding-left: 8px; }
QMenu::item:selected { background: WASH; } QMenu::item:disabled { color: FAINT; background: transparent; }
QMenu::separator { height: 1px; background: LINE; margin: 5px 6px; }

QWidget#cover { background: BLUE; }
QWidget#cover QLabel { color: #ffffff; }
QWidget#cover QLabel#title { font-size: 31pt; font-weight: 600; }
QWidget#cover QLabel#lead { font-size: 13pt; color: #dfe4ff; }
QWidget#cover QLabel#small { font-size: 9pt; color: #c3ccfa; }
QWidget#cover QLabel#signature { font-family: 'Allura'; font-size: 21pt; }
QWidget#start { background: #ffffff; }
QLabel#heading { font-size: 13pt; font-weight: 600; }
QLabel#sheet { background: DESK; border-radius: 6px; }
QFrame#drop { background: PANEL; border: 2px dashed #b4bbd6; border-radius: 14px; }
QScrollArea#startarea { background: #ffffff; border: 0; }
QPushButton#tile { background: #ffffff; border: 1px solid LINE; border-radius: 10px; padding: 0; }
QPushButton#tile QLabel { background: transparent; }
QLabel#tool { font-size: 12pt; font-weight: 600; } QLabel#about { font-size: 10.5pt; color: SOFT; }
QPushButton#tile:hover { background: #f1f3fc; border-color: #a9b3e6; }
QPushButton#tile:pressed { background: WASH; }
QPushButton#tile:focus { border-color: BLUE; }
QTabBar::tab { background: transparent; color: SOFT; border: 0; border-bottom: 2px solid transparent; padding: 7px 16px; }
QTabBar::tab:selected { color: BLUE; border-bottom-color: BLUE; font-weight: 500; }
QTabBar::tab:focus { color: DEEP; }
QTabWidget::pane { border: 0; border-top: 1px solid LINE; padding-top: 10px; }
QSlider::groove:horizontal { background: #dfe2ee; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: BLUE; height: 4px; border-radius: 2px; }
QSlider::handle:horizontal { background: BLUE; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }
QSlider::handle:horizontal:focus { background: DEEP; border: 2px solid #b9c4f4; width: 12px; height: 12px; }
QPushButton#row { background: transparent; border: 1px solid transparent; text-align: left; padding: 7px 10px; }
QPushButton#row:hover { background: #eff1f8; }
QPushButton#row:focus { border-color: BLUE; }
"""
for _name in ("INK", "BLUE", "DEEP", "WASH", "DESK", "PANEL", "LINE", "SOFT", "FAINT"):
    STYLE = STYLE.replace(_name, globals()[_name])
STYLE = STYLE.replace("ART/", ART.as_posix() + "/")
if SYSTEM.pixels_per_point:
    STYLE = re.sub(r"([\d.]+)pt", lambda m: f"{round(float(m[1]) * SYSTEM.pixels_per_point)}px", STYLE)


def apply(app):
    """Set the fonts, colours and style sheet of the whole program."""
    for f in ART.glob("*.ttf"):  # only for the window; they are not offered for text in documents
        QFontDatabase.addApplicationFont(str(f))
    look = app.palette()
    look.setColor(QPalette.ColorRole.Accent, QColor(BLUE))
    look.setColor(QPalette.ColorRole.Highlight, QColor(BLUE))
    look.setColor(QPalette.ColorRole.Link, QColor(BLUE))
    look.setColor(QPalette.ColorRole.PlaceholderText, QColor(SOFT))
    app.setPalette(look)
    app.setStyleSheet(STYLE)
