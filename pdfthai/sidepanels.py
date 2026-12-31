"""What lies beside the page for signing and for notes."""
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QFrame, QHBoxLayout, QListWidget, QListWidgetItem, QMessageBox,
                               QPushButton, QScrollArea, QVBoxLayout, QWidget)

from . import savedsignatures
from .icons import icon, tinted
from .language import tr
from .messages import NAME, show_error
from .parts import Glyph, label, picture_button
from .thai import with_places_to_wrap
from .theme import DEEP, FAINT, px

CARD_HEIGHT = 110


class SidePanel(QScrollArea):
    """A heading, a line that says what to do, and whatever the panel is for."""
    WIDTH = 300

    def __init__(self, title, hint):
        super().__init__()
        self.setObjectName("sideArea")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        body = QWidget()
        body.setObjectName("sidePanel")
        body.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.column = QVBoxLayout(body)
        self.column.setContentsMargins(px(20), px(22), px(20), px(16))
        self.column.setSpacing(px(6))
        self.column.addWidget(label(title, "section"))
        self.column.addWidget(label(hint, "cardText", True))
        self.column.addSpacing(px(8))
        self.setWidget(body)


class SignatureCard(QPushButton):
    """One signature that can be put on a page. The chosen one has a frame and a check mark."""
    removeWanted = Signal()

    def __init__(self, image: QImage, name, can_be_removed):
        super().__init__()
        self.setObjectName("signature")
        self.setCheckable(True)
        self.setFixedHeight(px(CARD_HEIGHT))
        self.setAccessibleName(name)
        self.image, self._name = image, name
        remove = picture_button("delete", tr("ลบลายเซ็นนี้ออกจากเครื่อง"), 16)
        remove.setObjectName("bin")
        remove.setIcon(icon("delete", "#c83c28"))
        remove.clicked.connect(lambda *_: self.removeWanted.emit())
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, px(8), px(6))
        row.addStretch()
        row.addWidget(remove, 0, Qt.AlignmentFlag.AlignBottom)
        remove.setVisible(can_be_removed)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        room = QRectF(self.rect()).adjusted(px(22), px(12), -px(44), -px(30))
        size = self.image.size().toSizeF()
        size.scale(room.size(), Qt.AspectRatioMode.KeepAspectRatio)
        place = QRectF(room.topLeft(), size)
        place.moveCenter(room.center())
        ratio = self.devicePixelRatioF()
        painter.drawImage(place, self.image.scaled((size * ratio).toSize(), Qt.AspectRatioMode.IgnoreAspectRatio,
                                                   Qt.TransformationMode.SmoothTransformation))
        font = QFont("Anuphan")
        font.setPixelSize(px(13))
        painter.setFont(font)
        painter.setPen(QColor(FAINT))
        painter.drawText(self.rect().adjusted(px(16), 0, 0, -px(7)), Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignLeft, self._name)
        if self.isChecked():
            self._paint_check(painter)

    def _paint_check(self, painter):
        side = px(25)
        badge = QRectF(self.width() - side - px(8), px(8), side, side)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(DEEP))
        painter.drawEllipse(badge)
        check = badge.adjusted(side * 0.2, side * 0.2, -side * 0.2, -side * 0.2)
        dots = tinted("check", "#ffffff", round(check.width() * self.devicePixelRatioF()))
        painter.drawPixmap(check, dots, QRectF(dots.rect()))


class SignPanel(SidePanel):
    """The signatures of the person. The chosen one goes where the page is clicked."""
    chosen = Signal()       # another signature was chosen
    addWanted = Signal()

    def __init__(self):
        super().__init__(tr("ลายเซ็นของฉัน"), tr("เลือกลายเซ็น แล้วคลิกตรงที่จะวาง"))
        self.cards: list[SignatureCard] = []
        self._group = QButtonGroup(self)
        self._list = QVBoxLayout()
        self._list.setSpacing(px(14))
        self._borrowed: QImage | None = None    # a signature that is used now but not remembered
        self.column.addLayout(self._list)
        self.column.addSpacing(px(12))
        self.add_button = QPushButton(icon("upload", "#f06e0a"), "  " + tr("เพิ่มรูปลายเซ็น"))
        self.add_button.setObjectName("drop")
        self.add_button.setIconSize(QSize(px(24), px(24)))
        self.add_button.setFixedHeight(px(78))
        self.add_button.clicked.connect(lambda *_: self.addWanted.emit())
        self.column.addWidget(self.add_button)
        self.column.addSpacing(px(14))
        self.column.addWidget(label(tr("ถ่ายรูปลายเซ็นบนกระดาษขาว\nแล้วเลือกรูปนั้นมาใช้ (PNG หรือ JPG)"), "cardText", True))
        self.column.addSpacing(px(14))
        self.column.addWidget(self._privacy())
        self.column.addStretch()
        self.refresh()

    @staticmethod
    def _privacy():
        note = QFrame()
        note.setObjectName("cream")
        row = QHBoxLayout(note)
        row.setContentsMargins(px(13), px(12), px(12), px(12))
        row.setSpacing(px(9))
        row.addWidget(Glyph("lock", DEEP, 18), 0, Qt.AlignmentFlag.AlignTop)
        words = QVBoxLayout()
        words.setSpacing(px(2))
        words.addWidget(label(tr("ลายเซ็นเก็บไว้ในเครื่องนี้เท่านั้น"), "strong", True))
        words.addWidget(label(tr("กดถังขยะบนการ์ดเพื่อลบได้ทุกเมื่อ"), "cardText", True))
        row.addLayout(words, 1)
        return note

    def refresh(self, borrowed: QImage | None = None):
        """Show the remembered signatures as they are now. A borrowed one is used without being remembered."""
        self._borrowed = borrowed or self._borrowed
        for card in self.cards:
            self._group.removeButton(card)
            card.hide()
            card.deleteLater()
        saved = savedsignatures.every_one()
        self.cards = [self._card(self._borrowed, tr("ใช้ครั้งนี้เท่านั้น"), None)] if self._borrowed else []
        self.cards += [self._card(signature.image, tr("ลายเซ็น {}", number), signature) for number, signature in enumerate(saved, 1)]
        if self.cards:
            self.cards[0].setChecked(True)

    def _card(self, image, name, signature) -> SignatureCard:
        card = SignatureCard(image, name, signature is not None)
        card.clicked.connect(lambda *_: self.chosen.emit())
        card.removeWanted.connect(lambda: self._remove(signature))
        self._group.addButton(card)
        self._list.addWidget(card)
        return card

    def _remove(self, signature):
        question = tr("ลบลายเซ็นนี้ออกจากที่จำไว้ไหม\nลายเซ็นที่วางในเอกสารแล้วยังอยู่เหมือนเดิม")
        if QMessageBox.question(self, NAME, question) != QMessageBox.StandardButton.Yes:
            return
        try:
            savedsignatures.forget(signature)
        except OSError as error:
            show_error(self, tr("ลบลายเซ็นที่จำไว้ไม่ได้"), error)
        self.refresh()

    def picture(self) -> QImage | None:
        return next((card.image for card in self.cards if card.isChecked()), None)


class NotesPanel(SidePanel):
    """Every note of the document. A click goes to its page."""
    noteWanted = Signal(int, object)    # page number and note
    openWanted = Signal(int, object)

    def __init__(self):
        super().__init__(tr("โน้ตในไฟล์นี้"), tr("คลิกเพื่อไปที่โน้ต ดับเบิลคลิกเพื่อแก้"))
        self.list = QListWidget()
        self.list.setObjectName("notes")
        self.list.setAccessibleName(tr("โน้ตในไฟล์นี้"))
        self.list.setWordWrap(True)
        self.list.setSpacing(px(3))
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.list.itemClicked.connect(lambda item: self.noteWanted.emit(*item.data(Qt.ItemDataRole.UserRole)))
        # Queued, because changing a note makes the list anew, which it survives only after the click.
        self.list.itemDoubleClicked.connect(self._open_chosen, Qt.ConnectionType.QueuedConnection)
        self._empty = label(tr("ยังไม่มีโน้ต คลิกบนหน้าเพื่อแปะโน้ตแรก"), "quiet", True)
        self.column.addWidget(self._empty)
        self.column.addWidget(self.list, 1)
        self.column.addStretch()

    def _open_chosen(self, *_):
        chosen = self.chosen()
        if chosen:
            self.openWanted.emit(*chosen)

    def show_notes(self, document):
        """List the notes again, with the same one chosen."""
        before = self.chosen()
        self.list.clear()
        for number in range(document.page_count if document else 0):
            for remark in document.additions.remarks(number):
                self._add(number, remark, chosen=bool(before) and before[0] == number and before[1].xref == remark.xref)
        self.list.setVisible(self.list.count() > 0)
        self._empty.setVisible(self.list.count() == 0)

    def _add(self, number, remark, chosen):
        item = QListWidgetItem(icon("note", DEEP), tr("หน้า {}", number + 1) + "\n" + with_places_to_wrap(remark.text.strip() or "-"))
        item.setData(Qt.ItemDataRole.UserRole, (number, remark))
        item.setToolTip(remark.text)
        self.list.addItem(item)
        if chosen:
            self.list.setCurrentItem(item)

    def chosen(self):
        """(page number, note), or None."""
        item = self.list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None
