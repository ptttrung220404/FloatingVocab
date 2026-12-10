import random

import pytest
from PySide6.QtCore import QCoreApplication, QElapsedTimer
from PySide6.QtWidgets import QApplication

from app.database.connection import connect
from app.models.vocabulary import Vocabulary
from app.repositories.history_repository import HistoryRepository
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.rotation_service import RotationService

qapp = QApplication.instance() or QApplication([])


@pytest.fixture
def conn():
    c, _ = connect(":memory:")
    yield c
    c.close()


def make(conn, words, window=3, interval_ms=60_000, keep=1000, seed=1):
    repo = VocabularyRepository(conn)
    for i in range(words):
        repo.add(Vocabulary(f"w{i}", f"nghĩa {i}"))
    history = HistoryRepository(conn, keep=keep)
    return RotationService(repo, history, interval_ms, window, rng=random.Random(seed)), repo, history


def test_empty_database_gives_none(conn):
    rotation, _, _ = make(conn, 0)
    assert rotation.pick_next() is None


def test_single_word_is_repeated(conn):
    rotation, _, _ = make(conn, 1)
    assert [rotation.pick_next().word for _ in range(3)] == ["w0", "w0", "w0"]


def test_two_words_alternate(conn):
    rotation, _, _ = make(conn, 2, window=20)
    words = [rotation.pick_next().word for _ in range(6)]
    assert all(a != b for a, b in zip(words, words[1:]))


@pytest.mark.parametrize("seed", range(5))
def test_no_repeat_within_recent_window(conn, seed):
    window = 4
    rotation, _, _ = make(conn, 10, window=window, seed=seed)
    shown = [rotation.pick_next().id for _ in range(200)]
    for i in range(window, len(shown)):
        assert shown[i] not in shown[i - window : i]


def test_every_word_eventually_shown(conn):
    rotation, _, _ = make(conn, 10, window=4)
    assert {rotation.pick_next().word for _ in range(200)} == {f"w{i}" for i in range(10)}


def test_learned_words_are_skipped_and_all_learned_gives_none(conn):
    rotation, repo, _ = make(conn, 3)
    for vid in (1, 2):
        repo.set_learned(vid, True)
    assert {rotation.pick_next().id for _ in range(10)} == {3}
    repo.set_learned(3, True)
    assert rotation.pick_next() is None


def test_history_recorded_and_pruned(conn):
    rotation, _, history = make(conn, 5, keep=10)
    for _ in range(25):
        rotation.pick_next()
    assert conn.execute("SELECT COUNT(*) FROM display_history").fetchone()[0] == 10
    assert len(history.recent_ids(3)) == 3


def test_history_survives_restart(tmp_path):
    db = tmp_path / "v.db"
    c, _ = connect(db)
    rotation, _, _ = make(c, 3, window=2)
    last_two = {rotation.pick_next().id for _ in range(2)}
    c.close()

    c, _ = connect(db)
    restarted = RotationService(VocabularyRepository(c), HistoryRepository(c, keep=1000), 60_000, 2)
    assert restarted.pick_next().id not in last_two  # 3 words, last 2 excluded -> the third
    c.close()


def test_deleted_word_disappears_from_rotation(conn):
    rotation, repo, _ = make(conn, 2)
    repo.delete(1)
    assert {rotation.pick_next().id for _ in range(5)} == {2}


def test_next_emits_and_timer_rotates_at_interval(conn):
    rotation, _, _ = make(conn, 5, interval_ms=60)
    received = []
    rotation.vocabulary_changed.connect(received.append)

    timer = QElapsedTimer()
    rotation.start()  # emits immediately
    assert len(received) == 1
    timer.start()
    while len(received) < 4 and timer.elapsed() < 3000:
        QCoreApplication.processEvents()
    elapsed = timer.elapsed()
    rotation.stop()

    assert len(received) == 4
    assert elapsed >= 3 * 60 * 0.8  # three ticks cannot arrive faster than the interval
    assert all(isinstance(v, Vocabulary) for v in received)


def test_manual_next_restarts_countdown_and_interval_is_configurable(conn):
    rotation, _, _ = make(conn, 3, interval_ms=60_000)
    rotation.start()
    rotation.set_interval(5000)
    assert rotation.interval_ms == 5000
    rotation.next()
    assert rotation._timer.isActive() and rotation._timer.remainingTime() > 4000
    rotation.stop()


def test_empty_database_emits_none(conn):
    rotation, _, _ = make(conn, 0)
    received = []
    rotation.vocabulary_changed.connect(received.append)
    rotation.next()
    rotation.stop()
    assert received == [None] and rotation.current is None


def test_topic_filter_limits_rotation(conn):
    repo = VocabularyRepository(conn)
    repo.add(Vocabulary("deadline", "hạn chót", topics=["Work"]))
    repo.add(Vocabulary("luggage", "hành lý", topics=["Travel"]))
    repo.add(Vocabulary("commute", "đi làm", topics=["Work", "Travel"]))
    rotation = RotationService(repo, HistoryRepository(conn, keep=1000), 60_000, 5, rng=random.Random(3))

    rotation.set_topic("Work")
    assert {rotation.pick_next().word for _ in range(20)} == {"deadline", "commute"}
    rotation.set_topic("Travel")
    assert {rotation.pick_next().word for _ in range(20)} == {"luggage", "commute"}
    rotation.set_topic("Nonexistent")
    assert rotation.pick_next() is None
    rotation.set_topic(None)
    assert {rotation.pick_next().word for _ in range(30)} == {"deadline", "luggage", "commute"}


def test_rotation_filters_by_cefr_level_and_unranked():
    from app.core.constants import UNRANKED
    from app.database.connection import connect
    from app.models.vocabulary import Vocabulary
    from app.repositories.history_repository import HistoryRepository
    from app.repositories.vocabulary_repository import VocabularyRepository
    from app.services.rotation_service import RotationService

    conn, _ = connect(":memory:")
    repo = VocabularyRepository(conn)
    repo.add_many([Vocabulary("meet", "gặp", cefr="A1"), Vocabulary("amenity", "tiện nghi"),
                   Vocabulary("anticipate", "dự đoán", cefr="B2", topics=["Work"])])
    rotation = RotationService(repo, HistoryRepository(conn, keep=100), 1000, 0)
    rotation.set_cefr("A1")
    assert rotation.pick_next().word == "meet"
    rotation.set_cefr(UNRANKED)
    assert rotation.pick_next().word == "amenity"
    rotation.set_topic("Work")
    assert rotation.pick_next() is None  # filters combine: Work has no unranked word
    rotation.set_cefr("B2")
    assert rotation.pick_next().word == "anticipate"
