from dataclasses import replace

import pytest

from app.database.connection import SCHEMA_VERSION, connect
from app.models.vocabulary import Vocabulary
from app.repositories.vocabulary_repository import VocabularyRepository
from app.services.vocabulary_service import VocabularyError, VocabularyService


@pytest.fixture
def conn():
    c, created = connect(":memory:")
    assert created
    yield c
    c.close()


@pytest.fixture
def service(conn):
    return VocabularyService(VocabularyRepository(conn))


def write_csv(tmp_path, text, encoding="utf-8"):
    path = tmp_path / "words.csv"
    path.write_text(text, encoding=encoding)
    return path


# --- database ---------------------------------------------------------------


def test_schema_created_once_and_reopen_keeps_data(tmp_path):
    db = tmp_path / "v.db"
    c, _ = connect(db)
    VocabularyService(VocabularyRepository(c)).add(Vocabulary("cat", "con mèo"))
    c.close()
    c, created = connect(db)
    assert not created
    assert c.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
    assert VocabularyRepository(c).count() == 1
    c.close()


def test_newer_schema_is_refused(tmp_path):
    db = tmp_path / "v.db"
    c, _ = connect(db)
    c.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    c.close()
    with pytest.raises(RuntimeError):
        connect(db)


# --- CRUD -------------------------------------------------------------------


def test_empty_database(service):
    assert service.list_vocabulary() == []
    assert service.count() == 0
    assert service.topics() == []


def test_add_trims_and_returns_id(service):
    v = service.add(Vocabulary("  cat ", " con mèo ", topics=["  "], example=""))
    assert v.id is not None
    assert service.get(v.id) == Vocabulary("cat", "con mèo", id=v.id)  # blank optionals -> None


@pytest.mark.parametrize("word, meaning", [("", "x"), ("x", "   "), (None, "x")])
def test_add_rejects_missing_word_or_meaning(service, word, meaning):
    with pytest.raises(VocabularyError):
        service.add(Vocabulary(word, meaning))


def test_duplicate_is_case_insensitive_on_word(service):
    service.add(Vocabulary("Cat", "con mèo"))
    with pytest.raises(VocabularyError, match="already exists"):
        service.add(Vocabulary("cat", "con mèo"))
    service.add(Vocabulary("cat", "người hay đi đêm"))  # same word, other meaning is fine


def test_update(service):
    v = service.add(Vocabulary("cat", "con mèo"))
    service.update(Vocabulary("cat", "con mèo nhà", topics=["Animals"], id=v.id))
    assert service.get(v.id).meaning == "con mèo nhà"
    assert service.topics() == ["Animals"]


def test_update_missing_entry_raises(service):
    with pytest.raises(VocabularyError):
        service.update(Vocabulary("cat", "con mèo", id=999))


def test_delete_cascades_history(service, conn):
    v = service.add(Vocabulary("cat", "con mèo"))
    conn.execute("INSERT INTO display_history (vocabulary_id) VALUES (?)", (v.id,))
    service.delete(v.id)
    assert service.get(v.id) is None
    assert conn.execute("SELECT COUNT(*) FROM display_history").fetchone()[0] == 0
    with pytest.raises(VocabularyError):
        service.delete(v.id)


def test_learned_flag_and_filters(service):
    a = service.add(Vocabulary("cat", "con mèo", topics=["Animals"]))
    service.add(Vocabulary("dog", "con chó", topics=["Animals"]))
    service.add(Vocabulary("run", "chạy", topics=["Verbs"]))
    service.set_learned(a.id)
    assert [v.word for v in service.list_vocabulary(learned=False)] == ["dog", "run"]
    assert [v.word for v in service.list_vocabulary(topic="Animals", learned=True)] == ["cat"]
    assert service.topics() == ["Animals", "Verbs"]


# --- CSV import -------------------------------------------------------------


def test_import_with_header_and_excel_bom(service, tmp_path):
    path = write_csv(tmp_path, "Topic,Word,Meaning\nAnimals,cat,con mèo\nAnimals,dog,\"con chó, cẩu\"\n", "utf-8-sig")
    result = service.import_csv(path)
    assert (result.added, result.duplicates, result.errors) == (2, 0, [])
    assert service.list_vocabulary()[1] == Vocabulary("dog", "con chó, cẩu", topics=["Animals"], id=2)


def test_import_semicolon_delimiter_from_vietnamese_excel(service, tmp_path):
    path = write_csv(tmp_path, "word;meaning\ncat;con mèo, mèo nhà\n")
    assert service.import_csv(path).added == 1
    assert service.list_vocabulary()[0].meaning == "con mèo, mèo nhà"


def test_import_without_header_uses_column_order(service, tmp_path):
    path = write_csv(tmp_path, "cat,con mèo,/kæt/\ndog,con chó\n")
    assert service.import_csv(path).added == 2
    assert service.list_vocabulary()[0].pronunciation == "/kæt/"


def test_import_reports_bad_rows_and_duplicates(service, tmp_path):
    service.add(Vocabulary("cat", "con mèo"))
    path = write_csv(tmp_path, "word,meaning\ncat,con mèo\n,thiếu từ\n\nbird\nfish,con cá\nfish,con cá\n")
    result = service.import_csv(path)
    assert result.added == 1
    assert result.duplicates == 2  # cat already in DB + fish repeated in file
    assert result.errors == ["Line 3: word and meaning are required", "Line 5: word and meaning are required"]


def test_reimport_is_idempotent(service, tmp_path):
    path = write_csv(tmp_path, "word,meaning\ncat,con mèo\n")
    service.import_csv(path)
    assert service.import_csv(path).added == 0
    assert service.count() == 1


def test_import_rejects_non_utf8(service, tmp_path):
    path = write_csv(tmp_path, "word,meaning\ncat,con mèo\n", encoding="cp1258")
    with pytest.raises(VocabularyError, match="UTF-8"):
        service.import_csv(path)


def test_import_rejects_empty_file(service, tmp_path):
    with pytest.raises(VocabularyError, match="empty"):
        service.import_csv(write_csv(tmp_path, "  \n"))


def test_rich_fields_round_trip(service):
    v = service.add(Vocabulary("pick up", "đón; lấy", kind="phrasal_verb", cefr="A2", example_vi=" ", occurrences=3))
    got = service.get(v.id)
    assert (got.kind, got.cefr, got.example_vi, got.occurrences) == ("phrasal_verb", "A2", None, 3)
    service.update(replace(got, cefr="B1", notes="pick it up"))
    assert (service.get(v.id).cefr, service.get(v.id).notes) == ("B1", "pick it up")


# --- topics (many-to-many) --------------------------------------------------


def test_word_with_multiple_topics(service):
    v = service.add(Vocabulary("commute", "đi làm hằng ngày", topics=["Work", "Daily life", "work", " "]))
    assert service.get(v.id).topics == ["Daily life", "Work"]  # deduped case-insensitively, sorted
    assert [w.word for w in service.list_vocabulary(topic="Work")] == ["commute"]
    assert [w.word for w in service.list_vocabulary(topic="Daily life")] == ["commute"]
    assert service.topics() == ["Daily life", "Work"]


def test_topics_shared_between_words_and_case_insensitive(service, conn):
    service.add(Vocabulary("deadline", "hạn chót", topics=["Work"]))
    service.add(Vocabulary("colleague", "đồng nghiệp", topics=["WORK"]))
    assert conn.execute("SELECT COUNT(*) FROM topic").fetchone()[0] == 1
    assert len(service.list_vocabulary(topic="work")) == 2


def test_update_replaces_topic_list(service):
    v = service.add(Vocabulary("cat", "con mèo", topics=["Animals", "Pets"]))
    service.update(Vocabulary("cat", "con mèo", topics=["Pets"], id=v.id))
    assert service.get(v.id).topics == ["Pets"]
    assert service.list_vocabulary(topic="Animals") == []


def test_delete_word_removes_mapping_but_keeps_topic(service, conn):
    v = service.add(Vocabulary("cat", "con mèo", topics=["Animals"]))
    service.delete(v.id)
    assert conn.execute("SELECT COUNT(*) FROM vocabulary_topic").fetchone()[0] == 0
    assert service.topics() == ["Animals"]


def test_csv_multiple_topics_in_one_cell(service, tmp_path):
    path = write_csv(tmp_path, 'word,meaning,topics\ncommute,đi làm,Work|Daily life\nfly,bay,"Travel, Verbs"\n')
    service.import_csv(path)
    words = {v.word: v.topics for v in service.list_vocabulary()}
    assert words == {"commute": ["Daily life", "Work"], "fly": ["Travel", "Verbs"]}


def test_reimport_adds_new_topics_to_existing_word(service, tmp_path):
    service.import_csv(write_csv(tmp_path, "word,meaning,topic\ncommute,đi làm,Work\n"))
    result = service.import_csv(write_csv(tmp_path, "word,meaning,topic\ncommute,đi làm,Travel\n"))
    assert (result.added, result.duplicates) == (0, 1)
    assert service.list_vocabulary()[0].topics == ["Travel", "Work"]


def test_migration_from_v1_moves_single_topic_into_mapping(tmp_path):
    import sqlite3
    from app.database import connection

    db = tmp_path / "old.db"
    old = sqlite3.connect(db)
    old.executescript(connection._SCHEMA_V1 + "PRAGMA user_version = 1;")
    old.execute("INSERT INTO vocabulary (word, meaning, topic) VALUES ('cat', 'con mèo', 'Animals')")
    old.execute("INSERT INTO vocabulary (word, meaning, topic) VALUES ('dog', 'con chó', 'animals')")
    old.execute("INSERT INTO vocabulary (word, meaning) VALUES ('run', 'chạy')")
    old.commit()
    old.close()

    c, created = connect(db)
    assert not created
    svc = VocabularyService(VocabularyRepository(c))
    assert {v.word: v.topics for v in svc.list_vocabulary()} == {"cat": ["Animals"], "dog": ["Animals"], "run": []}
    columns = [r[1] for r in c.execute("PRAGMA table_info(vocabulary)")]
    assert "topic" not in columns
    c.close()
