from dataclasses import dataclass, field


@dataclass
class Vocabulary:
    word: str
    meaning: str
    pronunciation: str | None = None
    example: str | None = None
    topics: list[str] = field(default_factory=list)  # a word can belong to many topics
    is_learned: bool = False
    part_of_speech: str | None = None
    cefr: str | None = None
    example_vi: str | None = None  # Vietnamese translation of the example
    kind: str = "word"  # word, phrasal_verb, collocation, idiom, fixed_expression
    relevance: str | None = None  # TOEIC relevance: High / Medium / Low
    notes: str | None = None
    occurrences: int = 0
    source: str | None = None
    id: int | None = None
