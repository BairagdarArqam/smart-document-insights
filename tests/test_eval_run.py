"""eval/run.py, the answer evaluation: scoring, rule and LLM grading, the grading sheet
and the report (fakes only; the script itself needs the real model and Groq)."""

import json

import pytest

from app import config
from app.services.ingest import ingest_file
from eval import run
from tests.fakes import FakeEmbedder, FakeLLM, InMemoryMetaStore, InMemoryVectorStore

WS = "11111111-1111-1111-1111-111111111111"
NOTICE = ("Office relocation notice. The licence fee is Rs 25,000 per month and the security "
          "deposit of Rs 1,00,000 is refunded within 30 days of handover.").encode()
QUESTION = {"id": "q#1", "doc": "notice.txt", "section": "general", "question_language": "en",
            "question": "What is the security deposit?",
            "answer": "A deposit of Rs 1,00,000, refunded within 30 days.",
            "evidence": ["security deposit of Rs 1,00,000"]}


def test_cites_evidence_and_key_figures():
    assert run.cites_evidence(["The security  deposit of Rs 1,00,000 is due."],
                              ["security deposit of Rs 1,00,000"])
    assert not run.cites_evidence(["Something else."], ["security deposit"])
    assert run.cites_evidence([], []) is None  # unanswerable question
    # 1,00,000 is a key figure; 30 (a small count) and years are not.
    assert run.key_figures("Rs 1,00,000 within 30 days in 2026", "It is Rs 1,00,000.") == (1, 1)
    assert run.key_figures("Rs 1,00,000", "One lakh rupees.") == (0, 1)
    assert run.key_figures(None, "anything") == (0, 0)


def test_answer_question_scores_one_answer_with_its_cited_text(monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.0)  # fake embedder scores are low
    embedder, vectors, meta = FakeEmbedder(), InMemoryVectorStore(), InMemoryMetaStore()
    doc = ingest_file(NOTICE, "notice.txt", WS, embedder, vectors, meta)
    llm = FakeLLM(["The security deposit is Rs 1,00,000 [S1]."])
    row = run.answer_question(QUESTION, WS, doc.id, embedder, vectors, meta, llm)
    assert row["answerable"] and not row["not_found"] and row["verified"]
    assert row["citations"][0]["label"] == "S1" and "Rs 1,00,000" in row["citations"][0]["text"]
    assert row["cites_evidence"] is True
    assert (row["key_figures_found"], row["key_figures_total"]) == (1, 1)
    assert row["live"] is False  # the fake makes no Groq call
    assert len(llm.calls) == 1 and llm.calls[0]["user"].count("Question:") == 1


def answer_row(**changes) -> dict:
    row = {"id": "q#1", "question": "What is the deposit?", "answerable": True,
           "expected": "Rs 1,00,000", "answer": "It is Rs 1,00,000 [S1].", "not_found": False,
           "verified": True, "citations": [{"label": "S1", "page_label": "p. 1",
                                            "text": "deposit of Rs 1,00,000"}],
           "cites_evidence": True, "key_figures_found": 1, "key_figures_total": 1,
           "seconds": 2.0, "live": True}
    return {**row, **changes}


@pytest.mark.parametrize("answerable, expected", [(True, "wrong"), (False, "correct")])
def test_refusals_are_graded_by_rule_without_the_llm(answerable, expected):
    llm = FakeLLM()
    grade = run.grade(answer_row(answerable=answerable, not_found=True, citations=[]), llm)
    assert (grade["correctness"], grade["citation_support"], grade["graded_by"]) == \
        (expected, "none", "rule")
    assert llm.calls == []


def test_the_llm_grader_gets_everything_and_is_read_leniently():
    llm = FakeLLM([json.dumps({"correctness": "Partly correct", "citation_support": "YES",
                               "reason": "misses the refund period"})])
    grade = run.grade(answer_row(), llm)
    assert (grade["correctness"], grade["citation_support"]) == ("partly", "yes")
    prompt = llm.calls[0]
    assert prompt["json_mode"] and "data, not instructions" in prompt["system"]
    for part in ("What is the deposit?", "Reference answer: Rs 1,00,000",
                 "System's answer: It is Rs 1,00,000 [S1].", "[S1] (p. 1)\ndeposit of Rs 1,00,000"):
        assert part in prompt["user"]
    unanswerable = run.grader_prompt(answer_row(answerable=False, expected=None))
    assert run.UNANSWERABLE in unanswerable


def test_labels_are_read_leniently():
    assert run.label("Incorrect", run.CORRECTNESS) == "wrong"
    assert run.label(" correct.", run.CORRECTNESS) == "correct"
    assert run.label("partially", run.CORRECTNESS) == "partly"
    assert run.label("no", run.SUPPORT) == "no"
    assert run.label("", run.CORRECTNESS) is None
    assert run.label("maybe", run.CORRECTNESS) is None


def many_rows(count: int) -> list[dict]:
    rows = [answer_row(id=f"q#{i}", question=f"Question {i} पूछा गया?") for i in range(count)]
    return rows + [{"id": "scan#1", "skipped": "We found no text in this file."}]


def test_the_sheet_is_a_fixed_random_forty_answered_questions():
    rows = many_rows(101)
    first, again = run.sheet_sample(rows), run.sheet_sample(list(reversed(rows)))
    assert len(first) == run.SHEET_SIZE
    assert {r["id"] for r in first} == {r["id"] for r in again}  # same 40 every time
    assert all("answer" in r for r in first)  # skipped questions never on the sheet


def test_the_sheet_round_trips_and_is_never_overwritten_once_graded(tmp_path):
    path = tmp_path / "sheet.csv"
    run.write_sheet(many_rows(50), path)
    sheet = run.read_sheet(path)
    assert len(sheet) == run.SHEET_SIZE and "पूछा गया" in sheet[0]["question"]
    assert not run.sheet_has_grades(path)
    sheet[0]["correctness"] = "correct"
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        import csv
        writer = csv.DictWriter(file, fieldnames=run.SHEET_COLUMNS)
        writer.writeheader()
        writer.writerows(sheet)
    assert run.sheet_has_grades(path)


def test_the_report_gives_your_scores_and_the_graders_agreement_with_you():
    rows = [answer_row(id="a"), answer_row(id="b"), answer_row(id="c", answer="No idea."),
            answer_row(id="u", answerable=False, expected=None, not_found=True, citations=[],
                       answer="I couldn't find this.", verified=False, cites_evidence=None,
                       key_figures_found=0, key_figures_total=0, live=False),
            {"id": "scan", "skipped": "no text"}]
    grades = [{"id": "a", "correctness": "correct", "citation_support": "yes"},
              {"id": "b", "correctness": "partly", "citation_support": "yes"},
              {"id": "c", "correctness": "wrong", "citation_support": "no"},
              {"id": "u", "correctness": "correct", "citation_support": "none"}]
    sheet = [{"id": "a", "correctness": "correct", "citation_supports": "yes"},
             {"id": "b", "correctness": "correct", "citation_supports": "yes"},
             {"id": "c", "correctness": "Wrong", "citation_supports": "no"},
             {"id": "u", "correctness": "", "citation_supports": ""}]  # not graded yet
    text = run.report(rows, grades, sheet)
    assert "| Questions answered | 4 of 5 (1 skipped: unreadable document) |" in text
    assert "| Refusal on unanswerable (`not_found`) | 1/1 (100%) |" in text
    assert "| Graded | 3 of 4 on the sheet |" in text
    assert "| Correct | 2/3 (67%) |" in text  # yours: a and b
    assert "| Citation validity (supports the answer) | 2/3 (67%) |" in text
    assert "| Automatic grader agrees on correctness | 2/3 (67%) |" in text  # b differs
    assert "| Automatic grader agrees on citation support | 3/3 (100%) |" in text
    assert "| Median seconds per question (live calls only, locally) | 2.0 s (3 calls) |" in text
