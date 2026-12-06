from PySide6.QtCore import QPoint, QRect, QSize

from app.ui.widgets.floating_widget import default_position, is_reachable

SCREEN = QRect(0, 0, 1920, 1040)  # 1080p minus a 40px taskbar
SECOND = QRect(1920, 0, 2560, 1400)  # monitor to the right


def test_default_position_is_bottom_right_inside_available_area():
    pos = default_position(SCREEN, QSize(200, 60), margin=24)
    assert pos == QPoint(1920 - 200 - 24, 1040 - 60 - 24)


def test_default_position_respects_screen_offset():
    pos = default_position(SECOND, QSize(200, 60), margin=0)
    assert pos == QPoint(1920 + 2560 - 200, 1400 - 60)


def test_reachable_on_any_screen():
    assert is_reachable(QRect(100, 100, 200, 60), [SCREEN])
    assert is_reachable(QRect(3000, 500, 200, 60), [SCREEN, SECOND])


def test_unreachable_when_screen_gone_or_mostly_offscreen():
    assert not is_reachable(QRect(3000, 500, 200, 60), [SCREEN])  # second monitor unplugged
    assert not is_reachable(QRect(1900, 100, 200, 60), [SCREEN])  # only 20px visible
