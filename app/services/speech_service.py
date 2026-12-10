"""Speaks words aloud with the voices installed in the OS (offline, non-blocking).

QTextToSpeech uses WinRT/SAPI on Windows and AVSpeechSynthesizer on macOS, so no audio
files or internet are needed.
If the module or an English voice is missing, the app keeps working without speech.
"""

import logging

from PySide6.QtCore import QLocale, QObject

from app.core.constants import SPEECH_LANGUAGE

log = logging.getLogger(__name__)

try:
    from PySide6.QtTextToSpeech import QTextToSpeech, QVoice
except ImportError:  # PySide6-Addons not installed
    QTextToSpeech = None  # type: ignore[assignment,misc]


class SpeechService(QObject):
    def __init__(self, engine: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tts = None
        if QTextToSpeech is None:
            log.warning("Speech unavailable: PySide6.QtTextToSpeech is not installed.")
            return
        tts = QTextToSpeech(engine, self) if engine else QTextToSpeech(self)
        if tts.state() == QTextToSpeech.State.Error:
            log.warning("Speech unavailable: %s", tts.errorString())
            return
        tts.setLocale(QLocale(SPEECH_LANGUAGE))
        if not self._english_voices(tts):
            log.warning("Speech unavailable: no English voice installed in the system speech settings.")
            return
        tts.errorOccurred.connect(lambda reason, message: log.warning("Speech error (%s): %s", reason, message))
        self._tts = tts

    @property
    def available(self) -> bool:
        return self._tts is not None

    def voice_names(self) -> list[str]:
        return [v.name() for v in self._english_voices(self._tts)] if self._tts else []

    def set_voice(self, name: str) -> None:
        """Select an installed English voice by name; empty or unknown keeps the engine default."""
        if not self._tts:
            return
        for voice in self._english_voices(self._tts):
            if voice.name() == name:
                self._tts.setVoice(voice)
                return

    def set_rate(self, rate: float) -> None:
        """-1.0 (slow) … 0 (normal) … 1.0 (fast)."""
        if self._tts:
            self._tts.setRate(max(-1.0, min(1.0, rate)))

    def speak(self, text: str) -> None:
        """Say text now, interrupting anything still being spoken."""
        if not self._tts or not text.strip():
            return
        self._tts.stop()
        self._tts.say(text)

    @staticmethod
    def _english_voices(tts: "QTextToSpeech") -> list["QVoice"]:
        return [v for v in tts.availableVoices() if v.locale().language() == QLocale.Language.English]
