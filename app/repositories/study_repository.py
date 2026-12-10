"""All SQL for study_group: confusing words (by sound / meaning) and word families."""

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field

KINDS = {"sound": "Similar sounding", "meaning": "Confusing meaning", "family": "Word families"}


@dataclass
class StudyGroup:
    kind: str  # a key of KINDS
    title: str
    detail: str
    category: str | None = None
    source: str | None = None
    items: list[dict] = field(default_factory=list)  # [{"word", "ipa", "meaning"}]: the A/B card columns
    difference: str | None = None
    example: str | None = None
    tip: str | None = None
    id: int | None = None


class StudyRepository:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn

    def replace_all(self, groups: Iterable[StudyGroup]) -> int:
        """Delete every group and insert these; a repeated (kind, title) is skipped. Returns rows added."""
        with self._conn:
            self._conn.execute("DELETE FROM study_group")
            return sum(
                self._conn.execute(
                    "INSERT OR IGNORE INTO study_group (kind, title, category, detail, source,"
                    " items, difference, example, tip) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (g.kind, g.title, g.category, g.detail, g.source,
                     json.dumps(g.items, ensure_ascii=False), g.difference, g.example, g.tip),
                ).rowcount
                for g in groups
            )

    def confused_with(self, word: str) -> list[str]:
        """Other words in the sound / meaning groups that list `word` (case-insensitive), A→Z."""
        key = word.strip().casefold()
        rows = self._conn.execute(
            "SELECT title FROM study_group WHERE kind IN ('sound', 'meaning')"
            " AND instr(' / ' || lower(title) || ' / ', ' / ' || ? || ' / ') > 0",
            (key,),
        )
        others = {w.strip() for (title,) in rows for w in title.split(" / ") if w.strip().casefold() != key}
        return sorted(others, key=str.casefold)

    def search(self, kind: str | None = None, text: str = "") -> list[StudyGroup]:
        """Groups of one kind (or all) whose title or detail contains `text`, A→Z."""
        sql = "SELECT id, kind, title, category, detail, source, items, difference, example, tip FROM study_group WHERE 1"
        params: list = []
        if kind:
            sql += " AND kind = ?"
            params.append(kind)
        if text.strip():
            sql += " AND (title LIKE ? OR detail LIKE ?)"
            params += [f"%{text.strip()}%"] * 2
        rows = self._conn.execute(sql + " ORDER BY title COLLATE NOCASE", params)
        return [StudyGroup(**{**dict(r), "items": json.loads(r["items"] or "[]")}) for r in rows]
