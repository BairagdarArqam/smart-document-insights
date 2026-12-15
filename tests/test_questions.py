"""Check eval/questions.jsonl against the documents themselves.

For every answerable question, the evidence must really be in the text our extractor
reads from the pages the question claims, and the page range must be no wider than it
needs to be. Every number in the answer must also appear on those pages, which catches
an answer that has drifted away from its evidence.

Uses only the app's own packages, so it runs in plain `pytest`.
"""

import json
import re
from collections import Counter
from functools import cache
from pathlib import Path

import pytest

from eval.readback import normalise, page_texts

EVAL = Path(__file__).resolve().parent.parent / "eval"
QUESTIONS = [json.loads(line) for line in (EVAL / "questions.jsonl").read_text(encoding="utf-8").splitlines()]
ANSWERABLE = [q for q in QUESTIONS if q["answer"] is not None]

# Western digits and Devanagari digits (०-९), with commas and points inside, e.g. ₹१८,०००.
NUMBER = re.compile(r"[0-9०-९](?:[0-9०-९,.]*[0-9०-९])?")
# An English answer about a Marathi document writes ₹12,00,000 where the page says
# ₹१२,००,०००, so numbers are compared with Devanagari digits turned into 0-9.
WESTERN_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


@cache
def pages_of(filename: str) -> dict[int, str]:
    path = EVAL / "docs" / filename
    if not path.exists():
        pytest.skip(f"{filename} is missing: run python eval/fetch_docs.py")
    return dict(page_texts(path.read_bytes(), filename))


def text_of(filename: str, start: int, end: int) -> str:
    pages = pages_of(filename)
    return " ".join(pages[number] for number in range(start, end + 1))


def contains_all(filename: str, start: int, end: int, evidence: list[str]) -> bool:
    text = text_of(filename, start, end)
    return all(normalise(piece) in text for piece in evidence)


@pytest.mark.parametrize("question", ANSWERABLE, ids=[q["id"] for q in ANSWERABLE])
def test_evidence_is_on_the_claimed_pages(question):
    if question.get("needs_ocr"):
        pytest.skip("scanned page: needs OCR (Phase 5)")
    doc, start, end = question["doc"], question["page_start"], question["page_end"]
    assert question["evidence"], "an answerable question needs evidence"
    assert 1 <= start <= end <= len(pages_of(doc))
    assert contains_all(doc, start, end, question["evidence"])
    # The range is as tight as it can be: dropping its first or last page loses evidence.
    if start < end:
        assert not contains_all(doc, start + 1, end, question["evidence"])
        assert not contains_all(doc, start, end - 1, question["evidence"])


@pytest.mark.parametrize("question", ANSWERABLE, ids=[q["id"] for q in ANSWERABLE])
def test_numbers_in_the_answer_are_on_those_pages(question):
    if question.get("needs_ocr"):
        pytest.skip("scanned page: needs OCR (Phase 5)")
    text = text_of(question["doc"], question["page_start"], question["page_end"]).translate(WESTERN_DIGITS)
    for number in NUMBER.findall(question["answer"].translate(WESTERN_DIGITS)):
        assert number in text, f"{number} from the answer is not on pp. {question['page_start']}-{question['page_end']}"


def test_unanswerable_questions_have_no_answer_or_pages():
    for question in QUESTIONS:
        if question["answer"] is None:
            assert question["evidence"] is None
            assert question["page_start"] is None and question["page_end"] is None


def test_each_document_and_question_language_has_three_answerable_and_one_unanswerable():
    # Counted per question language, so the English questions about a Hindi document
    # are a full set of their own. A few extra answerable questions are allowed (e.g.
    # one added after a bug report).
    counts = Counter((q["doc"], q["question_language"], q["answer"] is None) for q in QUESTIONS)
    for doc, language in {(q["doc"], q["question_language"]) for q in QUESTIONS}:
        assert counts[(doc, language, False)] >= 3, (doc, language)
        assert counts[(doc, language, True)] == 1, (doc, language)


def test_cross_language_questions_exist_for_hindi_and_marathi():
    cross = {(q["language"], q["question_language"]) for q in QUESTIONS
             if q["language"] != q["question_language"]}
    assert {("hi", "en"), ("mr", "en")} <= cross


def test_every_question_says_where_it_came_from():
    assert {q["source"] for q in QUESTIONS} <= {"generated", "manual"}
    for question in QUESTIONS:
        expected = "manual" if question["doc"].startswith("arxiv_") else "generated"
        assert question["source"] == expected, question["id"]


def test_question_ids_are_unique():
    ids = [q["id"] for q in QUESTIONS]
    assert len(ids) == len(set(ids))
