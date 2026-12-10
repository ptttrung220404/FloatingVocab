"""First-run install of the bundled word list."""

from app.database.connection import connect, install_starter
from app.models.vocabulary import Vocabulary
from app.repositories.vocabulary_repository import VocabularyRepository


def make_starter(path, words=("cat", "dog")):
    conn, _ = connect(path)
    repo = VocabularyRepository(conn)
    for w in words:
        repo.add(Vocabulary(w, f"nghĩa {w}"))
    conn.close()
    return path


def count(path):
    conn, _ = connect(path)
    n = VocabularyRepository(conn).count()
    conn.close()
    return n


def test_first_run_installs_starter(tmp_path):
    starter = make_starter(tmp_path / "vocabulary.db")
    user_db = tmp_path / "user" / "dictionary.db"  # folder does not exist yet
    assert install_starter(user_db, starter)
    assert count(user_db) == 2
    assert not user_db.with_name("dictionary.db.tmp").exists()


def test_existing_user_database_is_never_overwritten(tmp_path):
    starter = make_starter(tmp_path / "vocabulary.db", words=("cat", "dog", "bird"))
    user_db = make_starter(tmp_path / "dictionary.db", words=("mine",))
    assert not install_starter(user_db, starter)  # e.g. after an app update
    assert count(user_db) == 1


def test_missing_starter_leaves_nothing(tmp_path):
    user_db = tmp_path / "dictionary.db"
    assert not install_starter(user_db, tmp_path / "absent.db")
    assert not user_db.exists()  # the app then creates an empty database as before
