"""All SQL for the vocabulary table. Raises sqlite3 errors; the service layer translates them."""

import sqlite3
from collections.abc import Iterable

from app.models.vocabulary import Vocabulary

_COLUMNS = "id, word, meaning, pronunciation, example, topic, is_learned"
_INSERT = "INSERT {verb} INTO vocabulary (word, meaning, pronunciation, example, topic, is_learned) VALUES (?, ?, ?, ?, ?, ?)"


def _from_row(row: sqlite3.Row) -> Vocabulary:
    return Vocabulary(
        id=row["id"],
        word=row["word"],
        meaning=row["meaning"],
        pronunciation=row["pronunciation"],
        example=row["example"],
        topic=row["topic"],
        is_learned=bool(row["is_learned"]),
    )


def _params(v: Vocabulary) -> tuple:
    return (v.word, v.meaning, v.pronunciation, v.example, v.topic, int(v.is_learned))


class VocabularyRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def add(self, vocab: Vocabulary) -> int:
        """Insert and return the new id. Raises sqlite3.IntegrityError on duplicates."""
        with self._conn:
            return self._conn.execute(_INSERT.format(verb=""), _params(vocab)).lastrowid

    def add_many(self, items: Iterable[Vocabulary]) -> int:
        """Insert in one transaction, skipping duplicates. Returns the number inserted."""
        with self._conn:
            return self._conn.executemany(_INSERT.format(verb="OR IGNORE"), map(_params, items)).rowcount

    def get(self, vocab_id: int) -> Vocabulary | None:
        row = self._conn.execute(f"SELECT {_COLUMNS} FROM vocabulary WHERE id = ?", (vocab_id,)).fetchone()
        return _from_row(row) if row else None

    def list_all(self, topic: str | None = None, learned: bool | None = None) -> list[Vocabulary]:
        clauses, params = [], []
        if topic is not None:
            clauses.append("topic = ?")
            params.append(topic)
        if learned is not None:
            clauses.append("is_learned = ?")
            params.append(int(learned))
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self._conn.execute(f"SELECT {_COLUMNS} FROM vocabulary {where} ORDER BY id", params)
        return [_from_row(r) for r in rows]

    def update(self, vocab: Vocabulary) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE vocabulary SET word = ?, meaning = ?, pronunciation = ?, example = ?, topic = ?,"
                " is_learned = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (*_params(vocab), vocab.id),
            )
        return cur.rowcount > 0

    def set_learned(self, vocab_id: int, learned: bool) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE vocabulary SET is_learned = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (int(learned), vocab_id),
            )
        return cur.rowcount > 0

    def delete(self, vocab_id: int) -> bool:
        with self._conn:
            return self._conn.execute("DELETE FROM vocabulary WHERE id = ?", (vocab_id,)).rowcount > 0

    def topics(self) -> list[str]:
        rows = self._conn.execute(
            "SELECT DISTINCT topic FROM vocabulary WHERE topic IS NOT NULL ORDER BY topic COLLATE NOCASE"
        )
        return [r[0] for r in rows]

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM vocabulary").fetchone()[0]
