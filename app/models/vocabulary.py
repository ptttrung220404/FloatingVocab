from dataclasses import dataclass, field


@dataclass
class Vocabulary:
    word: str
    meaning: str
    pronunciation: str | None = None
    example: str | None = None
    topics: list[str] = field(default_factory=list)  # a word can belong to many topics
    is_learned: bool = False
    id: int | None = None
