"""Retrieval evaluation: does the evidence reach the top 8, and where is the threshold?

Usage:  python eval/retrieval.py
        (needs the "ml" extra for the real model, and GROQ_API_KEY for the translations)

Every question in eval/questions.jsonl is run in two settings:
- alone:   its document is the only one in its workspace
- library: all test documents share one workspace and nothing is ticked
and, when ENABLE_TRANSLATION is on, two ways (off, only "before" runs and no LLM call
is made):
- before:  plain vector search with the question as asked
- after:   the app's search, which translates the question into the other languages of
           the documents being searched, and searches each language's documents with
           the question in that language

For each run we record the rank of the evidence in the top 8 (hit@8) and the best
similarity, which also gives the threshold table. Results are written to
eval/results/retrieval.md (summary, for the README) and retrieval.jsonl (per question).
"""

import hashlib
import json
import sys
import tempfile
import uuid
from collections import defaultdict
from datetime import date
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
RESULTS = EVAL_DIR / "results"
sys.path.insert(0, str(EVAL_DIR.parent))  # so `app` imports when run as a script

from app import config  # noqa: E402
from app.errors import AppError  # noqa: E402
from app.services.answer import find_sources  # noqa: E402
from app.services.embed import E5Embedder  # noqa: E402
from app.services.ingest import ingest_file  # noqa: E402
from app.services.llm import GroqLLM  # noqa: E402
from app.storage.chroma_store import ChromaVectorStore  # noqa: E402
from app.storage.sqlite_store import SqliteMetaStore  # noqa: E402
from eval.readback import normalise  # noqa: E402

LIBRARY = "00000000-0000-0000-0000-00000000aaaa"
DEEP = 300  # how far down plain search looks for the evidence when it misses the top 8


CACHE = RESULTS / "llm_cache.json"


class CachingLLM:
    """Groq with a cache on disk, so a rerun doesn't spend the daily quota again.

    The free Groq tier allows only about 100 requests a day for the big model, and one
    run needs about one translation per question. Failed calls are counted, so the
    report can say when its "after" numbers are incomplete.
    """

    def __init__(self) -> None:
        self._llm = GroqLLM()
        self._cache: dict[str, str] = (json.loads(CACHE.read_text(encoding="utf-8"))
                                       if CACHE.exists() else {})
        self.failures = 0

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        key = hashlib.sha256(f"{system}\n{user}\n{json_mode}".encode()).hexdigest()
        if key not in self._cache:
            try:
                self._cache[key] = self._llm.complete(system, user, json_mode)
            except Exception:
                self.failures += 1
                raise
            RESULTS.mkdir(exist_ok=True)
            CACHE.write_text(json.dumps(self._cache, ensure_ascii=False, indent=0),
                             encoding="utf-8")
        return self._cache[key]


def evidence_rank(hits, evidence: list[str] | None) -> int | None:
    """Rank by which every evidence phrase has appeared (in any chunk), or None."""
    if not evidence:
        return None
    wanted = {normalise(phrase) for phrase in evidence}
    for rank, hit in enumerate(hits, start=1):
        text = normalise(hit.chunk.text)
        wanted = {phrase for phrase in wanted if phrase not in text}
        if not wanted:
            return rank
    return None


def load_workspaces(docs: list[str], embedder, vector_store, meta_store) -> dict[str, str]:
    """Ingest each document alone (own workspace) and into the library. Returns doc -> ws."""
    alone = {}
    for name in docs:
        data = (EVAL_DIR / "docs" / name).read_bytes()
        workspace = str(uuid.uuid5(uuid.NAMESPACE_URL, name))
        try:
            ingest_file(data, name, workspace, embedder, vector_store, meta_store)
            ingest_file(data, name, LIBRARY, embedder, vector_store, meta_store)
            alone[name] = workspace
        except AppError as error:
            print(f"skipped {name}: {error.message}")
    return alone


def run_question(question, workspace, embedder, vector_store, meta_store, llm) -> dict:
    """Before and after numbers for one question in one workspace."""
    args = (question["question"], workspace, embedder, vector_store, meta_store, llm)
    before, _ = find_sources(*args, translate=False)
    deep_rank = evidence_rank(
        vector_store.search(workspace, embedder.embed_query(question["question"]), DEEP),
        question["evidence"])
    result = {
        "before_rank": evidence_rank(before, question["evidence"]),
        "before_deep_rank": deep_rank,
        "before_best": round(max(h.similarity for h in before), 4),
    }
    if config.ENABLE_TRANSLATION:
        after, translations = find_sources(*args, translate=True)
        result.update({
            "after_rank": evidence_rank(after, question["evidence"]),
            "after_best": round(max(h.similarity for h in after), 4),
            "translations": translations,
        })
    return result


def group_of(question: dict) -> str:
    if question["question_language"] != question["language"]:
        return "cross-language (en question, hi/mr doc)"
    return "same language, en" if question["language"] == "en" else "same language, hi/mr"


def summary(rows: list[dict], failed_calls: int = 0) -> str:
    # Rows have "after" numbers only when the run had ENABLE_TRANSLATION on.
    translated = all("after_rank" in row["alone"] for row in rows)
    final = "after" if translated else "before"
    whens = ("before", "after") if translated else ("before",)
    lines = [f"# Retrieval evaluation ({date.today().isoformat()})", ""]
    if failed_calls:
        lines += [f"**INCOMPLETE: {failed_calls} translation calls failed (e.g. the Groq daily "
                  "limit). For those questions the \"after\" numbers are plain search. Rerun "
                  "later: finished translations are cached.**", ""]
    lines += [
             f"Model `{config.EMBED_MODEL}`, top {config.TOP_K}, threshold "
             f"{config.SIMILARITY_THRESHOLD}. hit@8 = the evidence is in the top 8 chunks. "
             + ("Before = plain vector search; after = translate, then search each "
                "language's documents with the question in that language."
                if translated else
                "Translation off (ENABLE_TRANSLATION=false): every question is searched "
                "as typed."), ""]
    columns = [f"{setting} {when}" for setting in ("alone", "library") for when in whens]
    lines += ["| Questions | n | " + " | ".join(columns) + " |",
              "| --- | --- | " + " | ".join("---" for _ in columns) + " |"]
    groups = defaultdict(list)
    for row in rows:
        if row["answerable"]:
            groups[row["group"]].append(row)
            groups["all answerable"].append(row)
    for name in sorted(groups, key=lambda g: (g == "all answerable", g)):
        items = groups[name]
        cells = []
        for setting in ("alone", "library"):
            for when in whens:
                hits = sum(r[setting][f"{when}_rank"] is not None for r in items)
                cells.append(f"{hits}/{len(items)} ({100 * hits / len(items):.0f}%)")
        lines.append(f"| {name} | {len(items)} | " + " | ".join(cells) + " |")

    lines += ["", f"## Threshold (best similarity of the top 8, {final} numbers)", "",
              "| threshold | answerable kept (alone) | unanswerable stopped (alone) "
              "| answerable kept (library) | unanswerable stopped (library) |",
              "| --- | --- | --- | --- | --- |"]
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    for step in range(74, 87):
        t = step / 100
        cells = []
        for setting in ("alone", "library"):
            cells.append(f"{sum(r[setting][f'{final}_best'] >= t for r in answerable)}/{len(answerable)}")
            cells.append(f"{sum(r[setting][f'{final}_best'] < t for r in unanswerable)}/{len(unanswerable)}")
        mark = " (current)" if abs(t - config.SIMILARITY_THRESHOLD) < 1e-9 else ""
        lines.append(f"| {t:.2f}{mark} | " + " | ".join(cells) + " |")

    lines += ["", "## Answerable questions that miss the top 8", ""]
    misses = [r for r in answerable for s in ("alone", "library") if r[s][f"{final}_rank"] is None]
    for row in answerable:
        for setting in ("alone", "library"):
            if row[setting][f"{final}_rank"] is None:
                lines.append(f"- `{row['id']}` ({setting}): plain-search rank "
                             f"{row[setting]['before_deep_rank']}")
    if not misses:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main() -> None:
    questions = [json.loads(line) for line in
                 (EVAL_DIR / "questions.jsonl").read_text(encoding="utf-8").splitlines()]
    embedder, llm = E5Embedder(), CachingLLM()
    # Chroma keeps its files open on Windows, so leftovers are left for the OS to clean.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        vector_store = ChromaVectorStore(path=str(Path(temp) / "chroma"))
        meta_store = SqliteMetaStore(path=":memory:")
        alone = load_workspaces(sorted({q["doc"] for q in questions}), embedder,
                                vector_store, meta_store)
        rows = []
        for question in questions:
            if question["doc"] not in alone:
                continue  # no text (scanned or protected): nothing to search
            row = {"id": question["id"], "group": group_of(question),
                   "answerable": bool(question["evidence"])}
            for setting, workspace in (("alone", alone[question["doc"]]), ("library", LIBRARY)):
                row[setting] = run_question(question, workspace, embedder, vector_store,
                                            meta_store, llm)
            rows.append(row)

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "retrieval.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    report = summary(rows, llm.failures)
    (RESULTS / "retrieval.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
