"""Pick SIMILARITY_THRESHOLD from the eval questions, using the real e5 model.

Usage:  python eval/threshold.py        (needs the "ml" extra: pip install -e ".[ml]")

Every test document is ingested into a temporary store. Each question is searched in
its own document, and we record the similarity of the best chunk (top-1). Answerable
questions should score high and unanswerable ones low; the table shows, for each
threshold, how many answerable questions would still reach the LLM and how many
unanswerable ones would be stopped before it.
"""

import json
import statistics
import sys
import tempfile
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(EVAL_DIR.parent))  # so `app` imports when run as a script

from app.errors import AppError  # noqa: E402
from app.services.embed import E5Embedder  # noqa: E402
from app.services.ingest import ingest_file  # noqa: E402
from app.services.retrieve import retrieve  # noqa: E402
from app.storage.chroma_store import ChromaVectorStore  # noqa: E402
from app.storage.sqlite_store import SqliteMetaStore  # noqa: E402

WS = "00000000-0000-0000-0000-000000000000"


def top1_scores(questions: list[dict], embedder, vector_store, doc_ids: dict) -> list[tuple]:
    """(question id, answerable?, top-1 similarity) for each question we could search."""
    scores = []
    for question in questions:
        doc_id = doc_ids.get(question["doc"])
        if doc_id is None:
            continue  # the document had no text (scanned / protected)
        hits = retrieve(question["question"], WS, embedder, vector_store, [doc_id])
        scores.append((question["id"], bool(question["evidence"]), hits[0].similarity))
    return scores


def main() -> None:
    questions = [json.loads(line) for line in
                 (EVAL_DIR / "questions.jsonl").read_text(encoding="utf-8").splitlines()]
    embedder = E5Embedder()
    # Chroma keeps its files open on Windows, so leftovers are left for the OS to clean.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        vector_store = ChromaVectorStore(path=str(Path(temp) / "chroma"))
        meta_store = SqliteMetaStore(path=":memory:")
        doc_ids = {}
        for name in sorted({q["doc"] for q in questions}):
            try:
                data = (EVAL_DIR / "docs" / name).read_bytes()
                doc = ingest_file(data, name, WS, embedder, vector_store, meta_store)
                doc_ids[name] = doc.id
            except AppError as error:
                print(f"skipped {name}: {error.message}")
        scores = top1_scores(questions, embedder, vector_store, doc_ids)

    answerable = sorted(s for _, ok, s in scores if ok)
    unanswerable = sorted(s for _, ok, s in scores if not ok)
    for name, values in (("answerable", answerable), ("unanswerable", unanswerable)):
        print(f"{name:>12}: n={len(values)}  min {values[0]:.3f}  median "
              f"{statistics.median(values):.3f}  max {values[-1]:.3f}")
    print("\nthreshold  answerable kept  unanswerable stopped")
    for step in range(70, 91):
        t = step / 100
        kept = sum(s >= t for s in answerable)
        stopped = sum(s < t for s in unanswerable)
        print(f"   {t:.2f}      {kept:>3}/{len(answerable)}            {stopped:>3}/{len(unanswerable)}")
    print("\nLowest-scoring answerable questions:")
    for qid, ok, s in sorted((x for x in scores if x[1]), key=lambda x: x[2])[:5]:
        print(f"   {s:.3f}  {qid}")
    print("Highest-scoring unanswerable questions:")
    for qid, ok, s in sorted((x for x in scores if not x[1]), key=lambda x: -x[2])[:5]:
        print(f"   {s:.3f}  {qid}")


if __name__ == "__main__":
    main()
