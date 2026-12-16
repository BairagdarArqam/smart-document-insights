"""Extract and chunk every test document, and check the eval evidence survives chunking.

Usage:  python eval/chunk_report.py

For each document it prints the page count, number of chunks, average and longest chunk
(in characters), how many chunks cross a page break, and what share of chunks has a
heading, and how many of the headings found in the document head a section ("kept"; a
heading that sits inside another heading's chunk is lost to the Overview's ranking).
Then, for every evidence phrase in eval/questions.jsonl, it checks that the phrase sits
inside a single chunk that shares a page with the answer. If it doesn't,
retrieval can never return that part of the answer with the right page, so the problem
is listed at the end.
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

EVAL_DIR = Path(__file__).resolve().parent
DOCS = EVAL_DIR / "docs"
QUESTIONS = EVAL_DIR / "questions.jsonl"
sys.path.insert(0, str(EVAL_DIR.parent))  # so `app` imports when run as a script

from app.errors import AppError  # noqa: E402
from app.schemas import Chunk, ExtractedPage  # noqa: E402
from app.services.chunk import chunk_pages, document_headings, join_pages  # noqa: E402
from app.services.extract import extract_pages  # noqa: E402
from eval.readback import normalise  # noqa: E402

DOC_TYPES = (".pdf", ".docx", ".txt")


def load_questions() -> dict[str, list[dict]]:
    """Questions grouped by the document file they are about."""
    grouped: dict[str, list[dict]] = defaultdict(list)
    for line in QUESTIONS.read_text(encoding="utf-8").splitlines():
        question = json.loads(line)
        grouped[question["doc"]].append(question)
    return grouped


def check_evidence(chunks: list[Chunk], questions: list[dict]) -> tuple[int, int, list[str]]:
    """Count evidence phrases found whole in one chunk with the right page range.

    Returns (found, total, problems). Questions the document can't answer have no
    evidence and are skipped.
    """
    texts = [(chunk, normalise(chunk.text)) for chunk in chunks]
    found, total, problems = 0, 0, []
    for question in questions:
        for phrase in question["evidence"] or []:
            total += 1
            wanted = normalise(phrase)
            holders = [chunk for chunk, text in texts if wanted in text]
            # Each phrase must sit whole in one chunk that shares a page with the answer.
            # For a one-page answer that chunk covers the page. An answer with one phrase
            # on p. 1 and one on p. 2 is rightly found in two chunks, cited p. 1 and p. 2,
            # so a chunk need not cover all the answer's pages.
            if any(c.page_start <= question["page_end"] and c.page_end >= question["page_start"]
                   for c in holders):
                found += 1
                continue
            where = [(c.chunk_index, c.page_start, c.page_end) for c in holders]
            problems.append(f"{question['id']}: expected pp. {question['page_start']}-"
                            f"{question['page_end']}, found in {where or 'no single chunk'}"
                            f" | {phrase[:60]}")
    return found, total, problems


def headings_kept(pages: list[ExtractedPage], chunks: list[Chunk]) -> str:
    """ "9/9": headings found in the document / those that head a chunk."""
    text, starts, numbers = join_pages(pages)
    found = document_headings(pages, text, starts, numbers) if text.strip() else []
    used = {c.heading for c in chunks}
    return f"{sum(heading in used for _, heading in found)}/{len(found)}"


def report_line(name: str, pages: list[ExtractedPage], chunks: list[Chunk], found: int,
                total: int) -> str:
    sizes = [len(c.text) for c in chunks] or [0]
    crossing = sum(c.page_end > c.page_start for c in chunks)
    headed = 100 * sum(c.heading is not None for c in chunks) // max(len(chunks), 1)
    return (f"{name:<44}{len(pages):>6}{len(chunks):>7}{statistics.mean(sizes):>6.0f}"
            f"{max(sizes):>6}{crossing:>7}{headed:>5}%{headings_kept(pages, chunks):>9}"
            f"{f'{found}/{total}':>9}")


def main() -> None:
    questions = load_questions()
    print(f"{'document':<44}{'pages':>6}{'chunks':>7}{'avg':>6}{'max':>6}{'x-page':>7}"
          f"{'head%':>6}{'kept':>9}{'evid ok':>9}")
    all_found, all_total, all_problems = 0, 0, []
    for path in sorted(p for p in DOCS.iterdir() if p.suffix in DOC_TYPES):
        try:
            pages = extract_pages(path.read_bytes(), path.name)
        except AppError as error:
            # Expected for the password-protected test file: show the user-facing message.
            print(f"{path.name:<44}  not readable: {error.message}")
            continue
        chunks = chunk_pages(pages, "report", path.stem)
        found, total, problems = check_evidence(chunks, questions.get(path.name, []))
        all_found, all_total = all_found + found, all_total + total
        all_problems += problems
        print(report_line(path.name, pages, chunks, found, total))

    print(f"\nEvidence inside one chunk with the right page range: {all_found}/{all_total}")
    for problem in all_problems:
        print("  ", problem)


if __name__ == "__main__":
    main()
