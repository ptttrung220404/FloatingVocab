"""Displays one word, its pronunciation (IPA) and meaning; cross-fades when the entry changes.

Text is painted manually with an animated alpha instead of QGraphicsOpacityEffect,
which renders unreliably inside translucent top-level windows on Windows.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QTextLayout,
)
from PySide6.QtWidgets import QToolTip, QWidget

from app.core.constants import (
    CONFUSION_COLOR,
    EMPTY_TEXT,
    FADE_MS,
    FONT_FAMILY,
    LINE_GAP,
    MAX_MEANING_LINES,
    MAX_TEXT_WIDTH,
    MAX_WORD_LINES,
    MEANING_COLOR,
    MEANING_POINT_SIZE,
    PRONUNCIATION_ALPHA,
    PRONUNCIATION_SIZE_DELTA,
    SPEAKER_ALPHA,
    SPEAKER_GAP,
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


def _ipa_font(family: str, meaning_size: int) -> QFont:
    """Pronunciation is a step smaller than the meaning: present but secondary."""
    return QFont(family, max(8, meaning_size - PRONUNCIATION_SIZE_DELTA))


def draw_speaker(painter: QPainter, rect: QRectF, color: QColor) -> None:
    """Vector speaker icon (cone + two sound waves); crisp at any DPI, matches the text colour."""
    s, x, y = rect.width(), rect.x(), rect.y()
    body = QPainterPath()
    body.moveTo(x, y + 0.36 * s)
    for px, py in ((0.22, 0.36), (0.5, 0.12), (0.5, 0.88), (0.22, 0.64), (0.0, 0.64)):
        body.lineTo(x + px * s, y + py * s)
    body.closeSubpath()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(body)
    pen = QPen(color, max(1.2, s * 0.09))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    cx, cy = x + 0.5 * s, y + 0.5 * s
    for r in (0.2 * s, 0.38 * s):
        painter.drawArc(QRectF(cx - r, cy - r, 2 * r, 2 * r), -45 * 16, 90 * 16)


def draw_warning(painter: QPainter, rect: QRectF, color: QColor) -> None:
    """Vector "!" badge: filled circle with the mark knocked out in dark."""
    s, cx = rect.width(), rect.center().x()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawEllipse(rect)
    pen = QPen(QColor(0, 0, 0, round(210 * color.alphaF())), max(1.5, s * 0.14))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawLine(QPointF(cx, rect.y() + 0.24 * s), QPointF(cx, rect.y() + 0.56 * s))
    painter.drawPoint(QPointF(cx, rect.y() + 0.77 * s))


class VocabularyView(QWidget):
    speak_requested = Signal()  # the speaker icon was clicked
    confusion_requested = Signal(str)  # the "!" icon was clicked; carries the word

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)  # window is never active
        self.setMouseTracking(True)  # hover feedback on the speaker icon
        self._text_width = MAX_TEXT_WIDTH
        self._speaker_visible = False
        self._hover: str | None = None  # "speaker" / "confusion" icon under the mouse
        self._confusion_lookup: Callable[[str], list[str]] = lambda word: []
        self._confusables: list[str] = []  # words the shown one is easily confused with
        self._word_font = QFont(FONT_FAMILY, WORD_POINT_SIZE, QFont.Weight.DemiBold)
        self._meaning_font = QFont(FONT_FAMILY, MEANING_POINT_SIZE)
        self._ipa_font = _ipa_font(FONT_FAMILY, MEANING_POINT_SIZE)
        self._show_pronunciation = True
        self._word_color = WORD_COLOR
        self._meaning_color = MEANING_COLOR
        self._empty_text = EMPTY_TEXT
        self._shown: Vocabulary | None = None  # entry currently laid out (None = empty state)
        self._word_lines: list[str] = []
        self._ipa_lines: list[str] = []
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
        self._ipa_font = _ipa_font(family, meaning_size)
        self._word_color, self._meaning_color = word_color, meaning_color
        self._relayout()

    def set_show_pronunciation(self, show: bool) -> None:
        self._show_pronunciation = show
        self._relayout()

    def set_text_width(self, width: int) -> None:
        """Fixed width of the text column; text wraps inside it."""
        self._text_width = max(80, width)
        self._relayout()

    def set_confusion_lookup(self, lookup: Callable[[str], list[str]]) -> None:
        """word -> words it is easily confused with; a non-empty result shows the "!" icon."""
        self._confusion_lookup = lookup
        self._relayout()

    def set_speaker_visible(self, visible: bool) -> None:
        self._speaker_visible = visible
        self._relayout()

    @property
    def shown(self) -> Vocabulary | None:
        """The entry currently on screen (lags the rotation by the fade-out)."""
        return self._shown

    def set_empty_text(self, text: str) -> None:
        self._empty_text = text
        if self._shown is None and self._meaning_lines:
            self._layout(None)
            self.update()

    # --- layout -------------------------------------------------------------

    def _blocks(self) -> list[tuple[str, list[str], QFont, QColor]]:
        """Non-empty text blocks top to bottom: (name, lines, font, colour)."""
        ipa_color = QColor(self._meaning_color)
        ipa_color.setAlphaF(PRONUNCIATION_ALPHA)
        blocks = [
            ("word", self._word_lines, self._word_font, QColor(self._word_color)),
            ("ipa", self._ipa_lines, self._ipa_font, ipa_color),
            ("meaning", self._meaning_lines, self._meaning_font, QColor(self._meaning_color)),
        ]
        return [b for b in blocks if b[1]]

    def sizeHint(self) -> QSize:
        blocks = self._blocks()
        height = sum(len(lines) * QFontMetrics(font).lineSpacing() for _, lines, font, _ in blocks)
        height += LINE_GAP * max(0, len(blocks) - 1)
        return QSize(self._text_width, max(height, 1))  # fixed width; height follows the text

    def _speaker_size(self) -> int:
        return round(QFontMetrics(self._ipa_font).height() * 0.85)

    def confusion_rect(self) -> QRectF | None:
        """The "!" icon, right after the last line of the word (always the first block)."""
        if not self._confusables or self._shown is None or not self._word_lines:
            return None
        fm, size = QFontMetrics(self._word_font), self._speaker_size()
        x = fm.horizontalAdvance(self._word_lines[-1]) + SPEAKER_GAP
        y = (len(self._word_lines) - 1) * fm.lineSpacing() + (fm.height() - size) / 2
        return QRectF(x, y, size, size)

    def speaker_rect(self) -> QRectF | None:
        """Where the speaker icon sits: after the IPA line, or after the word if there is no IPA."""
        if not self._speaker_visible or self._shown is None:
            return None
        host = "ipa" if self._ipa_lines else "word"
        y = 0
        for name, lines, font, _ in self._blocks():
            fm = QFontMetrics(font)
            if name == host:
                y += (len(lines) - 1) * fm.lineSpacing()  # last line of the host block
                size = self._speaker_size()
                x = fm.horizontalAdvance(lines[-1]) + SPEAKER_GAP
                if name == "word" and (badge := self.confusion_rect()) is not None:
                    x = badge.right() + SPEAKER_GAP  # sits after the "!" on the same line
                return QRectF(x, y + (fm.height() - size) / 2, size, size)
            y += len(lines) * fm.lineSpacing() + LINE_GAP
        return None

    def minimumSizeHint(self) -> QSize:
        return self.sizeHint()

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        if self._alpha <= 0:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        y = 0
        for _, lines, font, color in self._blocks():
            fm = QFontMetrics(font)
            color.setAlphaF(color.alphaF() * self._alpha)
            painter.setFont(font)
            painter.setPen(color)
            for line in lines:
                painter.drawText(QPointF(0, y + fm.ascent()), line)
                y += fm.lineSpacing()
            y += LINE_GAP
        if (rect := self.speaker_rect()) is not None:
            color = QColor(self._meaning_color)
            color.setAlphaF((1.0 if self._hover == "speaker" else SPEAKER_ALPHA) * self._alpha)
            draw_speaker(painter, rect, color)
        if (rect := self.confusion_rect()) is not None:
            color = QColor(CONFUSION_COLOR)
            color.setAlphaF((1.0 if self._hover == "confusion" else SPEAKER_ALPHA + 0.25) * self._alpha)
            draw_warning(painter, rect, color)

    # --- icon clicks (everything else falls through to the window: drag) ------

    def _icon_at(self, pos: QPointF) -> str | None:
        if self._alpha <= 0.5:
            return None
        for name, rect in (("speaker", self.speaker_rect()), ("confusion", self.confusion_rect())):
            if rect is not None and rect.adjusted(-4, -4, 4, 4).contains(pos):
                return name
        return None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        icon = self._icon_at(event.position()) if event.button() == Qt.MouseButton.LeftButton else None
        if icon == "speaker":
            self.speak_requested.emit()
        elif icon == "confusion":
            self.confusion_requested.emit(self._shown.word)
        else:
            event.ignore()  # parent starts the window drag
            return
        event.accept()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self._set_hover(self._icon_at(event.position()))
        event.ignore()

    def leaveEvent(self, event: QEvent) -> None:
        self._set_hover(None)
        super().leaveEvent(event)

    def event(self, event: QEvent) -> bool:
        """Over the "!" the tooltip names the confusable words instead of the whole entry."""
        if event.type() == QEvent.Type.ToolTip and self._icon_at(event.position()) == "confusion":
            QToolTip.showText(event.globalPos(), "Dễ nhầm với: " + ", ".join(self._confusables), self)
            return True
        return super().event(event)

    def _set_hover(self, hover: str | None) -> None:
        if hover != self._hover:
            self._hover = hover
            if hover:
                self.setCursor(Qt.CursorShape.PointingHandCursor)
            else:
                self.unsetCursor()
            self.update()

    # --- transition ---------------------------------------------------------

    def _apply_pending(self) -> None:
        vocab, self._pending = self._pending, _NOTHING
        self._layout(vocab)

    def _relayout(self) -> None:
        """Re-wrap what is on screen after a style change (nothing to do before the first entry)."""
        if self._word_lines or self._meaning_lines:
            self._layout(self._shown)
        self.update()

    def _layout(self, vocab: Vocabulary | None) -> None:
        self._shown = vocab
        self._word_lines, self._ipa_lines = [], []
        width = self._text_width
        if vocab is None:
            self._meaning_lines = wrap_text(self._empty_text, self._meaning_font, width, 2)
            self.setToolTip("")
            self.updateGeometry()
            return
        # Lines hosting an icon wrap narrower so the icon always fits beside them.
        self._confusables = self._confusion_lookup(vocab.word)
        icon = self._speaker_size() + SPEAKER_GAP
        reserve = icon if self._speaker_visible else 0
        if self._show_pronunciation and vocab.pronunciation:
            self._ipa_lines = wrap_text(vocab.pronunciation, self._ipa_font, width - reserve, 1)
        word_width = width - (icon if self._confusables else 0) - (0 if self._ipa_lines else reserve)
        self._word_lines = wrap_text(vocab.word, self._word_font, word_width, MAX_WORD_LINES)
        self._meaning_lines = wrap_text(vocab.meaning, self._meaning_font, width, MAX_MEANING_LINES)
        tags = " · ".join(t for t in (vocab.part_of_speech, vocab.cefr) if t)
        tooltip = [vocab.word + (f"  ({tags})" if tags else ""), vocab.pronunciation or "", vocab.meaning,
                   vocab.example or "", vocab.example_vi or ""]
        self.setToolTip("\n".join(t for t in tooltip if t))  # full entry, also when text is elided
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
