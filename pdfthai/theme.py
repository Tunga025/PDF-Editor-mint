"""The look of the program: warm paper, orange for what is chosen, large letters.

The sizes are those of the design at 100 %. px() and the ~ in the style sheet follow the text size
that the person has chosen in the settings.
"""
import re
from pathlib import Path

from PySide6.QtGui import QColor, QFontDatabase, QPalette

from .settings import saved_text_size

ART = Path(__file__).resolve().parent.parent / "data" / "ui"

INK = "#23272e"      # text
SOFT = "#464a52"     # secondary text and icons
FAINT = "#80848c"    # file sizes and other details
PALE = "#b9b6af"     # what can't be used now
PAPER = "#fbfbfa"    # the window
PANEL = "#f6f3ed"    # title, tabs, side and bottom
DESK = "#f2efe9"     # behind the pages
LINE = "#e6e2da"
EDGE = "#d6d1c7"     # around boxes to type in
CREAM = "#fff8ec"
WASH = "#ffecd2"     # behind chosen things
RIM = "#ffc478"      # around chosen things
ORANGE = "#f06e0a"
DEEP = "#f57c14"     # lines and frames
FIRE = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffa028, stop:1 #f06e0a)"
FIRE_LIT = "qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffae45, stop:1 #f57c1c)"
GREEN = "#289650"
RED = "#c83c28"

NORMAL, LARGE, LARGEST = "normal", "large", "extra large"
SCALES = {NORMAL: 0.9, LARGE: 1.0, LARGEST: 1.15}   # the design was drawn with large text

STYLE = """
* { font-family: 'Anuphan', 'Leelawadee UI', 'Segoe UI', 'Thonburi'; font-size: 15~; color: INK; }
QMainWindow, QDialog, QMessageBox { background: PAPER; }
QToolTip { background: INK; color: #ffffff; border: 0; padding: 5px 8px; font-size: 14~; }

QToolButton { border: 1px solid transparent; border-radius: 8px; padding: 4px 6px; background: transparent; }
QToolButton:hover { background: #f1ece3; }
QToolButton:pressed, QToolButton:checked { background: WASH; border-color: RIM; }
QToolButton:checked { font-weight: 600; }
QToolButton:focus { border-color: DEEP; }
QToolButton:disabled { color: PALE; }
QToolButton::menu-indicator { image: none; width: 0; }

QWidget#titleRow { background: PANEL; }
QLabel#fileName { font-size: 14~; color: SOFT; }
QWidget#titleRow QToolButton { background: #ffffff; border: 1px solid LINE; border-radius: 9px; padding: 3px 9px; font-size: 14~; }
QWidget#titleRow QToolButton:hover { border-color: RIM; background: CREAM; }
QWidget#titleRow QToolButton:focus { border-color: DEEP; }
QWidget#titleRow QToolButton:disabled { background: transparent; }
QWidget#titleRow QToolButton#support { background: transparent; border-color: transparent; color: SOFT; }
QWidget#titleRow QToolButton#support:hover { background: WASH; }
QWidget#titleRow QToolButton#support:focus { border-color: DEEP; }
QWidget#titleRow QToolButton#save { background: FIRE; border: 1px solid ORANGE; border-radius: SAVE_CORNERpx; color: #ffffff; font-weight: 600; padding: 3px 24px; }
QWidget#titleRow QToolButton#save:hover { background: FIRE_LIT; }
QWidget#titleRow QToolButton#save:focus { border-color: INK; }
QWidget#titleRow QToolButton#save:disabled { background: #e9e4da; border-color: #e9e4da; color: FAINT; }

QWidget#tabRow { background: PANEL; }
QWidget#tabRow QToolButton { padding: 4px 8px; font-size: 15.5~; }
QWidget#tabRow QToolButton#fileMenu { background: #ffffff; border: 1px solid EDGE; border-radius: 9px; font-weight: 600; padding: 4px 12px; }
QWidget#tabRow QToolButton#fileMenu:hover { border-color: RIM; background: CREAM; }
QWidget#tabRow QToolButton#fileMenu:focus { border-color: DEEP; }
QWidget#tabRow QToolButton#tab { border: 0; border-radius: 0; border-top-left-radius: 9px; border-top-right-radius: 9px; padding: 0 6px; color: SOFT; background: transparent; }
QWidget#tabRow QToolButton#tab:hover { background: #efeae0; }
QWidget#tabRow QToolButton#tab:checked { background: PAPER; color: ORANGE; font-weight: 600; }
QWidget#tabRow QToolButton#tab:focus { background: CREAM; }
QPushButton#search { background: #ffffff; border: 1px solid EDGE; border-radius: SEARCH_CORNERpx; color: FAINT; padding: 3px 16px 3px 12px; text-align: left; }
QPushButton#search:hover, QPushButton#search:focus { border-color: DEEP; }

QWidget#ribbon, QWidget#ribbonPage, QWidget#scrolled { background: PAPER; }
QWidget#ribbon { border-bottom: 1px solid LINE; }
QFrame#groupLine { background: LINE; border: 0; }
QLabel#groupName { font-size: 13.5~; font-weight: 600; color: SOFT; }
QLabel#groupWord { font-size: 14~; color: SOFT; }
QToolButton#big { font-size: 14.5~; border-radius: 12px; padding: 5px 1px; }
QToolButton#small { background: #ffffff; border: 1px solid LINE; border-radius: 8px; padding: 0 8px; }
QToolButton#small:hover { border-color: RIM; background: CREAM; }
QToolButton#small:checked { background: WASH; border-color: RIM; color: ORANGE; }
QToolButton#small:focus { border-color: DEEP; }
QToolButton#small:disabled { background: transparent; }
QToolButton#scroller { background: PANEL; border: 1px solid LINE; border-radius: 7px; padding: 0; }
QWidget#tabRow QToolButton#scroller { padding: 0; }
QToolButton#scroller:hover { background: WASH; border-color: RIM; }

QPushButton { background: #ffffff; border: 1px solid EDGE; border-radius: BUTTON_CORNERpx; padding: 6px 20px; min-height: 22~; }
QPushButton:hover { background: CREAM; border-color: RIM; }
QPushButton:pressed { background: WASH; }
QPushButton:focus { border-color: DEEP; }
QPushButton:default, QPushButton#main { background: FIRE; border-color: ORANGE; color: #ffffff; }
QPushButton#main { font-weight: 600; }
QPushButton#main:hover, QPushButton:default:hover { background: FIRE_LIT; }
QPushButton#main:focus, QPushButton:default:focus { border-color: INK; }
QPushButton:disabled, QPushButton#main:disabled { background: #ece8df; border-color: #ece8df; color: FAINT; }
QPushButton#arrow { padding: 0; min-height: 0; }
QPushButton#link { background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 2px 4px; color: #d95f00; }
QPushButton#link:hover { text-decoration: underline; }
QPushButton#link:focus { border-color: DEEP; }

QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QPlainTextEdit { background: #ffffff; border: 1px solid EDGE; border-radius: 8px;
  padding: 3px 9px; selection-background-color: #ffd699; selection-color: INK; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QPlainTextEdit:focus { border-color: DEEP; }
QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QLineEdit:disabled { background: transparent; border-color: LINE; color: PALE; }
QComboBox::drop-down { border: 0; width: 24px; }
QComboBox::down-arrow { image: url("ART/chevron.png"); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: #ffffff; border: 1px solid EDGE; outline: 0;
  selection-background-color: WASH; selection-color: INK; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { border: 0; width: 20px; background: transparent; }
QAbstractSpinBox::up-arrow { image: url("ART/chevron-up.png"); width: 10px; height: 10px; }
QAbstractSpinBox::down-arrow { image: url("ART/chevron.png"); width: 10px; height: 10px; }
QLineEdit QToolButton { padding: 0; border: 0; }
QLineEdit#secret { font-size: 17~; border-radius: 12px; padding: 0 14px; }

QTabWidget#side { background: PANEL; }
QTabWidget#side::pane { border: 0; border-right: 1px solid LINE; padding: 0; }
QTabWidget#side > QTabBar { background: PANEL; }
QTabWidget#side > QTabBar::tab { background: PANEL; color: SOFT; border: 0; border-bottom: 2px solid PANEL; padding: 8px 14px; font-size: 14~; }
QTabWidget#side > QTabBar::tab:selected { color: ORANGE; border-bottom-color: DEEP; font-weight: 600; }
QListWidget#pages, QTreeWidget#contents { background: PANEL; border: 0; outline: 0; }
QListWidget#grid { background: DESK; border: 0; outline: 0; }
QWidget#gridPage { background: DESK; }
QTreeWidget#contents::item { padding: 5px 3px; }
QTreeWidget#contents::item:hover { background: #efeae0; }
QTreeWidget#contents::item:selected { background: WASH; color: ORANGE; }
QListWidget#signatures { background: white; border: 1px solid LINE; border-radius: 8px; padding: 6px; }
QListWidget#signatures::item { border: 2px solid transparent; border-radius: 6px; padding: 4px; }
QListWidget#signatures::item:hover { background: CREAM; }
QListWidget#signatures::item:selected { background: WASH; border-color: DEEP; }

QTabBar#files { background: #efebe3; border: 0; border-bottom: 1px solid LINE; font-size: 14~; font-weight: 600; }
QTabBar#files::tab { background: #efebe3; color: SOFT; border: 0; border-right: 1px solid EDGE; border-top: 2px solid #efebe3;
  padding: 7px 6px 7px 14px; min-width: 70px; font-weight: 400; }
QTabBar#files::tab:hover { background: PANEL; border-top-color: PANEL; color: INK; }
QTabBar#files::tab:selected { background: #ffffff; color: ORANGE; border-top-color: DEEP; font-weight: 600; }
QTabBar#files::scroller { width: 48px; }
QTabBar#files > QToolButton { padding: 2px; margin: 0 2px; }
QTabBar#files > QToolButton:hover { background: WASH; }

QWidget#sidePanel { background: PAPER; border-right: 1px solid LINE; }
QFrame#card { background: #ffffff; border: 1px solid LINE; border-radius: 18px; }
QFrame#cream { background: CREAM; border: 0; border-radius: 14px; }
QFrame#cream QLabel, QFrame#card QLabel { background: transparent; }
QLabel#cardTitle { font-size: 17.5~; font-weight: 600; }
QLabel#cardText { font-size: 14~; color: SOFT; }
QLabel#strong { font-weight: 600; font-size: 14.5~; }
QScrollArea#sideArea { background: PAPER; border: 0; border-right: 1px solid LINE; }
QPushButton#signature { min-height: 106~; background: #ffffff; border: 1px solid EDGE; border-radius: 14px; padding: 0; }
QPushButton#signature:hover { border-color: RIM; }
QPushButton#signature:checked { border: 2px solid DEEP; }
QPushButton#signature:focus { border-color: INK; }
QListWidget#notes { background: transparent; border: 0; outline: 0; }
QListWidget#notes::item { background: #ffffff; border: 1px solid LINE; border-radius: 10px; padding: 8px; }
QListWidget#notes::item:hover { border-color: RIM; }
QListWidget#notes::item:selected { background: WASH; border-color: DEEP; color: INK; }
QToolButton#bin { color: RED; padding: 2px; }
QToolButton#bin:hover { background: #fbe4df; }
QPushButton#drop { min-height: 74~; background: CREAM; border: 2px dashed RIM; border-radius: 6px; color: ORANGE; font-weight: 600; }
QPushButton#drop:hover, QPushButton#drop:focus { background: WASH; border-color: DEEP; }

QWidget#update { background: WASH; border-bottom: 2px solid DEEP; }
QWidget#update QLabel#title { color: ORANGE; font-size: 17~; font-weight: 600; }
QPushButton#reminder { background: WASH; border-color: RIM; color: ORANGE; padding: 1px 12px; min-height: 0; font-size: 14~; }
QWidget#findbar { background: PAPER; border-bottom: 1px solid LINE; }
QFrame#floating { background: #ffffff; border: 1px solid LINE; border-radius: 14px; }
QFrame#floating QToolButton { padding: 5px 10px; }
QFrame#floating QToolButton#remove { color: RED; }
QFrame#dark { background: INK; border: 0; border-radius: DARK_CORNERpx; }
QFrame#dark QLabel { color: #ffffff; font-weight: 600; font-size: 15.5~; background: transparent; }
QFrame#dark QToolButton { color: #ffffff; font-size: 15.5~; padding: 6px 12px; }
QFrame#dark QToolButton:hover { background: #3a3f48; }
QTableWidget { background: #ffffff; border: 1px solid LINE; border-radius: 8px; gridline-color: LINE;
  selection-background-color: WASH; selection-color: INK; }
QHeaderView, QTableCornerButton::section { background: PANEL; border: 0; }
QHeaderView::section { background: PANEL; color: SOFT; border: 0; padding: 7px; }

QStatusBar { background: PANEL; border-top: 1px solid LINE; }
QStatusBar::item { border: 0; }
QStatusBar QLabel { font-size: 14~; color: SOFT; }
QStatusBar QLabel#unsaved { color: #d95f00; }
QStatusBar QToolButton { padding: 2px 5px; }
QStatusBar QSpinBox { padding: 0 4px; border-radius: 6px; font-size: 14~; }
QLabel#quiet, QLabel#note { color: SOFT; }
QLabel#credit { color: FAINT; font-size: 12~; }

QScrollBar { background: transparent; border: 0; }
QScrollBar:vertical { width: 13px; } QScrollBar:horizontal { height: 13px; }
QScrollBar::handle { background: #cbc5b9; border-radius: 4px; margin: 2px; }
QScrollBar::handle:hover { background: #a8a193; }
QScrollBar::handle:vertical { min-height: 36px; } QScrollBar::handle:horizontal { min-width: 36px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QAbstractScrollArea::corner { background: transparent; border: 0; }
QSplitter::handle { background: LINE; }
QProgressBar { background: #ece7dd; border: 0; border-radius: 4px; text-align: center; }
QProgressBar::chunk { background: DEEP; border-radius: 4px; }
QProgressBar#strength { max-height: 8px; min-height: 8px; }

QMenu { background: #ffffff; border: 1px solid EDGE; padding: 6px; }
QMenu::item { padding: 8px 26px 8px 10px; border-radius: 6px; }
QMenu::icon { padding-left: 8px; }
QMenu::item:selected { background: WASH; } QMenu::item:disabled { color: PALE; background: transparent; }
QMenu::separator { height: 1px; background: LINE; margin: 5px 6px; }

QWidget#sidebar { background: PANEL; border-right: 1px solid LINE; }
QLabel#brand { font-size: 18~; font-weight: 600; background: transparent; }
QPushButton#place { background: transparent; border: 1px solid transparent; border-radius: 14px; min-height: 48~; padding: 0 18px; text-align: left; font-size: 16~; color: SOFT; }
QPushButton#place:hover { background: #efeae0; }
QPushButton#place:checked { background: WASH; color: INK; font-weight: 600; }
QPushButton#place[slim="true"], QPushButton#language[slim="true"] { padding: 0 10px; }
QPushButton#place:focus { border-color: DEEP; }
QPushButton#language { text-align: left; font-size: 15~; min-height: 40~; border-radius: LANGUAGE_CORNERpx; padding: 0 14px; }
QWidget#start, QScrollArea#startarea { background: PAPER; border: 0; }
QLabel#welcome { font-size: 33~; font-weight: 600; color: #ffffff; background: transparent; }
QLabel#welcomeText { font-size: 17~; color: #ffffff; background: transparent; }
QPushButton#onHero, QPushButton#dropHint { min-height: 52~; }
QPushButton#onHero { background: #ffffff; border: 0; border-radius: HERO_CORNERpx; color: ORANGE; font-size: 17~; font-weight: 600; padding: 0 28px; }
QPushButton#onHero:hover { background: CREAM; }
QPushButton#onHero:focus { border: 2px solid INK; }
QPushButton#dropHint { border: 1px solid #ffffff; border-radius: HERO_CORNERpx; color: #ffffff; font-size: 17~; background: transparent; padding: 0 24px; }
QPushButton#dropHint:hover, QPushButton#dropHint:focus { background: rgba(255, 255, 255, 40); }
QLabel#pageTitle { font-size: 30~; font-weight: 600; }
QLabel#section { font-size: 20~; font-weight: 600; }
QLabel#rowTitle { font-size: 16~; font-weight: 600; background: transparent; }
QLabel#rowText { font-size: 15~; color: SOFT; background: transparent; }
QLabel#rowDetail { font-size: 15~; color: FAINT; background: transparent; }
QFrame#card QLabel#pdfMark { background: #fdeae4; color: RED; border-radius: 8px; font-size: 11~; font-weight: 600; }
QPushButton#tile { background: #ffffff; border: 1px solid LINE; border-radius: 18px; padding: 0; text-align: left; }
QPushButton#tile:hover { background: #fffdf9; border-color: RIM; }
QPushButton#tile:pressed { background: CREAM; }
QPushButton#tile:focus { border-color: DEEP; }
QPushButton#tile QLabel { background: transparent; }
QPushButton#row { background: transparent; border: 1px solid transparent; border-radius: 12px; padding: 0; }
QPushButton#row:hover { background: CREAM; }
QPushButton#row:focus { border-color: DEEP; }
QFrame#rowLine { background: LINE; border: 0; }
QFrame#switch { background: #f0ebe2; border: 0; border-radius: SWITCH_CORNERpx; }
QFrame#switch QPushButton { background: transparent; border: 1px solid transparent; border-radius: CHOICE_CORNERpx; min-height: 26~; padding: 4px 20px; }
QFrame#switch QPushButton:hover { background: #e6dfd3; }
QFrame#switch QPushButton:checked { background: FIRE; color: #ffffff; font-weight: 600; }
QFrame#switch QPushButton:focus { border-color: DEEP; }

QLabel#title { font-size: 23~; font-weight: 600; }
QLabel#small { font-size: 13~; color: SOFT; }
QScrollArea#fitting, QWidget#fittingBody { background: transparent; }
QLabel#heading { font-size: 20~; font-weight: 600; }
QLabel#formSection { font-size: 16~; font-weight: 600; }
QCheckBox:disabled, QRadioButton:disabled { color: PALE; }
QLabel#summary { font-size: 15.5~; font-weight: 600; }
QLabel#summary[wrong="true"] { color: RED; }
QLabel#good { color: GREEN; font-size: 14~; } QLabel#warm { color: #d95f00; font-size: 14~; }
QFrame#panelLine { background: LINE; border: 0; }
QWidget#printPreview { background: DESK; }
QToolButton#way { border: 1px solid EDGE; background: #ffffff; padding: 8px 1px; }
QToolButton#way:hover { background: CREAM; }
QToolButton#way:checked { background: WASH; border-color: DEEP; color: ORANGE; }
QToolButton#way:focus { border-color: DEEP; }
QLabel#sheet { background: DESK; border-radius: 8px; }
QFrame#drop { background: CREAM; border: 2px dashed RIM; border-radius: 8px; }
QTabBar::tab { background: transparent; color: SOFT; border: 0; border-bottom: 2px solid transparent; padding: 7px 16px; }
QTabBar::tab:selected { color: ORANGE; border-bottom-color: DEEP; font-weight: 600; }
QTabBar::tab:focus { color: INK; }
QTabWidget::pane { border: 0; border-top: 1px solid LINE; padding-top: 10px; }
QSlider::groove:horizontal { background: #ddd7cb; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #ddd7cb; height: 4px; border-radius: 2px; }
QSlider::handle:horizontal { background: #ffffff; border: 2px solid DEEP; width: 11px; height: 11px; margin: -6px 0; border-radius: 7px; }
QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus { background: WASH; }
"""

# Half the height of what they belong to, for ends that are quite round.
_CORNERS = {"SAVE_CORNER": 16, "SEARCH_CORNER": 15, "BUTTON_CORNER": 17, "DARK_CORNER": 28, "HERO_CORNER": 26, "LANGUAGE_CORNER": 20,
            "SWITCH_CORNER": 21, "CHOICE_CORNER": 17}
_COLORS = {name: value for name, value in globals().items() if name.isupper() and not name.startswith("_") and isinstance(value, str)
           and (value.startswith("#") or value.startswith("qlinear"))}

_scale = 1.0


def px(size) -> int:
    """A size of the design in the text size that the person has chosen."""
    return round(size * _scale)


def style() -> str:
    values = {**_COLORS, **{name: str(int(size * _scale)) for name, size in _CORNERS.items()}}
    sheet = re.sub(r"\b[A-Z][A-Z_]+(?=\b|px)", lambda word: values.get(word[0], word[0]), STYLE)
    sheet = re.sub(r"([\d.]+)~", lambda size: f"{px(float(size[1]))}px", sheet)
    return sheet.replace("ART/", ART.as_posix() + "/")


def use_text_size(name, app=None):
    """Show everything in this text size from now on. What is on the screen has to be built again."""
    global _scale
    _scale = SCALES.get(name, SCALES[LARGE])
    if app:
        app.setStyleSheet(style())


def apply(app):
    """Set the fonts, colours and style sheet of the whole program."""
    for f in ART.glob("*.ttf"):  # only for the window; they are not offered for text in documents
        QFontDatabase.addApplicationFont(str(f))
    look = app.palette()
    look.setColor(QPalette.ColorRole.Accent, QColor(DEEP))
    look.setColor(QPalette.ColorRole.Highlight, QColor(DEEP))
    look.setColor(QPalette.ColorRole.Link, QColor(ORANGE))
    look.setColor(QPalette.ColorRole.PlaceholderText, QColor(FAINT))
    app.setPalette(look)
    use_text_size(saved_text_size(LARGE), app)
