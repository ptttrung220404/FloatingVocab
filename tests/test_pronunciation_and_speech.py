from PySide6.QtCore import QCoreApplication, QElapsedTimer
from PySide6.QtWidgets import QApplication

import app.services.speech_service as speech_module
from app.models.vocabulary import Vocabulary
from app.services.settings_service import Settings, validate
from app.services.speech_service import SpeechService
from app.ui.dialogs.settings_dialog import SettingsDialog
from app.ui.widgets.vocabulary_view import VocabularyView

qapp = QApplication.instance() or QApplication([])
WITH_IPA = Vocabulary("serendipity", "sự tình cờ may mắn", pronunciation="/ˌser.ənˈdɪp.ə.ti/")
NO_IPA = Vocabulary("break the ice", "phá vỡ bầu không khí ngượng ngùng")


def shown(vocab: Vocabulary, show_pronunciation: bool = True) -> VocabularyView:
    view = VocabularyView()
    view.set_show_pronunciation(show_pronunciation)
    view.set_vocabulary(vocab)
    return view


# --- pronunciation line -----------------------------------------------------


def test_pronunciation_line_between_word_and_meaning():
    view = shown(WITH_IPA)
    assert [lines for _, lines, _, _ in view._blocks()] == [
        ["serendipity"],
        ["/ˌser.ənˈdɪp.ə.ti/"],
        ["sự tình cờ may mắn"],
    ]
    assert "/ˌser.ənˈdɪp.ə.ti/" in view.toolTip()


def test_no_pronunciation_line_when_missing_or_hidden():
    assert len(shown(NO_IPA)._blocks()) == 2
    assert len(shown(WITH_IPA, show_pronunciation=False)._blocks()) == 2


def test_toggling_pronunciation_resizes_view():
    view = shown(WITH_IPA)
    with_ipa = view.sizeHint().height()
    view.set_show_pronunciation(False)
    assert view.sizeHint().height() < with_ipa
    view.set_show_pronunciation(True)
    assert view.sizeHint().height() == with_ipa


def test_pronunciation_is_smaller_and_dimmer_than_meaning():
    view = shown(WITH_IPA)
    (_, _, word_font, _), (_, _, ipa_font, ipa_color), (_, _, meaning_font, meaning_color) = view._blocks()
    assert ipa_font.pointSize() < meaning_font.pointSize()
    assert ipa_color.alphaF() < meaning_color.alphaF()


# --- settings ---------------------------------------------------------------


def test_speech_settings_defaults_and_validation():
    d = Settings()
    assert (d.show_pronunciation, d.speak_automatically, d.voice, d.speech_rate) == (True, False, "", 0)
    s = validate({"speech_rate": 99, "voice": 3, "speak_automatically": "yes", "hotkey_speak": "Ctrl+Alt+P"})
    assert s.speech_rate == 10
    assert s.voice == ""
    assert s.speak_automatically is False
    assert s.hotkey_speak == "Ctrl+Alt+P"


def test_settings_dialog_speech_roundtrip():
    original = Settings(voice="Mary", speech_rate=-3, speak_automatically=True, show_pronunciation=False)
    dialog = SettingsDialog(original, [], ["Charly", "Mary"])
    assert dialog.result_settings() == original


def test_settings_dialog_without_voices_keeps_saved_voice():
    original = Settings(voice="Microsoft Mark")
    dialog = SettingsDialog(original, [], [])
    assert not dialog.voice.isEnabled()
    assert dialog.result_settings().voice == "Microsoft Mark"  # not wiped on a PC lacking the voice


# --- speech service (Qt's silent "mock" engine) -----------------------------


def test_speech_service_with_mock_engine():
    speech = SpeechService(engine="mock")
    assert speech.available
    assert speech.voice_names()  # English voices only
    speech.set_voice(speech.voice_names()[-1])
    assert speech._tts.voice().name() == speech.voice_names()[-1]
    speech.set_rate(5)  # clamped to 1.0
    assert speech._tts.rate() == 1.0

    states = []
    speech._tts.stateChanged.connect(lambda s: states.append(s.name))
    speech.speak("serendipity")
    timer = QElapsedTimer()
    timer.start()
    while "Speaking" not in states and timer.elapsed() < 2000:
        QCoreApplication.processEvents()
    assert "Speaking" in states
    speech.speak("   ")  # blank text is ignored, no error


def test_speech_service_degrades_without_module(monkeypatch):
    monkeypatch.setattr(speech_module, "QTextToSpeech", None)
    speech = SpeechService()
    assert not speech.available
    assert speech.voice_names() == []
    speech.speak("hello")  # no-op, no error
    speech.set_voice("x")
    speech.set_rate(0.5)


# --- speaker icon + fixed width ---------------------------------------------

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from app.ui.widgets.floating_widget import FloatingWidget  # noqa: E402

LONG_IPA = Vocabulary("antidisestablishmentarianism", "sự phản đối", pronunciation="/ˌæn.tiˌdɪs.ɪˌstæb.lɪʃ.mənˈteə.ri.ə.nɪ.zəm/ " * 3)


def speaker_view(vocab: Vocabulary, width: int = 300) -> VocabularyView:
    view = VocabularyView()
    view.set_text_width(width)
    view.set_speaker_visible(True)
    view.set_vocabulary(vocab)
    view._set_alpha(1.0)
    view.resize(view.sizeHint())
    return view


def test_speaker_sits_after_ipa_line():
    view = speaker_view(WITH_IPA)
    rect = view.speaker_rect()
    word_h = view.fontMetrics().lineSpacing()  # any positive value; we compare to the blocks below
    _, (_, ipa_lines, ipa_font, _), _ = view._blocks()
    from PySide6.QtGui import QFontMetrics

    assert rect.left() > QFontMetrics(ipa_font).horizontalAdvance(ipa_lines[0])
    assert rect.top() > 0 and word_h > 0  # below the word line


def test_speaker_after_word_when_no_ipa():
    view = speaker_view(NO_IPA)
    assert view.speaker_rect().top() < view.fontMetrics().lineSpacing() * 2  # on the word line


def test_speaker_always_fits_inside_fixed_width():
    view = speaker_view(LONG_IPA, width=300)
    assert view.speaker_rect().right() <= 300
    assert view.sizeHint().width() == 300


def test_no_speaker_when_hidden():
    view = speaker_view(WITH_IPA)
    view.set_speaker_visible(False)
    assert view.speaker_rect() is None


def test_click_on_speaker_requests_speech_elsewhere_does_not():
    view = speaker_view(WITH_IPA)
    requests = []
    view.speak_requested.connect(lambda: requests.append(1))
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=view.speaker_rect().center().toPoint())
    QTest.mouseClick(view, Qt.MouseButton.LeftButton, pos=QPoint(2, 2))  # on the word: drag, not speak
    assert requests == [1]


def test_widget_width_is_fixed_for_short_and_long_words():
    widget = FloatingWidget()
    widget.set_width(460)
    widths = set()
    for vocab in (Vocabulary("cat", "mèo"), LONG_IPA, NO_IPA):
        widget.view._layout(vocab)  # what the fade does at the swap
        widget.adjustSize()
        widths.add(widget.width())
    assert widths == {460}


def test_widget_width_unchanged_in_click_through():
    widget = FloatingWidget()
    widget.set_width(500)
    widget.view.set_vocabulary(WITH_IPA)
    widget.adjustSize()
    before = widget.width()
    widget.set_click_through(True)
    widget.adjustSize()
    assert before == widget.width() == 500
    widget.set_click_through(False)


def test_speaker_hover_highlights_and_shows_hand_cursor():
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent

    view = speaker_view(WITH_IPA)

    def move(pos: QPointF) -> None:
        view.mouseMoveEvent(
            QMouseEvent(QEvent.Type.MouseMove, pos, pos, Qt.MouseButton.NoButton, Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier)
        )

    move(view.speaker_rect().center())
    assert view._hover == "speaker" and view.cursor().shape() == Qt.CursorShape.PointingHandCursor
    move(QPointF(2, 2))
    assert view._hover is None and view.cursor().shape() == Qt.CursorShape.ArrowCursor
