from dataclasses import dataclass


@dataclass
class Vocabulary:
    word: str
    meaning: str
    pronunciation: str | None = None
    example: str | None = None
    topic: str | None = None
    is_learned: bool = False
    id: int | None = None
