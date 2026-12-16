"""All SQL for study_group: confusing words (by sound / meaning) and word families."""

import json
import re
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass, field

KINDS = {"sound": "Similar sounding", "meaning": "Confusing meaning", "family": "Word families"}
_TAG = re.compile(r"\s*\(([^)]*)\)")  # part-of-speech tag on card labels: "record (n/v)"


def _spellings(label: str) -> list[str]:
    """Lookup keys for a card label: "advisor/adviser (n)" -> ["advisor", "adviser"]."""
    return [s.strip().lower() for s in _TAG.sub("", label).split("/") if s.strip()]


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
        groups = [StudyGroup(**{**dict(r), "items": json.loads(r["items"] or "[]")}) for r in rows]
        self._fill_ipa(groups)
        return groups

    def _fill_ipa(self, groups: list[StudyGroup]) -> None:
        """Card words without IPA (confusing-meaning and word-family groups) take it from the word list.
        A tag like "(v)" picks the matching sense: "record (v)" -> /rɪˈkɔːrd/, "record (n)" -> /ˈrekərd/."""
        missing = [item for g in groups for item in g.items if item.get("word") and not (item.get("ipa") or "").strip()]
        bases = {b for item in missing for b in _spellings(item["word"])}
        if not bases:
            return
        senses: dict[str, list[tuple[str, str]]] = {}
        for word, pos, ipa in self._conn.execute(
            "SELECT lower(word), part_of_speech, pronunciation FROM vocabulary"
            f" WHERE pronunciation <> '' AND lower(word) IN ({', '.join('?' * len(bases))}) ORDER BY id",
            list(bases),
        ):
            senses.setdefault(word, []).append((pos or "", ipa))
        for item in missing:
            options = next((senses[b] for b in _spellings(item["word"]) if b in senses), None)
            if options:
                tags = {t for m in _TAG.finditer(item["word"]) for t in re.split(r"[/,\s]+", m.group(1)) if t}
                item["ipa"] = next((ipa for pos, ipa in options if pos in tags), options[0][1])
