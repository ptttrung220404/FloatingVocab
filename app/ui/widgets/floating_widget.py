"""Frameless, translucent, always-on-top desktop widget."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent, QPainter, QPaintEvent, QScreen
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from app.core.constants import BACKDROP_ALPHA, CORNER_RADIUS, MIN_REACHABLE, SCREEN_MARGIN


def default_position(available: QRect, size: QSize, margin: int = SCREEN_MARGIN) -> QPoint:
    """Bottom-right corner of a screen's available area (excludes the taskbar)."""
    return QPoint(
        available.x() + available.width() - size.width() - margin,
        available.y() + available.height() - size.height() - margin,
    )


def is_reachable(frame: QRect, screens: list[QRect], min_visible: int = MIN_REACHABLE) -> bool:
    """True if enough of the window lies on some screen for the user to drag it back."""
    for screen in screens:
        overlap = frame.intersected(screen)
        if overlap.width() >= min_visible and overlap.height() >= min_visible:
            return True
    return False


class FloatingWidget(QWidget):
    def __init__(self) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool  # no taskbar button
            | Qt.WindowType.WindowDoesNotAcceptFocus,  # never steal keyboard focus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

        # ponytail: placeholder text; replaced by VocabularyView in Milestone 2
        label = QLabel("Floating Vocabulary")
        label.setStyleSheet("color: white; font-size: 16pt;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 10, 16, 10)
        layout.addWidget(label)

        self._watch_screens()

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, BACKDROP_ALPHA))
        painter.drawRoundedRect(self.rect(), CORNER_RADIUS, CORNER_RADIUS)

    # --- dragging -----------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            # Native move: Windows handles DPI changes and monitor crossing itself.
            self.windowHandle().startSystemMove()
            event.accept()
        else:
            super().mousePressEvent(event)

    # --- positioning --------------------------------------------------------

    def move_to_default(self) -> None:
        self.adjustSize()
        screen = QGuiApplication.primaryScreen()
        self.move(default_position(screen.availableGeometry(), self.size()))

    def ensure_reachable(self) -> None:
        """Pull the widget back if a monitor was unplugged or a resolution changed."""
        screens = [s.availableGeometry() for s in QGuiApplication.screens()]
        if not is_reachable(self.frameGeometry(), screens):
            self.move_to_default()

    def _watch_screens(self) -> None:
        app = QGuiApplication.instance()
        for screen in app.screens():
            self._watch_screen(screen)
        app.screenAdded.connect(self._watch_screen)
        app.screenRemoved.connect(self._schedule_reachability_check)

    def _watch_screen(self, screen: QScreen) -> None:
        screen.availableGeometryChanged.connect(self._schedule_reachability_check)

    def _schedule_reachability_check(self, *_: object) -> None:
        # Deferred: Windows finishes rearranging screens after the signal fires.
        QTimer.singleShot(0, self.ensure_reachable)
