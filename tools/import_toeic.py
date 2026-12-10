"""Replace the vocabulary in the database with the TOEIC dataset built in D:\\Document\\TOEIC\\_output.

    python tools/import_toeic.py [OUTPUT_DIR] [DB_PATH]

Reads enrich_out/W*.jsonl (words), enrich_out/P*.jsonl + L*.jsonl (phrases), enrich_out/CEFR*.jsonl (CEFR fixes)
and master_words.json / master_phrases.json (occurrences, sources), plus confusing_out/*.jsonl (confusing
words and word families) — the same inputs as _output/export.py.
Existing words, topics, display history and study groups are deleted first.
"""

import glob
from datetime import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.core.paths import database_path  # noqa: E402
from app.database.connection import connect, set_meta  # noqa: E402
from app.models.vocabulary import Vocabulary  # noqa: E402
from app.repositories.study_repository import StudyGroup, StudyRepository  # noqa: E402
from app.repositories.vocabulary_repository import VocabularyRepository  # noqa: E402
from app.services.vocabulary_service import VocabularyError, normalize  # noqa: E402
from app.services.word_list_service import VERSION_KEY  # noqa: E402

CEFR = {"A1", "A2", "B1", "B2", "C1", "C2"}


def fmt_src(uid: str) -> str:  # "RC2022-T3-P7-Q158-161" -> "Reading 2022 · Test 3 · Part 7 · Q158-161" (as export.py)
    m = re.match(r"(RC|LCB|LC)(\d{4})-T(\d+)-(?:P(\d)|BOOK)-Q(\d+)-(\d+)", uid or "")
    if not m:
        return uid or ""
    kind = {"RC": "Reading", "LC": "Listening", "LCB": "LC booklet"}[m.group(1)]
    part = f"Part {m.group(4)}" if m.group(4) else "booklet"
    q = m.group(5) if m.group(5) == m.group(6) else f"{m.group(5)}-{m.group(6)}"
    return f"{kind} {m.group(2)} · Test {m.group(3)} · {part} · Q{q}"


def jsonl(out: Path, pattern: str) -> list[dict]:
    return [json.loads(line) for f in sorted(glob.glob(str(out / pattern)))
            for line in open(f, encoding="utf-8") if line.strip()]


def sources(stats: dict) -> str:
    return "; ".join(fmt_src(u) for u in stats["sources"][:3])


def build(out: Path) -> list[Vocabulary]:
    mw = json.loads((out / "master_words.json").read_text(encoding="utf-8"))
    mp = json.loads((out / "master_phrases.json").read_text(encoding="utf-8"))
    cefr_fix = {(r["w"], r.get("sn", 1)): r.get("cefr") for r in jsonl(out, "enrich_out/CEFR*.jsonl")}
    items = []
    for r in jsonl(out, "enrich_out/W*.jsonl"):
        if not r.get("valid", True) or r.get("w") not in mw:
            continue
        st = mw[r["w"]]
        cefr = r.get("cefr")
        if cefr not in CEFR:
            cefr = cefr_fix.get((r["w"], r.get("sn", 1)))
        notes = [r.get("ctx_vi"), r.get("family") and f"Family: {r['family']}",
                 r.get("coll") and f"Collocations: {r['coll']}"]
        items.append(Vocabulary(
            uid=f"w:{r['w']}:{r.get('sn', 1)}",  # stable across releases: lemma + sense number
            word=(r.get("hw") or r["w"]).strip(), meaning=r.get("vi", ""), pronunciation=r.get("ipa"),
            example=r.get("ex"), example_vi=r.get("ex_vi"), part_of_speech=r.get("pos"),
            cefr=cefr if cefr in CEFR else None, kind="word", relevance=r.get("rel"),
            notes="\n".join(n for n in notes if n), occurrences=st["count"], source=sources(st),
            topics=[r.get("topic") or "General"]))
    low_full = {r["k"]: r for r in jsonl(out, "enrich_out/L*.jsonl")}  # Low phrases enriched in a second pass
    for r in jsonl(out, "enrich_out/P*.jsonl"):
        st = mp.get(r.get("k"))
        if r.get("rel") == "Low" and r.get("k") in low_full:
            r = low_full[r["k"]]
        if not st or r.get("bad"):
            continue
        common = dict(uid=f"p:{r['k']}",  # stable across releases: the phrase key (same in P and L records)
                      word=r.get("phrase") or st["phrase"], kind=r.get("type") or st["type"],
                      relevance=r.get("rel") or "Low", occurrences=st["count"], source=sources(st))
        if r.get("vi"):  # fully enriched: High/Medium, or Low from the L pass
            notes = [r.get("pattern") and f"Pattern: {r['pattern']}", r.get("note")]
            items.append(Vocabulary(
                **common, meaning=r.get("vi", ""), example=r.get("ex"), example_vi=r.get("ex_vi"),
                cefr=r.get("cefr") if r.get("cefr") in CEFR else None,
                notes="\n".join(n for n in notes if n), topics=[r.get("topic") or "General"]))
        else:  # Low phrase not enriched: only the meaning in context and the test snippet exist
            items.append(Vocabulary(**common, meaning="; ".join(st["meanings_vi"][:2]),
                                    example=st["snippets"][0][0] if st["snippets"] else None,
                                    topics=["Low relevance phrases"]))
    return items


def lines(*pairs: tuple[str, object]) -> str:
    """'Label: value' lines for the non-empty values; list values become bullet lines under the label."""
    out = []
    for label, value in pairs:
        if isinstance(value, list):
            value = "\n".join(f"  • {v}" for v in value if v)
        if value:
            out.append(f"{label}:\n{value}" if "\n" in str(value) else f"{label}: {value}")
    return "\n".join(out)


def split_items(entries: list[str]) -> list[dict]:
    """"alternative (n/adj): phương án thay thế" -> {"word": "alternative (n/adj)", "meaning": "phương án thay thế"}."""
    return [{"word": w.strip(), "ipa": "", "meaning": m.strip()} for w, _, m in (e.partition(":") for e in entries)]


def build_groups(out: Path) -> list[StudyGroup]:
    src = lambda c: "; ".join(fmt_src(u) for u in c.get("sources", [])[:4]) or None  # noqa: E731
    groups = []
    for c in jsonl(out, "confusing_out/sound*.jsonl"):
        if len(c.get("words", [])) < 2:
            continue
        words = [f"{w} {i} — {v}" for w, i, v in zip(c["words"], c.get("ipa", []), c.get("vi", []))]
        groups.append(StudyGroup("sound", " / ".join(c["words"]), lines(
            ("Words", words), ("Sound difference", c.get("difference")), ("How to recognize", c.get("recognize")),
            ("Example", c.get("ex") and f"{c['ex']} — {c.get('ex_vi', '')}"), ("TOEIC contexts", c.get("contexts")),
            ("Memory tip", c.get("tip")), ("Seen in tests", c.get("seen"))), c.get("category"), src(c),
            items=[{"word": w, "ipa": i, "meaning": v} for w, i, v in zip(c["words"], c.get("ipa", []), c.get("vi", []))],
            difference="\n".join(x for x in (c.get("difference"), c.get("recognize")) if x),
            example=c.get("ex") and f"{c['ex']}\n{c.get('ex_vi', '')}", tip=c.get("tip")))
    for c in jsonl(out, "confusing_out/meaning*.jsonl"):  # several agents: repeats are skipped by UNIQUE
        if len(c.get("words", [])) < 2:
            continue
        groups.append(StudyGroup("meaning", " / ".join(c["words"]), lines(
            ("Meanings", c.get("meanings")), ("Difference", c.get("difference")), ("Patterns", c.get("patterns")),
            ("Examples", c.get("examples")), ("Common mistake", c.get("mistake")), ("TOEIC tip", c.get("tip")),
            ("Seen in tests", c.get("seen"))), c.get("category"), src(c),
            items=split_items(c.get("meanings") or c["words"]), difference=c.get("difference"),
            example="\n".join(c.get("examples", [])), tip=c.get("tip")))
    for f in jsonl(out, "confusing_out/family*.jsonl"):
        if not f.get("root"):
            continue
        groups.append(StudyGroup("family", f["root"], lines(
            ("Members", f.get("members")), ("Forms seen in tests", ", ".join(f.get("seen", []))),
            ("Part 5/6 questions", [" ".join((fmt_src(u), rest)) for u, _, rest in (q.partition(" ") for q in f.get("questions", [])[:4])]),
            ("Usage notes", f.get("notes")), ("Example", f.get("ex"))),
            items=split_items(f.get("members", [])), difference=f.get("notes"), example=f.get("ex")))
    return groups


def main() -> None:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else r"D:\Document\TOEIC\_output")
    db = Path(sys.argv[2]) if len(sys.argv) > 2 else database_path()
    valid, skipped = [], 0
    for v in build(out):
        try:
            valid.append(normalize(v))
        except VocabularyError:  # no meaning
            skipped += 1
    conn, _ = connect(db)
    with conn:  # wipe and reload in one transaction: a failure keeps the old data
        conn.execute("DELETE FROM vocabulary")  # cascades to vocabulary_topic and display_history
        conn.execute("DELETE FROM topic")
        added = VocabularyRepository(conn).add_many(valid)  # same transaction as the deletes
    groups = StudyRepository(conn).replace_all(build_groups(out))
    version = datetime.now().isoformat(timespec="seconds")
    set_meta(conn, VERSION_KEY, version)  # installed apps merge this list when it is newer than theirs
    print(f"{db}: word list version {version}")
    print(f"{db}: {added} entries added, {len(valid) - added} duplicates merged, {skipped} skipped (no meaning)")
    print(f"{groups} study groups (confusing words, word families)")
    conn.close()


if __name__ == "__main__":
    main()
