"""SQLite connection and schema. The schema lives here (not a .sql file) so packaging needs no data files."""

import sqlite3
from pathlib import Path

SCHEMA_VERSION = 1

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


def connect(path: str | Path) -> sqlite3.Connection:
    """Open the database, creating or migrating the schema as needed."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    version = conn.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA_VERSION:
        conn.close()
        raise RuntimeError(f"Database {path} is from a newer app version (schema {version}).")
    if version < 1:
        conn.executescript(_SCHEMA_V1)
        conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        conn.commit()
    # Future migrations: `if version < 2: ...` here.
    return conn
