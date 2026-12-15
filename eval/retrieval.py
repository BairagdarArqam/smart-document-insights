"""Retrieval evaluation: does the evidence reach the top 8, and where is the threshold?

Usage:  python eval/retrieval.py
        (needs the "ml" extra for the real model; GROQ_API_KEY only if ENABLE_TRANSLATION)

Every question in eval/questions.jsonl is run in two settings:
- alone:   its document is the only one in its workspace
- library: all test documents share one workspace and nothing is ticked
with each search method:
- vector:  plain vector search with the question as asked
- hybrid:  vector search + BM25 keyword search, merged with RRF (the app's default)
- and, only when ENABLE_TRANSLATION is on, both again with translation (the question
  translated, each language's documents searched with its own version). Off, no LLM
  call is made at all.

For each run we record the rank of the evidence in the top 8 (hit@8) and the best
vector similarity, which also gives the threshold table. Results are written to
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


def methods() -> list[tuple[str, dict]]:
    """The search methods to compare, as (name, find_sources options). The app's is last."""
    names = [("vector", {"translate": False, "hybrid": False}),
             ("hybrid", {"translate": False, "hybrid": True})]
    if config.ENABLE_TRANSLATION:
        names += [("vector + translation", {"translate": True, "hybrid": False}),
                  ("hybrid + translation", {"translate": True, "hybrid": True})]
    return names


def run_question(question, workspace, embedder, vector_store, meta_store, llm) -> dict:
    """Rank and best vector similarity for one question in one workspace, per method."""
    args = (question["question"], workspace, embedder, vector_store, meta_store, llm)
    result = {
        # Where plain vector search puts the evidence when it misses the top 8.
        "deep_rank": evidence_rank(
            vector_store.search(workspace, embedder.embed_query(question["question"]), DEEP),
            question["evidence"]),
        "translations": {},
    }
    for name, options in methods():
        hits, translations = find_sources(*args, **options)
        result[name] = {"rank": evidence_rank(hits, question["evidence"]),
                        "best": round(max(h.similarity for h in hits), 4)}
        result["translations"] = result["translations"] or translations
    return result


def group_of(question: dict) -> str:
    """Questions grouped by the question's language and its document's language."""
    asked = "en" if question["question_language"] == "en" else "hi/mr"
    written = "en" if question["language"] == "en" else "hi/mr"
    return f"{asked} question, {written} document"


def method_names(rows: list[dict]) -> list[str]:
    """The methods found in the rows, in the order they were run."""
    skip = {"deep_rank", "translations"}
    return [key for key in rows[0]["alone"] if key not in skip]


def summary(rows: list[dict], failed_calls: int = 0) -> str:
    names = method_names(rows)
    final = names[-1]  # the app's method
    lines = [f"# Retrieval evaluation ({date.today().isoformat()})", ""]
    if failed_calls:
        lines += [f"**INCOMPLETE: {failed_calls} translation calls failed (e.g. the Groq daily "
                  "limit). For those questions the translation numbers are plain search. "
                  "Rerun later: finished translations are cached.**", ""]
    lines += [f"Model `{config.EMBED_MODEL}`, top {config.TOP_K}, threshold "
              f"{config.SIMILARITY_THRESHOLD}, RRF k = {config.RRF_K}. hit@8 = the evidence "
              "is in the top 8 chunks. Alone = the document is the only one in its "
              "workspace; library = all test documents in one workspace, nothing ticked. "
              "Vector = plain vector search; hybrid = vector + BM25 keyword search, merged "
              "with reciprocal rank fusion."
              + ("" if "vector + translation" in names else
                 " Translation off (ENABLE_TRANSLATION=false): every question is searched "
                 "as typed."), ""]
    columns = [f"{setting} {name}" for setting in ("alone", "library") for name in names]
    lines += ["| Questions | n | " + " | ".join(columns) + " |",
              "| --- | --- | " + " | ".join("---" for _ in columns) + " |"]
    answerable = [r for r in rows if r["answerable"]]
    unanswerable = [r for r in rows if not r["answerable"]]
    groups = defaultdict(list)
    for row in answerable:
        groups[row["group"]].append(row)
        groups["all answerable"].append(row)
    for group in sorted(groups, key=lambda g: (g == "all answerable", g)):
        items = groups[group]
        cells = []
        for setting in ("alone", "library"):
            for name in names:
                hits = sum(r[setting][name]["rank"] is not None for r in items)
                cells.append(f"{hits}/{len(items)} ({100 * hits / len(items):.0f}%)")
        lines.append(f"| {group} | {len(items)} | " + " | ".join(cells) + " |")

    lines += ["", f"## What {final} changed compared with vector", ""]
    for setting in ("alone", "library"):
        gained = [r["id"] for r in answerable
                  if r[setting]["vector"]["rank"] is None and r[setting][final]["rank"] is not None]
        lost = [r["id"] for r in answerable
                if r[setting]["vector"]["rank"] is not None and r[setting][final]["rank"] is None]
        lines.append(f"- {setting}: gained {len(gained)} "
                     f"({', '.join(f'`{i}`' for i in gained) or 'none'}), lost {len(lost)} "
                     f"({', '.join(f'`{i}`' for i in lost) or 'none'})")

    lines += ["", f"## Threshold (best vector similarity in the {final} top 8)", "",
              "| threshold | answerable kept (alone) | unanswerable stopped (alone) "
              "| answerable kept (library) | unanswerable stopped (library) |",
              "| --- | --- | --- | --- | --- |"]
    for step in range(74, 87):
        t = step / 100
        cells = []
        for setting in ("alone", "library"):
            kept = sum(r[setting][final]["best"] >= t for r in answerable)
            stopped = sum(r[setting][final]["best"] < t for r in unanswerable)
            cells += [f"{kept}/{len(answerable)}", f"{stopped}/{len(unanswerable)}"]
        mark = " (current)" if abs(t - config.SIMILARITY_THRESHOLD) < 1e-9 else ""
        lines.append(f"| {t:.2f}{mark} | " + " | ".join(cells) + " |")

    lines += ["", f"## Answerable questions that miss the top 8 ({final})", ""]
    misses = [(row, setting) for row in answerable for setting in ("alone", "library")
              if row[setting][final]["rank"] is None]
    for row, setting in misses:
        lines.append(f"- `{row['id']}` ({setting}): vector-search rank "
                     f"{row[setting]['deep_rank']}")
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
