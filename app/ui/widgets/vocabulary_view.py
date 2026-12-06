"""Displays one word and its meaning; cross-fades when the entry changes.

Text is painted manually with an animated alpha instead of QGraphicsOpacityEffect,
which renders unreliably inside translucent top-level windows on Windows.
"""

from PySide6.QtCore import QPointF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPaintEvent, QTextLayout
from PySide6.QtWidgets import QWidget

from app.core.constants import (
    EMPTY_TEXT,
    FADE_MS,
    FONT_FAMILY,
    LINE_GAP,
    MAX_MEANING_LINES,
    MAX_TEXT_WIDTH,
    MAX_WORD_LINES,
    MEANING_COLOR,
    MEANING_POINT_SIZE,
    WORD_COLOR,
    WORD_POINT_SIZE,
)
from app.models.vocabulary import Vocabulary

_NOTHING = object()  # "no pending entry" (None is a valid entry: the empty state)


def wrap_text(text: str, font: QFont, width: int, max_lines: int) -> list[str]:
    """Word-wrap text to width; if it needs more than max_lines, elide the last line."""
    text = text.strip().replace("\r\n", "\n").replace("\n", " ")  # QTextLayout line break
    if not text:
        return []
    utf16 = text.encode("utf-16-le")  # QTextLayout positions are UTF-16 code units

    def substring(start: int, length: int | None = None) -> str:
        end = len(utf16) if length is None else 2 * (start + length)
        return utf16[2 * start : end].decode("utf-16-le")

    layout = QTextLayout(text, font)
    lines: list[str] = []
    layout.beginLayout()
    while (line := layout.createLine()).isValid():
        line.setLineWidth(width)
        if len(lines) == max_lines - 1:
            rest = substring(line.textStart()).replace(" ", " ").strip()
            lines.append(QFontMetrics(font).elidedText(rest, Qt.TextElideMode.ElideRight, width))
            break
        lines.append(substring(line.textStart(), line.textLength()).strip())
    layout.endLayout()
    return lines


class VocabularyView(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)  # window is never active
        self._word_font = QFont(FONT_FAMILY, WORD_POINT_SIZE, QFont.Weight.DemiBold)
        self._meaning_font = QFont(FONT_FAMILY, MEANING_POINT_SIZE)
        self._word_color = WORD_COLOR
        self._meaning_color = MEANING_COLOR
        self._empty_text = EMPTY_TEXT
        self._shown: Vocabulary | None = None  # entry currently laid out (None = empty state)
        self._word_lines: list[str] = []
        self._meaning_lines: list[str] = []
        self._pending: object = _NOTHING
        self._alpha = 0.0
        self._target = 0.0

        self._anim = QVariantAnimation(self)
        self._anim.valueChanged.connect(self._set_alpha)
        self._anim.finished.connect(self._on_fade_finished)

    # --- public API ---------------------------------------------------------

    def set_vocabulary(self, vocab: Vocabulary | None) -> None:
        """Show an entry (None = empty state). Fades out the current one first."""
        self._pending = vocab
        if self._word_lines or self._meaning_lines:
            self._fade_to(0.0)  # swap happens when fade-out finishes
        else:
            self._apply_pending()
            self._fade_to(1.0)

    def set_style(self, family: str, word_size: int, meaning_size: int, word_color: str, meaning_color: str) -> None:
        """Change typography; the current entry is re-wrapped immediately."""
        self._word_font = QFont(family, word_size, QFont.Weight.DemiBold)
        self._meaning_font = QFont(family, meaning_size)
        self._word_color, self._meaning_color = word_color, meaning_color
        if self._word_lines or self._meaning_lines:
            self._layout(self._shown)
        self.update()

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        if self._shown is None and self._meaning_lines:
            self._layout(None)
            self.update()

    # --- layout -------------------------------------------------------------

    def sizeHint(self) -> QSize:
        word_fm, meaning_fm = QFontMetrics(self._word_font), QFontMetrics(self._meaning_font)
        width = max(
            [word_fm.horizontalAdvance(s) for s in self._word_lines]
            + [meaning_fm.horizontalAdvance(s) for s in self._meaning_lines]
            + [1]
        )
        height = len(self._word_lines) * word_fm.lineSpacing() + len(self._meaning_lines) * meaning_fm.lineSpacing()
        if self._word_lines and self._meaning_lines:
            height += LINE_GAP
        return QSize(width + 1, max(height, 1))

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._alpha <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        y = 0
        y = self._draw_block(painter, y, self._word_lines, self._word_font, self._word_color)
        if self._word_lines:
            y += LINE_GAP
        self._draw_block(painter, y, self._meaning_lines, self._meaning_font, self._meaning_color)

    def _draw_block(self, painter: QPainter, y: int, lines: list[str], font: QFont, color: str) -> int:
        fm = QFontMetrics(font)
        c = QColor(color)
        c.setAlphaF(c.alphaF() * self._alpha)
        painter.setFont(font)
        painter.setPen(c)
        for line in lines:
            painter.drawText(QPointF(0, y + fm.ascent()), line)
            y += fm.lineSpacing()
        return y

    # --- transition ---------------------------------------------------------

    def _apply_pending(self) -> None:
        vocab, self._pending = self._pending, _NOTHING
        self._layout(vocab)

    def _layout(self, vocab: Vocabulary | None) -> None:
        self._shown = vocab
        if vocab is None:
            self._word_lines = []
            self._meaning_lines = wrap_text(self._empty_text, self._meaning_font, MAX_TEXT_WIDTH, 2)
        else:
            self._word_lines = wrap_text(vocab.word, self._word_font, MAX_TEXT_WIDTH, MAX_WORD_LINES)
            self._meaning_lines = wrap_text(vocab.meaning, self._meaning_font, MAX_TEXT_WIDTH, MAX_MEANING_LINES)
        self.setToolTip("" if vocab is None else f"{vocab.word}\n{vocab.meaning}")  # full text if elided
        self.updateGeometry()

    def _fade_to(self, target: float) -> None:
        self._target = target
        self._anim.stop()
        distance = abs(target - self._alpha)
        if distance == 0:
            self._on_fade_finished()
            return
        self._anim.setStartValue(self._alpha)
        self._anim.setEndValue(target)
        self._anim.setDuration(max(1, int(FADE_MS * distance)))  # interrupted fades stay proportional
        self._anim.start()

    def _set_alpha(self, value: float) -> None:
        self._alpha = float(value)
        self.update()

    def _on_fade_finished(self) -> None:
        if self._target == 0.0 and self._pending is not _NOTHING:
            self._apply_pending()
            self._fade_to(1.0)
