"""SQLite connection and schema. The schema lives here (not a .sql file) so packaging needs no data files."""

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

_MIGRATIONS = [_SCHEMA_V1, _SCHEMA_V2]  # index + 1 = schema version it produces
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
