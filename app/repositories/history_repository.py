"""All SQL for display_history."""

import sqlite3


class HistoryRepository:
    def __init__(self, conn: sqlite3.Connection, keep: int) -> None:
        self._conn = conn
        self._keep = keep  # older rows are pruned so the table cannot grow forever

    def record(self, vocab_id: int) -> None:
        with self._conn:
            cur = self._conn.execute("INSERT INTO display_history (vocabulary_id) VALUES (?)", (vocab_id,))
            self._conn.execute("DELETE FROM display_history WHERE id <= ?", (cur.lastrowid - self._keep,))

    def recent_ids(self, limit: int) -> list[int]:
        """The last `limit` distinct words shown, most recent first."""
        if limit <= 0:
            return []
        rows = self._conn.execute(
            "SELECT vocabulary_id FROM display_history GROUP BY vocabulary_id ORDER BY MAX(id) DESC LIMIT ?",
            (limit,),
        )
        return [r[0] for r in rows]
