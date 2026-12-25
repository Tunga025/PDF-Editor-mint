"""Work in a second thread with a window that shows how far it is, for things like downloads."""
from PySide6.QtCore import QEventLoop, QTimer

from .messages import ProgressWindow
from .updates import Errand

BLINK = 40   # milliseconds


def rest():
    """Let the window live for a moment."""
    loop = QEventLoop()
    QTimer.singleShot(BLINK, loop.quit)
    loop.exec()


def send(parent, work) -> list:
    """Do work in a second thread. Its (result, error) will appear in the list."""
    outcome = []
    errand = Errand(parent, work)
    errand.done.connect(lambda *result: outcome.append(result))
    errand.start()
    return outcome


def wait_with_progress(parent, words, steps, work):
    """The result of work(note), where note(steps done) answers False once the person has stopped it. None then."""
    state = {"done": 0, "go on": True}

    def note(done, *_):
        state["done"] = done
        return state["go on"]
    outcome = send(parent, lambda: work(note))
    with ProgressWindow(parent, words, steps, 0) as progress:
        while not outcome and state["go on"]:
            state["go on"] = progress(min(state["done"], steps - 1))
            rest()
    if not outcome:
        return None  # the thread notices by itself that it was stopped
    result, error = outcome[0]
    if error:
        raise error
    return result
