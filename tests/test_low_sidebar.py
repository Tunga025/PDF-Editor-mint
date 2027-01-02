"""The sidebar of the home page in low windows."""
import pytest

from pdfthai import theme
from pdfthai import app as ui
from pdfthai.fonts import Catalogue
from test_ui import close_unasked, qt  # noqa: F401  the fixture

HEIGHTS = range(440, 801, 20)


@pytest.fixture(params=[theme.NORMAL, theme.LARGE, theme.LARGEST])
def home_window(qt, request):  # noqa: F811
    theme.use_text_size(request.param, qt)
    window = ui.MainWindow(Catalogue(), load_fonts=False)
    window.show()
    window.show_home()
    yield window
    close_unasked(window)
    theme.use_text_size(theme.NORMAL, qt)


@pytest.mark.parametrize("width", [1280, 900])
def test_nothing_in_the_sidebar_lies_over_another(qt, home_window, width):  # noqa: F811
    sidebar, wrong = home_window.home.sidebar, []
    for height in HEIGHTS:
        home_window.resize(width, height)
        for _ in range(3):
            qt.processEvents()
        boxes = [sidebar._logo.geometry(), *sorted((button.geometry() for button in sidebar._words), key=lambda box: box.y())]
        apart = all(above.bottom() < below.y() for above, below in zip(boxes, boxes[1:]))
        logo_whole = sidebar._logo.height() >= sidebar._logo.pixmap().deviceIndependentSize().height() - 1
        if not (apart and logo_whole and boxes[0].y() >= 4 and boxes[-1].bottom() <= sidebar.height() - 4):
            wrong.append((home_window.height(), apart, logo_whole, boxes[-1].bottom(), sidebar.height()))
    assert not wrong


def test_entries_keep_their_full_height_in_a_tall_window(qt, home_window):  # noqa: F811
    home_window.resize(1280, 1000)
    for _ in range(3):
        qt.processEvents()
    assert {button.height() for button in home_window.home.sidebar.places.values()} == {theme.px(50)}
