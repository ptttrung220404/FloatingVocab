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
    assert [lines for lines, _, _ in view._blocks()] == [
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
    (_, word_font, _), (_, ipa_font, ipa_color), (_, meaning_font, meaning_color) = view._blocks()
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
