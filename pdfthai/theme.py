"""The look of the program: pen blue on white paper, with the mint of the logo behind what is chosen."""
import re
from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase, QPalette

from .system import SYSTEM

ART = Path(__file__).resolve().parent.parent / "data" / "ui"

INK = "#1f2a33"      # text
BLUE = "#2b3fae"     # ink blue: the current tool, the main button, what is selected
DEEP = "#22338f"
WASH = "#dcf2e8"     # tint behind chosen things
DESK = "#e2e7e5"     # behind the pages
PANEL = "#f3f6f5"
LINE = "#d3dad7"
SOFT = "#55636b"     # secondary text
FAINT = "#a0aaa7"    # disabled

STYLE = """
* { font-family: 'IBM Plex Sans Thai Looped', 'Leelawadee UI', 'Tahoma'; font-size: 10.5pt; color: INK; }
QMainWindow, QDialog, QMessageBox { background: #ffffff; }
QToolTip { background: INK; color: #ffffff; border: 0; padding: 5px 8px; }

QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid LINE; padding: 6px 10px; spacing: 2px; }
QToolBar#format { background: PANEL; padding: 6px 12px; spacing: 6px; }
QToolBar::separator { background: LINE; width: 1px; margin: 8px 4px; }
QToolButton { border: 1px solid transparent; border-radius: 4px; padding: 4px 6px; background: transparent; }
QToolButton:hover { background: #ebf1ee; }
QToolButton:pressed { background: WASH; }
QToolButton:checked { background: WASH; color: BLUE; }
QToolButton:focus, QPushButton:focus { border-color: BLUE; }
QToolButton:disabled { color: FAINT; }
QToolButton[popupMode="1"] { padding-right: 20px; }
QToolButton::menu-button { border: 0; width: 18px; border-top-right-radius: 4px; border-bottom-right-radius: 4px; }
QToolButton::menu-button:hover { background: WASH; }
QToolButton::menu-arrow, QToolButton::menu-indicator { image: url("ART/chevron.png"); width: 11px; height: 11px; }
QToolButton[popupMode="2"] { padding-right: 20px; }
QToolButton::menu-indicator { subcontrol-origin: padding; subcontrol-position: center right; right: 5px; }

QWidget#modes { background: #e8edeb; border-radius: 6px; }
QWidget#modes QToolButton { border-radius: 4px; padding: 3px 8px; }
QWidget#modes QToolButton:hover { background: #d7e0dc; }
QWidget#modes QToolButton:checked { background: BLUE; color: #ffffff; }
QWidget#modes QToolButton:focus { border-color: DEEP; }

QPushButton { background: #ffffff; border: 1px solid #b5c0bc; border-radius: 4px; padding: 6px 16px; }
QPushButton:hover { background: #ebf1ee; border-color: #8b9994; }
QPushButton:pressed { background: WASH; }
QPushButton:default, QPushButton#main { background: BLUE; border-color: BLUE; color: #ffffff; font-weight: 500; }
QPushButton#main:hover, QPushButton:default:hover { background: DEEP; }
QPushButton#main:focus, QPushButton:default:focus { border-color: INK; }
QPushButton:disabled, QPushButton#main:disabled { background: #e9edeb; border-color: #e9edeb; color: FAINT; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox { background: #ffffff; border: 1px solid #b5c0bc; border-radius: 4px;
  padding: 3px 9px; selection-background-color: #bcd0f5; selection-color: INK; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus { border-color: BLUE; }
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled { background: transparent; border-color: LINE; color: FAINT; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox::down-arrow { image: url("ART/chevron.png"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: #ffffff; border: 1px solid #b5c0bc; outline: 0;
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
QListWidget#pages::item { border: 2px solid transparent; border-radius: 4px; padding: 6px; margin: 2px 6px; color: SOFT; }
QListWidget#pages::item:hover { background: #e5ebe8; }
QListWidget#pages::item:selected { background: WASH; border-color: BLUE; color: BLUE; }
QListWidget#signatures { background: white; border: 1px solid LINE; border-radius: 6px; padding: 6px; }
QListWidget#signatures::item { border: 2px solid transparent; border-radius: 4px; padding: 4px; }
QListWidget#signatures::item:hover { background: #f0f4f2; }
QListWidget#signatures::item:selected { background: WASH; border-color: BLUE; }
QTreeWidget#contents::item { padding: 5px 3px; }
QTreeWidget#contents::item:hover { background: #e5ebe8; }
QTreeWidget#contents::item:selected { background: WASH; color: BLUE; }

QTabBar#files { background: #e8edeb; border: 0; border-bottom: 1px solid LINE; }
QTabBar#files::tab { background: #e8edeb; color: SOFT; border: 0; border-right: 1px solid #cbd4d0; border-top: 2px solid #e8edeb;
  padding: 7px 6px 7px 14px; min-width: 70px; max-width: 176px; }
QTabBar#files::tab:hover { background: #f3f6f5; border-top-color: #f3f6f5; color: INK; }
QTabBar#files::tab:selected { background: #ffffff; color: BLUE; border-top-color: BLUE; font-weight: 500; }
QTabBar#files::scroller { width: 48px; }
QTabBar#files > QToolButton { padding: 2px; margin: 0 2px; }
QTabBar#files > QToolButton:hover { background: #d3ddd9; }

QScrollArea#toolPanel { background: PANEL; border: 0; border-left: 1px solid LINE; }
QWidget#toolPanelBody { background: PANEL; }
QWidget#toolPanelBody QToolButton { padding: 1px 8px; text-align: left; }
QFrame#panelLine { background: LINE; border: 0; }
QWidget#toolPanelBody QToolButton:hover { background: #dfe8e4; }
QLabel#panelHeading { font-size: 9pt; font-weight: 600; color: SOFT; padding: 6px 8px 2px 8px; }

QWidget#update { background: WASH; border-bottom: 2px solid BLUE; }
QWidget#update QLabel#title { color: BLUE; font-size: 12pt; font-weight: 600; }
QPushButton#reminder { background: WASH; border-color: BLUE; color: BLUE; padding: 2px 10px; }
QWidget#findbar { background: #ffffff; border-bottom: 1px solid LINE; }
QTableWidget { background: #ffffff; border: 1px solid LINE; border-radius: 4px; gridline-color: #e9edeb;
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
QScrollBar::handle { background: #b5bfbb; border-radius: 4px; margin: 2px; }
QScrollBar::handle:hover { background: #8a9691; }
QScrollBar::handle:vertical { min-height: 36px; } QScrollBar::handle:horizontal { min-width: 36px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QAbstractScrollArea::corner { background: transparent; border: 0; }
QSplitter::handle { background: LINE; }
QProgressBar { background: #e8edeb; border: 0; border-radius: 4px; text-align: center; }
QProgressBar::chunk { background: #8fdcbd; border-radius: 4px; }

QMenu { background: #ffffff; border: 1px solid #b5c0bc; padding: 5px; }
QMenu::item { padding: 7px 26px 7px 10px; border-radius: 4px; }
QMenu::icon { padding-left: 8px; }
QMenu::item:selected { background: WASH; } QMenu::item:disabled { color: FAINT; background: transparent; }
QMenu::separator { height: 1px; background: LINE; margin: 5px 6px; }

QWidget#cover { background: PANEL; border-right: 1px solid LINE; }
QLabel#title { font-size: 17pt; font-weight: 600; }
QLabel#small { font-size: 9pt; color: SOFT; }
QLabel#signature { font-family: 'Allura'; font-size: 12pt; color: BLUE; }
QLabel#signedName { font-size: 7pt; color: SOFT; }
QFrame#dots { border: 0; border-bottom: 1px dotted #8b9994; }
QFrame#rule { background: #55636b; border: 0; }
QPushButton#language { background: transparent; border: 1px solid transparent; padding: 3px 8px; color: SOFT; font-size: 9.5pt; }
QPushButton#language:hover { background: #e5ebe8; }
QPushButton#language:checked { background: WASH; color: BLUE; font-weight: 500; }
QPushButton#quiet { background: transparent; border: 1px solid transparent; padding: 2px 0; color: BLUE; font-size: 9.5pt; text-align: left; }
QPushButton#quiet:hover { text-decoration: underline; }
QPushButton#quiet:focus { border-bottom-color: BLUE; }
QPushButton#language:focus { border-color: BLUE; }
QScrollArea#fitting, QWidget#fittingBody { background: transparent; }
QWidget#start { background: #ffffff; }
QLabel#heading { font-size: 13pt; font-weight: 600; }
QCheckBox:disabled, QRadioButton:disabled { color: FAINT; }
QLabel#section { font-size: 11pt; font-weight: 600; }
QLabel#summary { font-size: 11pt; font-weight: 500; }
QLabel#summary[wrong="true"] { color: #a3261c; }
QWidget#printPreview { background: DESK; }
QPushButton#arrow { padding: 0; }
QToolButton#way { border: 1px solid #b5c0bc; background: #ffffff; padding: 8px 1px; font-weight: 500; }
QToolButton#way:hover { background: #ebf1ee; }
QToolButton#way:checked { background: WASH; border-color: BLUE; color: BLUE; }
QToolButton#way:focus { border-color: BLUE; }
QLabel#sheet { background: DESK; border-radius: 4px; }
QFrame#drop { background: PANEL; border: 2px dashed #a5b1ac; border-radius: 6px; }
QScrollArea#startarea { background: #ffffff; border: 0; }
QPushButton#tile, QPushButton#row { background: transparent; border: 1px solid transparent; border-bottom-color: LINE; border-radius: 0; text-align: left; }
QPushButton#tile { padding: 0; } QPushButton#row { padding: 6px 8px; }
QPushButton#tile:hover, QPushButton#row:hover { background: WASH; }
QPushButton#tile:focus, QPushButton#row:focus { border-color: BLUE; }
QPushButton#tile QLabel, QPushButton#row QLabel { background: transparent; }
QLabel#tool { font-size: 11pt; font-weight: 500; } QLabel#about { font-size: 9.5pt; color: SOFT; }
QPushButton#tile:hover { background: #f1f3fc; border-color: #a9b3e6; }
QPushButton#tile:pressed { background: WASH; }
QPushButton#tile:focus { border-color: BLUE; }
QTabBar::tab { background: transparent; color: SOFT; border: 0; border-bottom: 2px solid transparent; padding: 7px 16px; }
QTabBar::tab:selected { color: BLUE; border-bottom-color: BLUE; font-weight: 500; }
QTabBar::tab:focus { color: DEEP; }
QTabWidget::pane { border: 0; border-top: 1px solid LINE; padding-top: 10px; }
QSlider::groove:horizontal { background: #d5dcd9; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: BLUE; height: 4px; border-radius: 2px; }
QSlider::handle:horizontal { background: BLUE; width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; }
QSlider::handle:horizontal:focus { background: DEEP; border: 2px solid #bcd0f5; width: 12px; height: 12px; }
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
