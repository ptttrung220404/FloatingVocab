"""All SQL for vocabulary, topics and their mapping. Raises sqlite3 errors; the service translates them."""

import sqlite3
from collections.abc import Iterable

from app.core.constants import UNRANKED
from app.models.vocabulary import Vocabulary

_EXTRA = ("part_of_speech", "cefr", "example_vi", "kind", "relevance", "notes", "occurrences", "source")
_SEP = "\x1f"  # ASCII unit separator: cannot appear in a typed topic name
_SELECT = f"""
SELECT v.id, v.word, v.meaning, v.pronunciation, v.example, v.is_learned,
       {', '.join('v.' + c for c in _EXTRA)},
       group_concat(t.name, char(31)) AS topics
FROM vocabulary v
LEFT JOIN vocabulary_topic vt ON vt.vocabulary_id = v.id
LEFT JOIN topic t ON t.id = vt.topic_id
"""
_COLUMNS = ("word", "meaning", "pronunciation", "example", "is_learned", *_EXTRA)
_INSERT = f"INSERT {{verb}} INTO vocabulary ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' * len(_COLUMNS))})"


def _from_row(row: sqlite3.Row) -> Vocabulary:
    return Vocabulary(
        id=row["id"],
        word=row["word"],
        meaning=row["meaning"],
        pronunciation=row["pronunciation"],
        example=row["example"],
        topics=sorted(row["topics"].split(_SEP), key=str.casefold) if row["topics"] else [],
        is_learned=bool(row["is_learned"]),
        **{c: row[c] for c in _EXTRA},
    )


def _filters(topic: str | None, learned: bool | None, cefr: str | None = None) -> tuple[str, list]:
    """WHERE clause over alias `v` for an optional topic, learned state and CEFR level (or UNRANKED)."""
    clauses, params = [], []
    if topic is not None:
        clauses.append(
            "v.id IN (SELECT vt2.vocabulary_id FROM vocabulary_topic vt2"
            " JOIN topic t2 ON t2.id = vt2.topic_id WHERE t2.name = ?)"
        )
        params.append(topic)
    if learned is not None:
        clauses.append("v.is_learned = ?")
        params.append(int(learned))
    if cefr == UNRANKED:
        clauses.append("v.cefr IS NULL")
    elif cefr is not None:
        clauses.append("v.cefr = ?")
        params.append(cefr)
    return (f"WHERE {' AND '.join(clauses)}" if clauses else ""), params


def _params(v: Vocabulary) -> tuple:
    return (v.word, v.meaning, v.pronunciation, v.example, int(v.is_learned), *(getattr(v, c) for c in _EXTRA))


class VocabularyRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    # --- writes -------------------------------------------------------------

    def add(self, vocab: Vocabulary) -> int:
        """Insert and return the new id. Raises sqlite3.IntegrityError on duplicates."""
        with self._conn:
            new_id = self._conn.execute(_INSERT.format(verb=""), _params(vocab)).lastrowid
            self._link_topics(new_id, vocab.topics)
        return new_id

    def add_many(self, items: Iterable[Vocabulary]) -> int:
        """Insert in one transaction. An existing word (same word + meaning) is not duplicated,
        but gains any new topics — so re-importing with extra topics extends the mapping.
        Returns the number of new words."""
        added = 0
        with self._conn:
            for vocab in items:
                cur = self._conn.execute(_INSERT.format(verb="OR IGNORE"), _params(vocab))
                if cur.rowcount:
                    added += 1
                    vocab_id = cur.lastrowid
                else:
                    vocab_id = self._conn.execute(
                        "SELECT id FROM vocabulary WHERE word = ? COLLATE NOCASE AND meaning = ?",
                        (vocab.word, vocab.meaning),
                    ).fetchone()[0]
                self._link_topics(vocab_id, vocab.topics)
        return added

    def update(self, vocab: Vocabulary) -> bool:
        """Replace all fields, including the full topic list."""
        with self._conn:
            cur = self._conn.execute(
                f"UPDATE vocabulary SET {', '.join(c + ' = ?' for c in _COLUMNS)},"
                " updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (*_params(vocab), vocab.id),
            )
            if cur.rowcount:
                self._conn.execute("DELETE FROM vocabulary_topic WHERE vocabulary_id = ?", (vocab.id,))
                self._link_topics(vocab.id, vocab.topics)
        return cur.rowcount > 0

    def set_learned(self, vocab_id: int, learned: bool) -> bool:
        with self._conn:
            cur = self._conn.execute(
                "UPDATE vocabulary SET is_learned = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (int(learned), vocab_id),
            )
        return cur.rowcount > 0

    def reset_learned(self) -> int:
        """Mark every learned word as learning again. Returns how many changed."""
        with self._conn:
            cur = self._conn.execute(
                "UPDATE vocabulary SET is_learned = 0, updated_at = CURRENT_TIMESTAMP WHERE is_learned = 1"
            )
        return cur.rowcount

    def delete(self, vocab_id: int) -> bool:
        with self._conn:
            return self._conn.execute("DELETE FROM vocabulary WHERE id = ?", (vocab_id,)).rowcount > 0

    def _link_topics(self, vocab_id: int, topics: Iterable[str]) -> None:
        """Create missing topics and map them to the word. Caller owns the transaction."""
        for name in topics:
            self._conn.execute("INSERT OR IGNORE INTO topic (name) VALUES (?)", (name,))
            self._conn.execute(
                "INSERT OR IGNORE INTO vocabulary_topic (vocabulary_id, topic_id)"
                " SELECT ?, id FROM topic WHERE name = ?",
                (vocab_id, name),
            )

    # --- reads --------------------------------------------------------------

    def get(self, vocab_id: int) -> Vocabulary | None:
        row = self._conn.execute(f"{_SELECT} WHERE v.id = ? GROUP BY v.id", (vocab_id,)).fetchone()
        return _from_row(row) if row else None

    def list_all(self, topic: str | None = None, learned: bool | None = None) -> list[Vocabulary]:
        where, params = _filters(topic, learned)
        rows = self._conn.execute(f"{_SELECT} {where} GROUP BY v.id ORDER BY v.id", params)
        return [_from_row(r) for r in rows]

    def ids(self, topic: str | None = None, learned: bool | None = None, cefr: str | None = None) -> list[int]:
        """Just the ids — cheap enough to call on every rotation tick."""
        where, params = _filters(topic, learned, cefr)
        return [r[0] for r in self._conn.execute(f"SELECT v.id FROM vocabulary v {where} ORDER BY v.id", params)]

    def topics(self) -> list[str]:
        return [r[0] for r in self._conn.execute("SELECT name FROM topic ORDER BY name COLLATE NOCASE")]

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM vocabulary").fetchone()[0]
