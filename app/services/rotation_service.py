"""Chooses which word to show next and when.

Selection: random among unlearned words, excluding the most recently shown ones
(history is persisted, so this also holds across restarts). Timing: a QTimer, never a
blocking sleep; the service emits `vocabulary_changed` and the UI just displays it.
"""

import logging
import random
import sqlite3

from PySide6.QtCore import QObject, QTimer, Signal

from app.models.vocabulary import Vocabulary
from app.repositories.history_repository import HistoryRepository
from app.repositories.vocabulary_repository import VocabularyRepository

log = logging.getLogger(__name__)


class RotationService(QObject):
    vocabulary_changed = Signal(object)  # Vocabulary, or None when there is nothing to show

    def __init__(
        self,
        vocabulary: VocabularyRepository,
        history: HistoryRepository,
        interval_ms: int,
        recent_window: int,
        rng: random.Random | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._vocabulary = vocabulary
        self._history = history
        self._recent_window = recent_window
        self._topic: str | None = None
        self._cefr: str | None = None
        self._rng = rng or random.Random()
        self._current: Vocabulary | None = None
        self._timer = QTimer(self)
        self._timer.setInterval(interval_ms)
        self._timer.timeout.connect(self.next)

    @property
    def current(self) -> Vocabulary | None:
        return self._current

    @property
    def interval_ms(self) -> int:
        return self._timer.interval()

    @property
    def topic(self) -> str | None:
        return self._topic

    def set_topic(self, topic: str | None) -> None:
        """Restrict rotation to one topic (None = all). Takes effect from the next word."""
        self._topic = topic

    def set_cefr(self, cefr: str | None) -> None:
        """Restrict rotation to one CEFR level, or UNRANKED (None = all). Takes effect from the next word."""
        self._cefr = cefr

    def set_interval(self, interval_ms: int) -> None:
        self._timer.setInterval(interval_ms)  # an active timer restarts with the new interval

    def start(self) -> None:
        """Show a word now and keep rotating."""
        self.next()

    def stop(self) -> None:
        self._timer.stop()

    def next(self) -> None:
        """Advance now (timer tick or manual) and restart the countdown."""
        try:
            self._current = self.pick_next()
        except sqlite3.Error:
            log.exception("Could not pick the next word; keeping the current one.")
        else:
            self.vocabulary_changed.emit(self._current)
        self._timer.start()

    def pick_next(self) -> Vocabulary | None:
        """Choose and record the next word. None if no unlearned words exist (in the topic)."""
        ids = self._vocabulary.ids(topic=self._topic, learned=False, cefr=self._cefr)
        if not ids:
            return None
        # Never more than len-1, so with few words there is always a candidate.
        recent = set(self._history.recent_ids(min(self._recent_window, len(ids) - 1)))
        candidates = [i for i in ids if i not in recent] or ids
        chosen = self._rng.choice(candidates)
        self._history.record(chosen)
        return self._vocabulary.get(chosen)
