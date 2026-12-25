"""The search box above the pages."""
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QToolButton, QWidget

from .icons import icon
from .language import tr


class FindBar(QWidget):
    """Search box above the pages."""

    def __init__(self, view):
        super().__init__()
        self.view = view
        self.setObjectName("findbar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.box = QLineEdit()
        self.box.setPlaceholderText(tr("ค้นหาในเอกสาร"))
        self.box.setAccessibleName(tr("คำที่ค้นหา"))
        self.box.setClearButtonEnabled(True)
        self.box.setMinimumHeight(30)
        self.box.setMaximumWidth(340)
        self.count = QLabel()
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 6, 10, 6)
        row.addWidget(self.box, 1)
        for name, tip, step in (("up", tr("ก่อนหน้า (Shift+F3)"), -1), ("down", tr("ถัดไป (F3)"), 1)):
            b = QToolButton()
            b.setIcon(icon(name))
            b.setToolTip(tip)
            b.setAccessibleName(tip)
            b.clicked.connect(lambda _, s=step: view.step_hit(s))
            row.addWidget(b)
        row.addWidget(self.count)
        row.addStretch(1)
        close = QToolButton()
        close.setIcon(icon("close"))
        close.setToolTip(tr("ปิดการค้นหา (Esc)"))
        close.setAccessibleName(tr("ปิดการค้นหา"))
        close.clicked.connect(self.leave)
        row.addWidget(close)
        self._wait = QTimer(self, singleShot=True, interval=250)
        self._wait.timeout.connect(self._start)
        self.box.textChanged.connect(lambda: self._wait.start())
        self.box.installEventFilter(self)
        view.searchChanged.connect(self._show_count)
        self.hide()

    def enter(self):
        chosen = self.view.chosen_text()
        self.show()
        if chosen and "\n" not in chosen and len(chosen) < 80:
            self.box.setText(chosen)
        elif self.box.text():
            self._start()
        self.box.setFocus()
        self.box.selectAll()

    def leave(self):
        self._wait.stop()
        self.hide()
        self.view.search("")
        self.view.setFocus()

    def _start(self):
        self._wait.stop()
        self.view.search(self.box.text())

    def _show_count(self, busy):
        v = self.view
        if v.hits:
            place = f"{v.hit + 1} / " if v.hit >= 0 else ""
            self.count.setText(f"{place}{len(v.hits)}{tr(" กำลังค้นหา…") if busy else ''}")
        else:
            self.count.setText(tr("กำลังค้นหา…") if busy else tr("ไม่พบ") if self.box.text().strip() else "")

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self.leave()
                return True
            if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                if self._wait.isActive():
                    self._start()
                else:
                    self.view.step_hit(-1 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1)
                return True
        return super().eventFilter(watched, event)
