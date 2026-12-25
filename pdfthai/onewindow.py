"""Files opened from the desktop go to the window that is open already, as new tabs."""
import getpass
import json
import re

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

NAME = "PDFEditorMint-" + (re.sub(r"\W", "_", getpass.getuser()) or "user")
WAIT = 300           # milliseconds to find another window
WAIT_ANSWER = 2000   # it may be busy drawing
TAKEN = b"taken\n"


def _reach(name) -> QLocalSocket | None:
    line = QLocalSocket()
    line.connectToServer(name)
    return line if line.waitForConnected(WAIT) else None


def hand_over(paths, name=NAME) -> bool:
    """Give paths to the window that is open. False when there is none, or it does not answer."""
    line = _reach(name)
    if not line:
        return False
    line.write(json.dumps(paths).encode() + b"\n")
    answered = line.waitForBytesWritten(WAIT_ANSWER) and line.waitForReadyRead(WAIT_ANSWER)
    taken = answered and bytes(line.readAll().data()) == TAKEN
    line.abort()
    return taken


class Reception(QObject):
    """Takes the files that later starts of the program hand over."""
    arrived = Signal(list)

    def __init__(self, parent, name=NAME):
        super().__init__(parent)
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)  # nobody else on this computer
        self._server.newConnection.connect(self._answer)
        if _reach(name):
            return  # an earlier window takes them
        QLocalServer.removeServer(name)  # left behind where the program was stopped by force
        self._server.listen(name)

    def _answer(self):
        while line := self._server.nextPendingConnection():
            line.readyRead.connect(lambda line=line: self._read(line))
            line.disconnected.connect(line.deleteLater)
            self._read(line)

    def _read(self, line):
        """A start that got no answer in time has gone and opens its files itself."""
        if not line.canReadLine() or line.state() != QLocalSocket.LocalSocketState.ConnectedState:
            return
        try:
            paths = [str(path) for path in json.loads(bytes(line.readLine().data()))]
        except (TypeError, ValueError):
            line.abort()
            return
        line.write(TAKEN)
        if line.waitForBytesWritten(WAIT):
            self.arrived.emit(paths)
