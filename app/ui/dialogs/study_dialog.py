"""Confusing words browser: similar-sounding words, confusing meanings and word families.
Two modes over the same filtered groups: a list with details, and A/B flashcards."""

import html
import random
import re
import string
from collections.abc import Callable

from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QPainter, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.repositories.study_repository import KINDS, StudyGroup, StudyRepository
from app.ui.widgets.vocabulary_view import draw_speaker

ALL_KINDS = "All groups"
CARD_COLUMNS = 4  # word boxes per row; groups with more words wrap to a second row
CARD_STYLE = """
QFrame#card { border: 1px solid palette(mid); border-radius: 8px; }
QLabel#letter { color: #ffb84d; font-weight: bold; }
QLabel#word { font-size: 16pt; font-weight: 600; }
QLabel#ipa { color: palette(placeholder-text); }
QLabel#meaning { font-size: 11pt; }
"""


def _text(value: str | None) -> str:
    return html.escape(value or "").replace("\n", "<br>")


def spoken_form(word: str) -> str:
    """What to say for a card label: "alternative (n/adj)" -> "alternative",
    "a number of + N số nhiều" -> "a number of" (the pattern note is Vietnamese, not for an English voice)."""
    return re.split(r"\s\+\s", re.sub(r"\s*\([^)]*\)", "", word))[0].strip()


def speaker_icon(widget: QWidget, size: int = 18) -> QIcon:
    """The widget's vector speaker icon, in the text colour of `widget`'s palette, sharp at any DPI."""
    ratio = widget.devicePixelRatioF()
    pixmap = QPixmap(round(size * ratio), round(size * ratio))
    pixmap.setDevicePixelRatio(ratio)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    draw_speaker(painter, QRectF(1, 1, size - 2, size - 2), widget.palette().text().color())
    painter.end()
    return QIcon(pixmap)


class FlashcardView(QWidget):
    """One group per card: its words side by side as A / B / C…; flipping reveals meanings and the explanation."""

    def __init__(self, speak: Callable[[str], None] | None = None, parent: QWidget | None = None) -> None:
        """speak(text) reads a word aloud; None (no speech available) hides the speaker buttons."""
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # receives Space / arrows
        self._speak = speak
        self.setStyleSheet(CARD_STYLE)
        self.cards: list[StudyGroup] = []
        self.index = 0
        self.flipped = False

        self.header = QLabel()
        self.grid = QGridLayout()
        self.grid.setSpacing(10)
        self.back = QLabel(wordWrap=True, textFormat=Qt.TextFormat.RichText)
        self.back.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.prev = QPushButton("◀ Prev")
        self.flip = QPushButton("Flip (Space)")
        self.next = QPushButton("Next ▶")
        self.shuffle = QPushButton("Shuffle")

        for button in (self.prev, self.flip, self.next, self.shuffle):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # keyboard stays on the card
        nav = QHBoxLayout()
        for button in (self.prev, self.flip, self.next):
            nav.addWidget(button)
        nav.addStretch()
        nav.addWidget(self.shuffle)
        layout = QVBoxLayout(self)
        layout.addWidget(self.header)
        layout.addLayout(self.grid)
        layout.addWidget(self.back, 1)
        layout.addLayout(nav)

        self.prev.clicked.connect(lambda: self.go(-1))
        self.next.clicked.connect(lambda: self.go(1))
        self.flip.clicked.connect(self.toggle)
        self.shuffle.clicked.connect(self._shuffle)
        for key, slot in ((Qt.Key.Key_Space, self.toggle), (Qt.Key.Key_Left, lambda: self.go(-1)),
                          (Qt.Key.Key_Right, lambda: self.go(1))):
            shortcut = QShortcut(QKeySequence(key), self, slot)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)

    def set_cards(self, cards: list[StudyGroup], start: int = 0) -> None:
        self.cards = list(cards)
        self.index = min(max(start, 0), max(len(self.cards) - 1, 0))
        self.flipped = False
        self._render()

    def go(self, step: int) -> None:
        if self.cards:
            self.index = (self.index + step) % len(self.cards)
            self.flipped = False
            self._render()

    def toggle(self) -> None:
        if self.cards:
            self.flipped = not self.flipped
            self._render()

    def _shuffle(self) -> None:
        random.shuffle(self.cards)
        self.set_cards(self.cards)

    def _render(self) -> None:
        while self.grid.count():
            old = self.grid.takeAt(0).widget()
            old.hide()  # deleteLater runs after the next paint: hide now or old boxes draw over the new ones
            old.deleteLater()
        for button in (self.prev, self.flip, self.next, self.shuffle):
            button.setEnabled(bool(self.cards))
        if not self.cards:
            self.header.setText("No groups match the filter.")
            self.back.clear()
            return
        g = self.cards[self.index]
        kind = " · ".join(x for x in (KINDS[g.kind], g.category) if x)
        self.header.setText(f"<b>{self.index + 1} / {len(self.cards)}</b> &nbsp; {html.escape(kind)}")
        items = g.items or [{"word": w} for w in g.title.split(" / ")]
        for i, item in enumerate(items):
            self.grid.addWidget(self._word_box(i, item), i // CARD_COLUMNS, i % CARD_COLUMNS)
        if self.flipped:
            parts = [("Khác biệt", g.difference), ("Ví dụ", g.example), ("Mẹo", g.tip)]
            body = "".join(f"<p><b>{label}:</b><br>{_text(value)}</p>" for label, value in parts if value)
            self.back.setText(body or _text(g.detail))
        else:
            self.back.setText("<i>Nghĩa của từng từ là gì? Nhấn Space để lật thẻ.</i>")

    def _word_box(self, i: int, item: dict) -> QFrame:
        box = QFrame(objectName="card")
        col = QVBoxLayout(box)
        letter = string.ascii_uppercase[i] if i < 26 else str(i + 1)
        meaning = item.get("meaning") if self.flipped else "?"
        for name, text in (("letter", letter), ("word", item.get("word")), ("ipa", item.get("ipa")),
                           ("meaning", meaning)):
            if name == "ipa" and self._speak and item.get("word"):
                col.addLayout(self._ipa_row(text, item["word"]))  # IPA + speaker (speaker alone if no IPA)
            elif text:
                label = QLabel(text, objectName=name, wordWrap=True)
                label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
                col.addWidget(label)
        col.addStretch()
        return box

    def _ipa_row(self, ipa: str | None, word: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(4)
        row.addStretch()
        if ipa:
            row.addWidget(QLabel(ipa, objectName="ipa"))
        button = QToolButton(objectName="speak", autoRaise=True, toolTip=f"Listen: {spoken_form(word)}")
        button.setIcon(speaker_icon(self))
        button.setIconSize(QSize(18, 18))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Space / arrows stay with the card
        button.clicked.connect(lambda: self._speak(spoken_form(word)))
        row.addWidget(button)
        row.addStretch()
        return row


class StudyDialog(QDialog):
    def __init__(
        self,
        repository: StudyRepository,
        search: str = "",
        parent: QWidget | None = None,
        speak: Callable[[str], None] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Confusing words")
        self.resize(900, 560)
        self._repo = repository
        self._groups: list[StudyGroup] = []

        self.kind = QComboBox()
        self.kind.addItem(ALL_KINDS, None)
        for key, label in KINDS.items():
            self.kind.addItem(label, key)
        self.search = QLineEdit(search, placeholderText="Search word, meaning or tip…", clearButtonEnabled=True)
        self.mode = QPushButton("Flashcards", checkable=True)
        self.list = QListWidget()
        self.detail = QPlainTextEdit(readOnly=True)
        self.cards = FlashcardView(speak)
        self.count = QLabel()
        close = QPushButton("Close")

        filters = QHBoxLayout()
        filters.addWidget(self.kind, 1)
        filters.addWidget(self.search, 2)
        filters.addWidget(self.mode)
        splitter = QSplitter()
        splitter.addWidget(self.list)
        splitter.addWidget(self.detail)
        splitter.setSizes([300, 600])
        self.pages = QStackedWidget()
        self.pages.addWidget(splitter)
        self.pages.addWidget(self.cards)
        bottom = QHBoxLayout()
        bottom.addWidget(self.count)
        bottom.addStretch()
        bottom.addWidget(close)
        layout = QVBoxLayout(self)
        layout.addLayout(filters)
        layout.addWidget(self.pages)
        layout.addLayout(bottom)

        self.kind.currentIndexChanged.connect(self.refresh)
        self.search.textChanged.connect(self.refresh)
        self.list.currentItemChanged.connect(self._show)
        self.mode.toggled.connect(self._set_mode)
        close.clicked.connect(self.accept)
        self.refresh()

    def refresh(self) -> None:
        self._groups = self._repo.search(self.kind.currentData(), self.search.text())
        self.list.clear()
        for g in self._groups:
            item = QListWidgetItem(g.title if self.kind.currentData() else f"{g.title}  ·  {KINDS[g.kind]}")
            item.setData(Qt.ItemDataRole.UserRole, g)
            self.list.addItem(item)
        self.count.setText(f"{len(self._groups)} groups")
        if self._groups:
            self.list.setCurrentRow(0)
        else:
            self.detail.clear()
        if self.mode.isChecked():
            self.cards.set_cards(self._groups)

    def _set_mode(self, flashcards: bool) -> None:
        if flashcards:  # start from the group selected in the list
            self.cards.set_cards(self._groups, self.list.currentRow())
        self.pages.setCurrentIndex(int(flashcards))
        if flashcards:
            self.cards.setFocus()

    def _show(self, item: QListWidgetItem | None) -> None:
        g = item.data(Qt.ItemDataRole.UserRole) if item else None
        if g is None:
            self.detail.clear()
            return
        head = [g.title, " · ".join(x for x in (KINDS[g.kind], g.category) if x), ""]
        tail = ["", f"Source: {g.source}"] if g.source else []
        self.detail.setPlainText("\n".join(head + [g.detail] + tail))
