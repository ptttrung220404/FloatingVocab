from PySide6.QtCore import QCoreApplication, QElapsedTimer
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QApplication

from app.core.constants import EMPTY_TEXT
from app.models.vocabulary import Vocabulary
from app.ui.widgets.vocabulary_view import VocabularyView, wrap_text

qapp = QApplication.instance() or QApplication([])
FONT = QFont("Segoe UI", 13)
LONG = "sự trì hoãn; thói quen chần chừ, để việc cần làm hôm nay sang ngày mai dù biết hậu quả " * 3


def wait_until(predicate, timeout_ms=3000):
    timer = QElapsedTimer()
    timer.start()
    while not predicate() and timer.elapsed() < timeout_ms:
        QCoreApplication.processEvents()
    return predicate()


def test_short_text_is_one_line():
    assert wrap_text("  xin chào  ", FONT, 300, 3) == ["xin chào"]


def test_empty_text_has_no_lines():
    assert wrap_text("   ", FONT, 300, 3) == []


def test_long_text_wraps_within_width_and_is_elided_at_max_lines():
    lines = wrap_text(LONG, FONT, 300, 3)
    fm = QFontMetrics(FONT)
    assert len(lines) == 3
    assert all(fm.horizontalAdvance(line) <= 300 for line in lines)
    assert lines[-1].endswith("…")
    assert "".join(lines[:2]).replace(" ", "") in LONG.replace(" ", "")  # Vietnamese kept intact


def test_explicit_newlines_break_lines():
    assert wrap_text("một\nhai", FONT, 300, 3) == ["một", "hai"]


def test_non_bmp_characters_do_not_corrupt_slicing():
    assert wrap_text("🙂 vui vẻ", FONT, 300, 3) == ["🙂 vui vẻ"]


def test_view_swaps_after_fade_out_and_latest_request_wins():
    view = VocabularyView()
    view.set_vocabulary(Vocabulary("first", "thứ nhất"))
    assert wait_until(lambda: view._alpha == 1.0)

    view.set_vocabulary(Vocabulary("second", "thứ hai"))
    view.set_vocabulary(Vocabulary("third", "thứ ba"))  # pressed "next" twice quickly
    assert view._word_lines == ["first"]  # old text stays while fading out
    assert wait_until(lambda: view._word_lines == ["third"] and view._alpha == 1.0)


def test_view_empty_state():
    view = VocabularyView()
    view.set_vocabulary(None)
    assert view._word_lines == []
    assert view._meaning_lines == [EMPTY_TEXT]


def test_confusion_icon_sits_after_word_and_before_speaker():
    view = VocabularyView()
    view.set_text_width(400)
    view.set_speaker_visible(True)
    view.set_confusion_lookup(lambda word: ["apartment"] if word == "appointment" else [])
    view.set_vocabulary(Vocabulary("appointment", "cuộc hẹn"))  # no IPA: speaker shares the word line
    assert wait_until(lambda: view._alpha == 1.0)
    badge, speaker = view.confusion_rect(), view.speaker_rect()
    assert badge is not None and speaker.left() > badge.right()
    assert view._icon_at(badge.center()) == "confusion"
    clicked = []
    view.confusion_requested.connect(clicked.append)
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    press = QMouseEvent(QMouseEvent.Type.MouseButtonPress, badge.center(), view.mapToGlobal(badge.center()),
                        Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    view.mousePressEvent(press)
    assert clicked == ["appointment"]
    view.set_vocabulary(Vocabulary("cat", "con mèo"))
    assert wait_until(lambda: view.shown is not None and view.shown.word == "cat")
    assert view.confusion_rect() is None
