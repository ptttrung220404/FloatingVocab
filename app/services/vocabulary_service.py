"""Vocabulary use cases: validation, CRUD, topics, CSV import."""

import csv
import io
import itertools
import re
import sqlite3
from dataclasses import dataclass, field, replace
from pathlib import Path

from app.models.vocabulary import Vocabulary
from app.repositories.vocabulary_repository import VocabularyRepository

CSV_FIELDS = ("word", "meaning", "pronunciation", "example", "topics")
_TOPIC_SPLIT = re.compile(r"[|,;]")  # "Work|Travel" -> two topics


class VocabularyError(ValueError):
    """A user-facing problem: invalid entry, duplicate, unreadable CSV."""


@dataclass
class ImportResult:
    added: int = 0
    duplicates: int = 0
    errors: list[str] = field(default_factory=list)  # "Line N: reason", rows that were skipped


def normalize(vocab: Vocabulary) -> Vocabulary:
    """Trim fields, turn blank optionals into None; reject a missing word or meaning."""

    def clean(value: str | None) -> str | None:
        value = (value or "").strip()
        return value or None

    word, meaning = clean(vocab.word), clean(vocab.meaning)
    if not word or not meaning:
        raise VocabularyError("word and meaning are required")
    return replace(
        vocab,
        word=word,
        meaning=meaning,
        pronunciation=clean(vocab.pronunciation),
        example=clean(vocab.example),
        part_of_speech=clean(vocab.part_of_speech),
        cefr=clean(vocab.cefr),
        example_vi=clean(vocab.example_vi),
        kind=clean(vocab.kind) or "word",
        relevance=clean(vocab.relevance),
        notes=clean(vocab.notes),
        source=clean(vocab.source),
        topics=normalize_topics(vocab.topics),
    )


def normalize_topics(topics: list[str] | str | None) -> list[str]:
    """Accept a list or a "A|B" string; trim, drop blanks, dedupe case-insensitively."""
    if isinstance(topics, str):
        topics = _TOPIC_SPLIT.split(topics)
    result: dict[str, str] = {}
    for name in topics or []:
        name = name.strip()
        if name:
            result.setdefault(name.casefold(), name)
    return list(result.values())


def parse_csv(path: str | Path) -> tuple[list[Vocabulary], list[str]]:
    """Read a vocabulary CSV. Returns (valid entries, per-line errors).

    Accepts a header row (any order, case-insensitive; needs `word` and `meaning`) or
    no header (columns in CSV_FIELDS order). Delimiter `,` `;` or tab — Excel in
    Vietnamese locale saves with `;`. The `topic`/`topics` column may list several
    topics separated by `|` (or `,` / `;` when the cell is quoted).
    """
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise VocabularyError(
            "The file is not UTF-8. In Excel use Save As → “CSV UTF-8 (Comma delimited)”."
        ) from None
    if not text.strip():
        raise VocabularyError("The CSV file is empty.")

    first_line = text.split("\n", 1)[0]
    delimiter = max(",;\t", key=first_line.count)
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    first = next(reader)
    names = [c.strip().lower() for c in first]
    names = ["topics" if n == "topic" else n for n in names]  # either header name works
    if "word" in names and "meaning" in names:
        columns = {f: names.index(f) for f in CSV_FIELDS if f in names}
        rows = reader
    else:
        columns = {f: i for i, f in enumerate(CSV_FIELDS)}
        rows = itertools.chain([first], reader)

    items: list[Vocabulary] = []
    errors: list[str] = []
    for row in rows:
        if not any(cell.strip() for cell in row):
            continue
        values = {f: (row[i] if i < len(row) else "") for f, i in columns.items()}
        try:
            items.append(normalize(Vocabulary(**values)))
        except VocabularyError as exc:
            errors.append(f"Line {reader.line_num}: {exc}")
    return items, errors


class VocabularyService:
    def __init__(self, repository: VocabularyRepository) -> None:
        self._repo = repository

    def list_vocabulary(self, topic: str | None = None, learned: bool | None = None) -> list[Vocabulary]:
        return self._repo.list_all(topic=topic, learned=learned)

    def get(self, vocab_id: int) -> Vocabulary | None:
        return self._repo.get(vocab_id)

    def count(self) -> int:
        return self._repo.count()

    def topics(self) -> list[str]:
        return self._repo.topics()

    def add(self, vocab: Vocabulary) -> Vocabulary:
        vocab = normalize(vocab)
        try:
            new_id = self._repo.add(vocab)
        except sqlite3.IntegrityError:
            raise VocabularyError(f"“{vocab.word}” with this meaning already exists.") from None
        return replace(vocab, id=new_id)

    def update(self, vocab: Vocabulary) -> Vocabulary:
        if vocab.id is None:
            raise VocabularyError("Cannot update an entry without an id.")
        vocab = normalize(vocab)
        try:
            found = self._repo.update(vocab)
        except sqlite3.IntegrityError:
            raise VocabularyError(f"“{vocab.word}” with this meaning already exists.") from None
        if not found:
            raise VocabularyError(f"Entry {vocab.id} no longer exists.")
        return vocab

    def delete(self, vocab_id: int) -> None:
        if not self._repo.delete(vocab_id):
            raise VocabularyError(f"Entry {vocab_id} no longer exists.")

    def set_learned(self, vocab_id: int, learned: bool = True) -> None:
        if not self._repo.set_learned(vocab_id, learned):
            raise VocabularyError(f"Entry {vocab_id} no longer exists.")

    def learned_count(self) -> int:
        return len(self._repo.ids(learned=True))

    def reset_learned(self) -> int:
        """Put every learned word back into rotation. Returns how many were reset."""
        return self._repo.reset_learned()

    def import_csv(self, path: str | Path) -> ImportResult:
        # ponytail: parses the whole file in memory on the UI thread; fine for tens of thousands
        # of rows, move to a worker thread if users import far larger lists.
        items, errors = parse_csv(path)
        added = self._repo.add_many(items)
        return ImportResult(added=added, duplicates=len(items) - added, errors=errors)
