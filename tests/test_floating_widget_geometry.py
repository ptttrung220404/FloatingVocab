from PySide6.QtCore import QPoint, QRect, QSize

from app.ui.widgets.floating_widget import anchored_geometry, default_position, is_reachable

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


def test_anchored_growth_bottom_right_grows_up_and_left():
    old = QRect(1600, 950, 200, 60)
    new = anchored_geometry(old, QSize(300, 100), SCREEN)
    assert (new.right(), new.bottom()) == (old.right(), old.bottom())


def test_anchored_growth_top_left_grows_down_and_right():
    old = QRect(50, 50, 200, 60)
    new = anchored_geometry(old, QSize(300, 100), SCREEN)
    assert new.topLeft() == old.topLeft()


def test_anchored_growth_is_clamped_on_screen():
    old = QRect(-100, 10, 200, 60)  # partly off the left edge
    new = anchored_geometry(old, QSize(300, 100), SCREEN)
    assert SCREEN.contains(new)
