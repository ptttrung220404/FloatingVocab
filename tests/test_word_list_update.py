"""Releasing new words: merging a newer bundled word list into a user's database."""

import sqlite3

import pytest

from app.database.connection import connect, get_meta, install_starter, set_meta
from app.models.vocabulary import Vocabulary
from app.repositories.history_repository import HistoryRepository
from app.repositories.study_repository import StudyGroup, StudyRepository
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.word_list_service import VERSION_KEY, update_from_starter


def v(uid, word, meaning, topics=("Work",), **kw):
    return Vocabulary(word, meaning, topics=list(topics), uid=uid, **kw)


def make_pack(path, version, entries, groups=("deadline / dateline",)):
    """A release word list, as tools/import_toeic.py writes it."""
    conn, _ = connect(path)
    VocabularyRepository(conn).add_many(entries)
    StudyRepository(conn).replace_all(StudyGroup("sound", t, "detail") for t in groups)
    set_meta(conn, VERSION_KEY, version)
    conn.close()
    return path


V1 = [
    v("w:deadline:1", "deadline", "hạn chót"),
    v("w:colleague:1", "colleague", "đồng nghiệp"),
    v("w:typo:1", "recieve", "nhận"),  # a bad entry, removed in v2
]
V2 = [
    v("w:deadline:1", "deadline", "hạn chót, thời hạn cuối", pronunciation="/ˈded.laɪn/"),  # corrected
    v("w:colleague:1", "colleague", "đồng nghiệp"),  # unchanged
    v("w:receive:1", "receive", "nhận", topics=("Daily life",)),  # new
]


@pytest.fixture
def installed(tmp_path):
    """A friend's install from the v1 release, with some progress."""
    starter = make_pack(tmp_path / "v1.db", "2026-12-01T10:00:00", V1)
    user_db = tmp_path / "user" / "dictionary.db"
    install_starter(user_db, starter)
    conn, _ = connect(user_db)
    repo = VocabularyRepository(conn)
    ids = {x.uid: x.id for x in repo.list_all()}
    repo.set_learned(ids["w:deadline:1"], True)
    HistoryRepository(conn, keep=100).record(ids["w:deadline:1"])
    repo.add(Vocabulary("my own word", "từ của tôi"))  # added by the friend: uid None
    yield conn, tmp_path, ids
    conn.close()


def by_word(conn):
    return {x.word: x for x in VocabularyRepository(conn).list_all()}


def test_new_release_adds_updates_removes_and_keeps_progress(installed):
    conn, tmp, ids = installed
    pack = make_pack(tmp / "v2.db", "2026-12-20T10:00:00", V2, groups=("affect / effect",))
    result = update_from_starter(conn, pack, tmp / "backup.db")

    assert (result.added, result.updated, result.removed, result.skipped) == (1, 1, 1, 0)
    words = by_word(conn)
    deadline = words["deadline"]
    assert deadline.meaning == "hạn chót, thời hạn cuối" and deadline.pronunciation == "/ˈded.laɪn/"
    assert deadline.id == ids["w:deadline:1"]  # same row ...
    assert deadline.is_learned  # ... learned mark kept
    assert conn.execute("SELECT COUNT(*) FROM display_history WHERE vocabulary_id = ?", (deadline.id,)).fetchone()[0] == 1
    assert words["receive"].topics == ["Daily life"] and not words["receive"].is_learned
    assert "recieve" not in words  # removed from the list -> removed for the friend
    assert words["my own word"].uid is None  # friend's own word untouched
    assert [g.title for g in StudyRepository(conn).search()] == ["affect / effect"]
    assert get_meta(conn, VERSION_KEY) == "2026-12-20T10:00:00"
    assert VocabularyRepository(conn).topics() == ["Daily life", "Work"]  # no orphan topics


def test_backup_holds_the_state_before_the_update(installed):
    conn, tmp, _ = installed
    update_from_starter(conn, make_pack(tmp / "v2.db", "2026-12-20T10:00:00", V2), tmp / "backup.db")
    backup = sqlite3.connect(tmp / "backup.db")
    assert {w for (w,) in backup.execute("SELECT word FROM vocabulary")} == {"deadline", "colleague", "recieve", "my own word"}
    backup.close()


def test_same_or_older_release_does_nothing(installed):
    conn, tmp, _ = installed
    same = make_pack(tmp / "same.db", "2026-12-01T10:00:00", V2)
    older = make_pack(tmp / "older.db", "2026-11-01T10:00:00", V2)
    assert update_from_starter(conn, same, tmp / "b1.db") is None
    assert update_from_starter(conn, older, tmp / "b2.db") is None
    assert "recieve" in by_word(conn)
    assert not (tmp / "b1.db").exists()  # no backup when nothing happens


def test_update_runs_once(installed):
    conn, tmp, _ = installed
    pack = make_pack(tmp / "v2.db", "2026-12-20T10:00:00", V2)
    assert update_from_starter(conn, pack, tmp / "b.db")
    assert update_from_starter(conn, pack, tmp / "b.db") is None


def test_install_from_before_uids_is_matched_by_word_and_meaning(tmp_path):
    """The friend's first install predates uids: entries are adopted, progress kept, no duplicates."""
    conn, _ = connect(tmp_path / "old.db")
    repo = VocabularyRepository(conn)
    repo.add(Vocabulary("deadline", "hạn chót", topics=["Work"]))
    repo.add(Vocabulary("colleague", "đồng nghiệp", topics=["Work"]))
    repo.set_learned(repo.list_all()[1].id, True)
    pack = make_pack(tmp_path / "v2.db", "2026-12-20T10:00:00", V2)

    result = update_from_starter(conn, pack, tmp_path / "b.db")
    words = by_word(conn)
    assert words["colleague"].uid == "w:colleague:1" and words["colleague"].is_learned
    assert result.added == 2  # "deadline" changed meaning in the same release: not matchable, re-added
    rows = sorted((x.word, x.meaning, x.uid) for x in VocabularyRepository(conn).list_all())
    assert rows == [  # old "deadline" stays (no uid: treated as the user's own), corrected one added
        ("colleague", "đồng nghiệp", "w:colleague:1"),
        ("deadline", "hạn chót", None),
        ("deadline", "hạn chót, thời hạn cuối", "w:deadline:1"),
        ("receive", "nhận", "w:receive:1"),
    ]
    conn.close()


def test_missing_or_incompatible_bundle_is_ignored(installed):
    conn, tmp, _ = installed
    assert update_from_starter(conn, tmp / "absent.db", tmp / "b.db") is None
    bad = make_pack(tmp / "bad.db", "2027-01-01T00:00:00", V2)
    c = sqlite3.connect(bad)
    c.execute("PRAGMA user_version = 99")
    c.close()
    assert update_from_starter(conn, bad, tmp / "b.db") is None


def test_bundle_is_opened_read_only(installed):
    conn, tmp, _ = installed
    pack = make_pack(tmp / "v2.db", "2026-12-20T10:00:00", V2)
    before = pack.read_bytes()
    update_from_starter(conn, pack, tmp / "b.db")
    assert pack.read_bytes() == before


def test_adopting_uids_alone_is_not_reported_as_updates(tmp_path):
    conn, _ = connect(tmp_path / "old.db")
    VocabularyRepository(conn).add_many([Vocabulary(x.word, x.meaning, topics=x.topics) for x in V1])
    result = update_from_starter(conn, make_pack(tmp_path / "v1.db", "2026-12-01T10:00:00", V1), tmp_path / "b.db")
    assert (result.added, result.updated, result.removed) == (0, 0, 0)
    assert all(x.uid for x in VocabularyRepository(conn).list_all())
    conn.close()


def test_summary_only_reports_real_changes(installed):
    conn, tmp, _ = installed
    same_content = make_pack(tmp / "v1b.db", "2026-12-02T10:00:00", V1)  # rebuilt, nothing changed
    result = update_from_starter(conn, same_content, tmp / "b.db")
    assert result is not None and not result.changed  # version recorded, but no notification
    result = update_from_starter(conn, make_pack(tmp / "v2.db", "2026-12-20T10:00:00", V2), tmp / "b.db")
    assert result.changed and result.summary() == "Word list updated: 1 new, 1 updated, 1 removed."
