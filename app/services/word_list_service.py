"""Updating a user's database from the word list bundled with a newer release.

Releasing new words = shipping a new build: the app compares the bundled list's version with
the one the user last received and merges the difference (see VocabularyRepository.merge_word_list).
"""

import logging
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from app.database.connection import SCHEMA_VERSION, get_meta, set_meta
from app.repositories.study_repository import StudyRepository
from app.repositories.vocabulary_repository import VocabularyRepository

log = logging.getLogger(__name__)

VERSION_KEY = "word_list_version"  # sortable build stamp, e.g. "2026-12-11T00:30:00"


@dataclass
class WordListUpdate:
    version: str
    added: int
    updated: int
    removed: int
    skipped: int

    @property
    def changed(self) -> bool:
        return bool(self.added or self.updated or self.removed)

    def summary(self) -> str:
        return f"Word list updated: {self.added} new, {self.updated} updated, {self.removed} removed."


def update_from_starter(conn: sqlite3.Connection, starter: Path, backup: Path) -> WordListUpdate | None:
    """Merge the bundled word list into the user's database if it is newer.

    The user's database is backed up to `backup` first. Returns None when there was nothing to do
    (no bundled list, same or older version, or a list from an incompatible app version).
    """
    if not starter.is_file():
        return None
    pack = sqlite3.connect(f"{starter.resolve().as_uri()}?mode=ro", uri=True)  # never modify the bundle
    pack.row_factory = sqlite3.Row
    try:
        if pack.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            log.warning("Bundled word list %s has a different schema; not merging.", starter)
            return None
        version = get_meta(pack, VERSION_KEY)
        current = get_meta(conn, VERSION_KEY)
        if not version or (current is not None and current >= version):
            return None
        entries = [v for v in VocabularyRepository(pack).list_all() if v.uid]
        groups = StudyRepository(pack).search()
    finally:
        pack.close()

    with sqlite3.connect(backup) as copy:
        conn.backup(copy)  # consistent snapshot of the user's progress before anything changes
    copy.close()
    added, updated, removed, skipped = VocabularyRepository(conn).merge_word_list(entries)
    StudyRepository(conn).replace_all(groups)  # study groups are content, not progress
    set_meta(conn, VERSION_KEY, version)  # last: an interrupted update simply runs again next start
    result = WordListUpdate(version, added, updated, removed, skipped)
    log.info("%s (version %s, %d skipped as duplicates; backup %s)", result.summary(), version, skipped, backup)
    return result
