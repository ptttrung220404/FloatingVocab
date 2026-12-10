"""Frameless, translucent, always-on-top desktop widget."""

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QMouseEvent,
    QMoveEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QScreen,
)
from PySide6.QtWidgets import QHBoxLayout, QLayout, QMenu, QToolButton, QWidget

from app.core.constants import (
    BACKGROUND_OPACITY,
    CONTENT_MARGINS,
    CORNER_RADIUS,
    MENU_BUTTON_SPACING,
    MENU_BUTTON_STYLE,
    MIN_REACHABLE,
    POSITION_SAVE_DELAY_MS,
    SCREEN_MARGIN,
    WIDGET_WIDTH,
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
    position_changed = Signal(QPoint)  # emitted once the widget has stopped moving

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
        # macOS hides tool windows whenever the app is not frontmost; a floating widget must
        # stay visible while the user works in other apps. (No effect on other platforms.)
        self.setAttribute(Qt.WidgetAttribute.WA_MacAlwaysShowToolWindow)
        self._backdrop_alpha = 0
        self.set_background_opacity(BACKGROUND_OPACITY)

        self._position_timer = QTimer(self, singleShot=True, interval=POSITION_SAVE_DELAY_MS)
        self._position_timer.timeout.connect(lambda: self.position_changed.emit(self.pos()))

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
        self._width = WIDGET_WIDTH
        self._apply_width()

        self._watch_screens()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        old = event.oldSize()
        if self.isVisible() and old.isValid():
            target = anchored_geometry(QRect(self.pos(), old), event.size(), self.screen().availableGeometry())
            self.move(target.topLeft())

    def moveEvent(self, event: QMoveEvent) -> None:
        super().moveEvent(event)
        if self.isVisible():
            self._position_timer.start()  # debounce: a drag produces many move events

    def set_menu(self, menu: QMenu) -> None:
        """Menu shown by the top-right button."""
        self.menu_button.setMenu(menu)

    # --- appearance and behaviour switches ----------------------------------

    def set_background_opacity(self, percent: int) -> None:
        # Alpha >= 1: fully transparent pixels of a layered window ignore the mouse on Windows,
        # which would make a 0 % backdrop impossible to drag.
        self._backdrop_alpha = max(1, round(255 * percent / 100))
        self.update()

    def set_width(self, width: int) -> None:
        """Fixed total width in logical px; the text column gets what margins and ⚙ leave."""
        self._width = width
        self._apply_width()

    def _apply_width(self) -> None:
        left, _, right, _ = CONTENT_MARGINS
        button = self.menu_button.sizeHint().width() + MENU_BUTTON_SPACING if self.menu_button.isVisibleTo(self) else 0
        self.view.set_text_width(self._width - left - right - button)

    def set_always_on_top(self, on: bool) -> None:
        self._set_window_flag(Qt.WindowType.WindowStaysOnTopHint, on)

    def set_click_through(self, on: bool) -> None:
        """Mouse events pass to the windows below. The ⚙ button is hidden since it can't be clicked;
        the tray menu and the global hotkey turn the mode off again."""
        self.menu_button.setVisible(not on)
        self._apply_width()  # same total width with or without the ⚙ button
        self._set_window_flag(Qt.WindowType.WindowTransparentForInput, on)

    def is_click_through(self) -> bool:
        return bool(self.windowFlags() & Qt.WindowType.WindowTransparentForInput)

    def _set_window_flag(self, flag: Qt.WindowType, on: bool) -> None:
        if bool(self.windowFlags() & flag) == on:
            return
        # Changing flags re-creates the native window and hides it; restore position and visibility.
        pos, visible = self.pos(), self.isVisible()
        self.setWindowFlag(flag, on)
        self.move(pos)
        if visible:
            self.show()

    # --- painting -----------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, self._backdrop_alpha))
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
