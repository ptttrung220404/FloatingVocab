"""Frameless, translucent, always-on-top desktop widget."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QMouseEvent, QPainter, QPaintEvent, QResizeEvent, QScreen
from PySide6.QtWidgets import QHBoxLayout, QLayout, QMenu, QToolButton, QWidget

from app.core.constants import (
    BACKDROP_ALPHA,
    CONTENT_MARGINS,
    CORNER_RADIUS,
    MENU_BUTTON_SPACING,
    MENU_BUTTON_STYLE,
    MIN_REACHABLE,
    SCREEN_MARGIN,
)
from app.ui.widgets.vocabulary_view import VocabularyView


def default_position(available: QRect, size: QSize, margin: int = SCREEN_MARGIN) -> QPoint:
    """Bottom-right corner of a screen's available area (excludes the taskbar)."""
    return QPoint(
        available.x() + available.width() - size.width() - margin,
        available.y() + available.height() - size.height() - margin,
    )


def anchored_geometry(old: QRect, new_size: QSize, available: QRect) -> QRect:
    """Resize keeping the edges nearest the screen border fixed, then keep it on-screen.

    A widget parked bottom-right grows up/left; one parked top-left grows down/right.
    """
    x, y = old.x(), old.y()
    if old.center().x() >= available.center().x():
        x = old.x() + old.width() - new_size.width()
    if old.center().y() >= available.center().y():
        y = old.y() + old.height() - new_size.height()
    x = max(available.x(), min(x, available.x() + available.width() - new_size.width()))
    y = max(available.y(), min(y, available.y() + available.height() - new_size.height()))
    return QRect(QPoint(x, y), new_size)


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

        self.view = VocabularyView(self)

        self.menu_button = QToolButton(self)
        self.menu_button.setText("⚙︎")  # gear, text (not emoji) presentation
        self.menu_button.setToolTip("Menu")
        self.menu_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.menu_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.menu_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.menu_button.setStyleSheet(MENU_BUTTON_STYLE)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(*CONTENT_MARGINS)
        layout.setSpacing(MENU_BUTTON_SPACING)
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)  # window follows text size
        layout.addWidget(self.view)
        layout.addWidget(self.menu_button, 0, Qt.AlignmentFlag.AlignTop)

        self._watch_screens()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        old = event.oldSize()
        if self.isVisible() and old.isValid():
            target = anchored_geometry(QRect(self.pos(), old), event.size(), self.screen().availableGeometry())
            self.move(target.topLeft())

    def set_menu(self, menu: QMenu) -> None:
        """Menu shown by the top-right button."""
        self.menu_button.setMenu(menu)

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
