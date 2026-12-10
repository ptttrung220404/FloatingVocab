"""SQLite connection and schema. The schema lives here (not a .sql file) so packaging needs no data files."""

import os
import shutil
import sqlite3
from pathlib import Path

_SCHEMA_V1 = """
CREATE TABLE IF NOT EXISTS vocabulary (
    id            INTEGER PRIMARY KEY,
    word          TEXT    NOT NULL CHECK (trim(word) <> ''),
    meaning       TEXT    NOT NULL CHECK (trim(meaning) <> ''),
    pronunciation TEXT,
    example       TEXT,
    topic         TEXT,
    is_learned    INTEGER NOT NULL DEFAULT 0 CHECK (is_learned IN (0, 1)),
    created_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (word COLLATE NOCASE, meaning)  -- re-importing a CSV must not duplicate entries
);
CREATE INDEX IF NOT EXISTS idx_vocabulary_topic   ON vocabulary (topic);
CREATE INDEX IF NOT EXISTS idx_vocabulary_learned ON vocabulary (is_learned);

CREATE TABLE IF NOT EXISTS display_history (
    id            INTEGER PRIMARY KEY,
    vocabulary_id INTEGER NOT NULL REFERENCES vocabulary (id) ON DELETE CASCADE,
    displayed_at  TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE INDEX IF NOT EXISTS idx_history_displayed_at ON display_history (displayed_at);
CREATE INDEX IF NOT EXISTS idx_history_vocabulary   ON display_history (vocabulary_id);
"""

# v2: a word can belong to many topics (vocabulary.topic -> topic + vocabulary_topic).
_SCHEMA_V2 = """
CREATE TABLE topic (
    id   INTEGER PRIMARY KEY,
    name TEXT    NOT NULL UNIQUE COLLATE NOCASE CHECK (trim(name) <> '')
);
CREATE TABLE vocabulary_topic (
    vocabulary_id INTEGER NOT NULL REFERENCES vocabulary (id) ON DELETE CASCADE,
    topic_id      INTEGER NOT NULL REFERENCES topic (id) ON DELETE CASCADE,
    PRIMARY KEY (vocabulary_id, topic_id)
) WITHOUT ROWID;
CREATE INDEX idx_vocabulary_topic_topic ON vocabulary_topic (topic_id);

INSERT OR IGNORE INTO topic (name) SELECT DISTINCT topic FROM vocabulary WHERE topic IS NOT NULL;
INSERT INTO vocabulary_topic (vocabulary_id, topic_id)
    SELECT v.id, t.id FROM vocabulary v JOIN topic t ON t.name = v.topic;

DROP INDEX idx_vocabulary_topic;
ALTER TABLE vocabulary DROP COLUMN topic;
"""

# v3: richer entries (TOEIC dataset): part of speech, CEFR, example translation, phrase kind, etc.
_SCHEMA_V3 = """
ALTER TABLE vocabulary ADD COLUMN part_of_speech TEXT;
ALTER TABLE vocabulary ADD COLUMN cefr           TEXT;
ALTER TABLE vocabulary ADD COLUMN example_vi     TEXT;
ALTER TABLE vocabulary ADD COLUMN kind           TEXT NOT NULL DEFAULT 'word';  -- word, phrasal_verb, collocation, idiom...
ALTER TABLE vocabulary ADD COLUMN relevance      TEXT;  -- TOEIC relevance: High / Medium / Low
ALTER TABLE vocabulary ADD COLUMN notes          TEXT;  -- usage context, word family, collocations, pattern
ALTER TABLE vocabulary ADD COLUMN occurrences    INTEGER NOT NULL DEFAULT 0;  -- times seen in the source tests
ALTER TABLE vocabulary ADD COLUMN source         TEXT;  -- where it was seen, e.g. "Reading 2022 · Test 3 · Part 7"
"""

# v4: study groups — words easily confused by sound or meaning, and word families (reference, read-only in the UI).
_SCHEMA_V4 = """
CREATE TABLE study_group (
    id       INTEGER PRIMARY KEY,
    kind     TEXT NOT NULL CHECK (kind IN ('sound', 'meaning', 'family')),
    title    TEXT NOT NULL CHECK (trim(title) <> ''),  -- "appointment / apartment", or the family root
    category TEXT,                                     -- e.g. "Near Homophones"
    detail   TEXT NOT NULL,                            -- meanings, difference, examples, tip (plain text)
    source   TEXT,
    UNIQUE (kind, title COLLATE NOCASE)
);
CREATE INDEX idx_study_group_kind ON study_group (kind);
"""

# v5: structured fields for A/B flashcards.
_SCHEMA_V5 = """
ALTER TABLE study_group ADD COLUMN items      TEXT;  -- JSON [{"word", "ipa", "meaning"}], one per card column
ALTER TABLE study_group ADD COLUMN difference TEXT;
ALTER TABLE study_group ADD COLUMN example    TEXT;
ALTER TABLE study_group ADD COLUMN tip        TEXT;
"""

# v6: word-list updates. `uid` is the pipeline's stable key (NULL = a word the user added), so a
# newer word list can update, add and remove entries without touching learned marks or history.
_SCHEMA_V6 = """
ALTER TABLE vocabulary ADD COLUMN uid TEXT;
CREATE UNIQUE INDEX idx_vocabulary_uid ON vocabulary (uid) WHERE uid IS NOT NULL;
CREATE TABLE app_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_MIGRATIONS = [_SCHEMA_V1, _SCHEMA_V2, _SCHEMA_V3, _SCHEMA_V4, _SCHEMA_V5, _SCHEMA_V6]  # index + 1 = schema version it produces
SCHEMA_VERSION = len(_MIGRATIONS)


def connect(path: str | Path) -> tuple[sqlite3.Connection, bool]:
    """Open the database, creating or migrating the schema. Returns (connection, created)."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        conn.close()
        raise RuntimeError(f"Database {path} is from a newer app version (schema {version}).")
    for target, script in enumerate(_MIGRATIONS[version:], start=version + 1):
        # One transaction per step: a failed migration leaves the previous version intact.
        try:
            conn.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {target};\nCOMMIT;")
        except sqlite3.Error:
            conn.rollback()
            conn.close()
            raise
    return conn, version == 0


def get_meta(conn: sqlite3.Connection, key: str) -> str | None:
    row = conn.execute("SELECT value FROM app_meta WHERE key = ?", (key,)).fetchone()
    return row[0] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    with conn:
        conn.execute("INSERT OR REPLACE INTO app_meta (key, value) VALUES (?, ?)", (key, value))


def install_starter(db_path: Path, starter: Path) -> bool:
    """First run: give the user their own copy of the bundled word list.

    Never overwrites an existing database (it holds the user's progress), so app updates
    are safe. Copies to a temp file first: an interrupted copy never leaves a broken database.
    Returns True if the starter was installed.
    """
    if db_path.exists() or not starter.is_file():
        return False
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = db_path.with_name(db_path.name + ".tmp")
    shutil.copyfile(starter, tmp)
    os.replace(tmp, db_path)
    return True
