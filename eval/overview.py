"""Overview evaluation: how many known facts does the Overview find, and are its quotes real?

Usage:
  python eval/overview.py --map-model openai/gpt-oss-20b --map-only
      map step only, with the section from the fact sheet: compares map models fairly
  python eval/overview.py
      the app's full path (section detection, map with MAP_MODEL, reduce with GROQ_MODEL)
      for every test document: the Phase 2 "done when" check
  python eval/overview.py --map-model openai/gpt-oss-20b --map-only --section financial --tag financial_pack
      only one section's documents, saved under its own name so the full runs stay as
      they are (used to measure the completed financial pack)

Needs the "ml" extra (real embedding model, for ranking) and GROQ_API_KEY. Replies are
cached in eval/results/llm_cache_overview.json, so a run stopped by Groq's daily limit
continues where it stopped when run again. --offline uses the cache only (no Groq calls).
Each found fact is saved with the Overview item it matched ("matches" in the .jsonl), so
the matcher can be checked by hand.

Fact recall: each fact sheet lists the facts its document contains (eval/factsheets).
A fact counts as found when one Overview item (a fact, warning or Act, with its quotes)
shares a distinctive number with it (a decimal, a percentage, an amount, anything of 3+
digits except a year), or, if the fact has no such number, at least half of its words AND
all of its small numbers ("within 15 days" must not match an item without 15). Number
words count as digits: "six", "छह" and "सहा" are all 6.
"""

import argparse
import json
import sys
import tempfile
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
RESULTS = EVAL_DIR / "results"
sys.path.insert(0, str(EVAL_DIR.parent))

import yaml  # noqa: E402

from app import config  # noqa: E402
from app.errors import AppError, LLMUnavailableError  # noqa: E402
from app.schemas import Extraction  # noqa: E402
from app.sections import get_pack  # noqa: E402
from app.services.embed import E5Embedder  # noqa: E402
from app.services.ingest import ingest_file  # noqa: E402
from app.services.overview import extract_document, get_overview, make_parts  # noqa: E402
from app.services.rank import rank_sections  # noqa: E402
from app.services.retrieve import tokenize  # noqa: E402
from app.storage.chroma_store import ChromaVectorStore  # noqa: E402
from app.storage.sqlite_store import SqliteMetaStore  # noqa: E402
from eval.llm_cache import CachingLLM  # noqa: E402
from eval.notes import kept_notes  # noqa: E402

CACHE = RESULTS / "llm_cache_overview.json"
STOP_AFTER_FAILURES = 3  # in a row: usually the daily limit, so stop and rerun later


def item_texts(extraction: Extraction) -> list[str]:
    texts = [" ".join([f.value] + [e.quote for e in f.evidence]) for f in extraction.facts]
    texts += [" ".join([w.title, w.explanation] + [e.quote for e in w.evidence])
              for w in extraction.warnings]
    texts += [" ".join(e.quote for e in law.evidence) for law in extraction.laws]
    return texts


def distinctive_numbers(tokens: list[str]) -> set[str]:
    """Numbers that identify a fact: 94.6, 1200000, 7140. Years and small counts don't."""
    def distinctive(token: str) -> bool:
        if "." in token:
            return True
        return len(token) >= 3 and not is_year(token)
    return {t for t in tokens if t[0].isdigit() and distinctive(t)}


# Number words, so "6 (six) months" in a fact matches "six months" in an item. English
# 0-19 and the tens (compounds like "twenty-four" are built in numbers_in); Hindi and
# Marathi 0-31, the tens and 100, which covers dates, notice periods and terms.
NUMBER_WORDS = {
    # English
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
    "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17, "eighteen": 18,
    "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100,
    # Hindi
    "शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "छः": 6,
    "सात": 7, "आठ": 8, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12, "तेरह": 13, "चौदह": 14,
    "पंद्रह": 15, "पन्द्रह": 15, "सोलह": 16, "सत्रह": 17, "अठारह": 18, "उन्नीस": 19,
    "बीस": 20, "इक्कीस": 21, "बाईस": 22, "तेईस": 23, "चौबीस": 24, "पच्चीस": 25,
    "छब्बीस": 26, "सत्ताईस": 27, "अट्ठाईस": 28, "उनतीस": 29, "तीस": 30, "इकतीस": 31,
    "चालीस": 40, "पचास": 50, "साठ": 60, "सत्तर": 70, "अस्सी": 80, "नब्बे": 90, "सौ": 100,
    # Marathi (words shared with Hindi, such as तीन, चार, सात, आठ, तीस, साठ, are above)
    "दोन": 2, "पाच": 5, "सहा": 6, "नऊ": 9, "दहा": 10, "अकरा": 11, "बारा": 12,
    "तेरा": 13, "चौदा": 14, "पंधरा": 15, "सोळा": 16, "सतरा": 17, "अठरा": 18,
    "एकोणीस": 19, "वीस": 20, "एकवीस": 21, "बावीस": 22, "तेवीस": 23, "चोवीस": 24,
    "पंचवीस": 25, "सव्वीस": 26, "सत्तावीस": 27, "अठ्ठावीस": 28, "एकोणतीस": 29,
    "एकतीस": 31, "चाळीस": 40, "पन्नास": 50, "ऐंशी": 80, "नव्वद": 90, "शंभर": 100,
}
ENGLISH_TENS = {"twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"}


def is_year(token: str) -> bool:
    return len(token) == 4 and token[:2] in ("19", "20")


def numbers_in(tokens: list[str]) -> set[str]:
    """Every number in the tokens, written as digits: "06", "six" and "सहा" give "6",
    and "twenty", "four" (from "twenty-four") gives "24"."""
    found = set()
    for i, token in enumerate(tokens):
        if token.isdigit():
            found.add(str(int(token)))  # "06" and "6" are the same number
        elif token[0].isdigit():
            found.add(token)  # a decimal such as 48.60
        elif token in NUMBER_WORDS:
            value = NUMBER_WORDS[token]
            found.add(str(value))
            following = tokens[i + 1] if i + 1 < len(tokens) else ""
            if token in ENGLISH_TENS and NUMBER_WORDS.get(following, 10) < 10:
                found.add(str(value + NUMBER_WORDS[following]))
    return found


def small_numbers(tokens: list[str]) -> set[str]:
    """The numbers that are not distinctive and not years: 6, 15, 24 (as digits)."""
    distinctive = distinctive_numbers(tokens)
    plain = [t for t in tokens if not (t in distinctive or is_year(t))]
    return numbers_in(plain)


def matching_item(fact: str, texts: list[str]) -> str | None:
    """The first Overview item that counts as finding the fact, or None.

    Returned (not just True/False) so the results can show what each fact was matched
    with, and a person can check the matcher is not too loose.
    """
    wanted = tokenize(fact)
    numbers = distinctive_numbers(wanted)
    small = small_numbers(wanted)
    words = {t for t in wanted if not t[0].isdigit() and len(t) > 2}
    for text in texts:
        tokens = tokenize(text)
        have = set(tokens)
        if numbers and numbers & have:
            return text
        if (not numbers and words and len(words & have) >= len(words) / 2
                and small <= numbers_in(tokens)):
            return text
    return None


def fact_found(fact: str, texts: list[str]) -> bool:
    return matching_item(fact, texts) is not None


def load_factsheets() -> list[dict]:
    sheets = []
    for path in sorted((EVAL_DIR / "factsheets").glob("*.yaml")):
        sheet = yaml.safe_load(path.read_text(encoding="utf-8"))
        # Shared sheets (the company behind the quarterly reports) have no document.
        if "filename" in sheet and (EVAL_DIR / "docs" / sheet["filename"]).exists() \
                and sheet.get("facts"):
            sheets.append(sheet)
    return sheets


def run(map_model: str, map_only: bool, offline: bool = False,
        section: str | None = None) -> list[dict]:
    map_llm = CachingLLM(CACHE, map_model, offline=offline)
    llm = CachingLLM(CACHE, offline=offline)
    embedder = E5Embedder()
    rows = []
    failures_in_a_row = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        vector_store = ChromaVectorStore(path=str(Path(temp) / "chroma"))
        meta_store = SqliteMetaStore(path=":memory:")
        for sheet in load_factsheets():
            if section and sheet["section"] != section:
                continue
            if failures_in_a_row >= STOP_AFTER_FAILURES:
                print("Stopping: Groq keeps failing (daily limit?). Rerun later to continue.")
                break
            name = sheet["filename"]
            workspace = str(uuid.uuid5(uuid.NAMESPACE_URL, "overview:" + name))
            data = (EVAL_DIR / "docs" / name).read_bytes()
            try:
                document = ingest_file(data, name, workspace, embedder, vector_store, meta_store)
            except AppError as error:
                print(f"skipped {name}: {error.message}")
                continue
            chunks = vector_store.list_chunks(workspace, [document.id])
            row = {"doc": name, "expected_section": sheet["section"],
                   "facts_total": len(sheet["facts"]), "parts_total": len(make_parts(chunks))}
            calls_before = map_llm.requests + llm.requests
            try:
                if map_only:
                    pack = get_pack(sheet["section"])
                    embeddings = vector_store.get_embeddings(workspace, [c.id for c in chunks])
                    ranked = rank_sections(chunks, embeddings, pack.keywords, {})
                    extraction = extract_document(document, chunks, ranked, pack, map_llm)
                else:
                    overview = get_overview(workspace, document.id, "auto", vector_store,
                                            meta_store, llm, map_llm)
                    extraction = meta_store.get_extraction(workspace, document.id)
                    row["detected_section"] = overview.section
                    row["overview_built"] = True
                failures_in_a_row = 0
            except LLMUnavailableError as error:
                failures_in_a_row += 1
                row.update(error=error.message, overview_built=False)
                rows.append(row)
                print(f"{name}: {error.message}")
                continue
            texts = item_texts(extraction)
            matches = {key: matching_item(str(fact), texts)
                       for key, fact in sheet["facts"].items()}
            found = [key for key, item in matches.items() if item is not None]
            row.update(
                facts_found=len(found),
                matches={key: {"fact": str(sheet["facts"][key]), "item": matches[key]}
                         for key in found},
                missed=[key for key in sheet["facts"] if key not in found],
                evidence_kept=extraction.kept_evidence,
                evidence_relabelled=extraction.relabelled_evidence,
                evidence_dropped=extraction.dropped_evidence,
                parts_read=extraction.coverage.parts_read,
                coverage=extraction.coverage.label,
                llm_calls=map_llm.requests + llm.requests - calls_before,
            )
            rows.append(row)
            print(f"{name}: {len(found)}/{row['facts_total']} facts, "
                  f"{row['evidence_kept']} quotes kept, {row['evidence_dropped']} dropped")
    return rows


def slug(model: str, map_only: bool) -> str:
    return model.replace("/", "_") + ("_map_only" if map_only else "_full")


def summary() -> str:
    lines = [f"# Overview evaluation ({date.today().isoformat()})", "",
             f"Map parts of up to {config.MAP_PART_TOKENS} tokens, at most "
             f"{config.OVERVIEW_MAX_MAP_CALLS} map calls per document. Fact recall = known "
             "facts from eval/factsheets found in the Overview's facts, warnings or Acts. "
             "Quotes kept = evidence quotes that passed the check against their chunk.", "",
             "| Run | Documents | Fact recall | Quotes kept | of which relabelled | Parts read "
             "| Sections detected | Overviews built | Groq calls |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    details = []
    for path in sorted(RESULTS.glob("overview_*.jsonl")):
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        done = [r for r in rows if "facts_found" in r]
        found = sum(r["facts_found"] for r in done)
        total = sum(r["facts_total"] for r in done)
        kept = sum(r["evidence_kept"] for r in done)
        relabelled = sum(r.get("evidence_relabelled", 0) for r in done)
        quotes = kept + sum(r["evidence_dropped"] for r in done)
        read = sum(r["parts_read"] for r in done)
        parts = sum(r["parts_total"] for r in done)
        detected = [r for r in done if "detected_section" in r]
        detection = (f"{sum(r['detected_section'] == r['expected_section'] for r in detected)}"
                     f"/{len(detected)}" if detected else "-")
        built = (f"{sum(r.get('overview_built', False) for r in rows)}/{len(rows)}"
                 if detected else "-")
        name = path.stem.removeprefix("overview_")
        incomplete = " (incomplete)" if len(done) < len(rows) else ""
        lines.append(
            f"| `{name}`{incomplete} | {len(done)} | {found}/{total} ({100 * found / max(total, 1):.0f}%) "
            f"| {kept}/{quotes} ({100 * kept / max(quotes, 1):.0f}%) | {relabelled} | {read}/{parts} "
            f"| {detection} | {built} | {sum(r.get('llm_calls', 0) for r in done)} |")
        details += [f"", f"## `{name}`: missed facts", ""]
        details += [f"- {r['doc']}: {', '.join(r['missed'])}" for r in done if r["missed"]] or ["None."]
    return "\n".join(lines + details) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--map-model", default=config.MAP_MODEL)
    parser.add_argument("--map-only", action="store_true")
    parser.add_argument("--offline", action="store_true",
                        help="use cached replies only, never call Groq")
    parser.add_argument("--section", help="only the documents of this section, e.g. financial")
    parser.add_argument("--tag", default="",
                        help="added to the results file name, so a run doesn't replace "
                             "another one (e.g. --section financial --tag financial_pack)")
    args = parser.parse_args()
    rows = run(args.map_model, args.map_only, args.offline, args.section)
    RESULTS.mkdir(exist_ok=True)
    name = slug(args.map_model, args.map_only) + (f"_{args.tag}" if args.tag else "")
    out = RESULTS / f"overview_{name}.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                   encoding="utf-8")
    report = summary().rstrip("\n") + "\n" + kept_notes(RESULTS / "overview.md")
    (RESULTS / "overview.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
