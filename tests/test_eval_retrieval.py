"""The helpers behind eval/retrieval.py (the script itself needs the real model)."""

from app.storage.base import SearchHit
from eval.notes import kept_notes
from eval.retrieval import evidence_rank, group_of, summary
from tests.conftest import make_chunk

WS = "11111111-1111-1111-1111-111111111111"


def hits(*texts: str) -> list[SearchHit]:
    return [SearchHit(chunk=make_chunk(WS, "d", i, t), similarity=0.8) for i, t in enumerate(texts)]


def test_evidence_rank_is_where_the_last_phrase_appears():
    ranked = hits("rent is Rs 9,000", "nothing here", "deposit is  Rs 50,000")
    assert evidence_rank(ranked, ["rent is Rs 9,000"]) == 1
    # Spacing differences don't matter (normalised), and phrases may be in different chunks.
    assert evidence_rank(ranked, ["rent is Rs 9,000", "deposit is Rs 50,000"]) == 3
    assert evidence_rank(ranked, ["parking"]) is None
    assert evidence_rank(ranked, None) is None


def test_group_of_uses_question_and_document_language():
    assert group_of({"language": "mr", "question_language": "en"}) == "en question, hi/mr document"
    assert group_of({"language": "hi", "question_language": "hi"}) == "hi/mr question, hi/mr document"
    assert group_of({"language": "en", "question_language": "en"}) == "en question, en document"


def row(qid: str, vector_rank, hybrid_rank, answerable=True, **more_methods) -> dict:
    def setting():
        return {"deep_rank": 12, "translations": {},
                "vector": {"rank": vector_rank, "best": 0.85},
                "hybrid": {"rank": hybrid_rank, "best": 0.85},
                **{name: {"rank": rank, "best": 0.85} for name, rank in more_methods.items()}}
    return {"id": qid, "group": "en question, en document", "answerable": answerable,
            "alone": setting(), "library": setting()}


def test_report_compares_vector_and_hybrid_alone_and_in_the_library():
    report = summary([row("q#1", None, 3), row("q#2", 2, 2), row("q#3", None, None, False)])
    assert ("| Questions | n | alone vector | alone hybrid | library vector "
            "| library hybrid |") in report
    assert "| en question, en document | 2 | 1/2 (50%) | 2/2 (100%) |" in report
    assert "- library: gained 1 (`q#1`), lost 0 (none)" in report
    assert "Translation off" in report
    assert "None." in report  # no answerable question misses with hybrid


def test_report_lists_misses_with_their_vector_rank():
    report = summary([row("q#1", None, None)])
    assert "`q#1` (library): vector-search rank 12" in report


def test_report_with_translation_adds_its_columns_and_judges_the_last_method():
    rows = [row("q#1", None, None, **{"vector + translation": 1, "hybrid + translation": 1})]
    report = summary(rows)
    assert "library hybrid + translation |" in report and "Translation off" not in report
    assert "## What hybrid + translation changed compared with vector" in report


def test_report_says_when_translations_failed():
    assert "INCOMPLETE: 3 translation calls failed" in summary([row("q#1", 1, 1)], 3)
    assert "INCOMPLETE" not in summary([row("q#1", 1, 1)])


def test_a_rerun_keeps_the_hand_written_notes(tmp_path):
    report = tmp_path / "retrieval.md"
    assert kept_notes(report) == ""  # no report yet
    report.write_text("# Retrieval\n\n| table |\n\n## Notes\n\n- a known regression\n",
                      encoding="utf-8")
    assert kept_notes(report) == "\n## Notes\n\n- a known regression\n"
    report.write_text("# Retrieval\n\n| table |\n", encoding="utf-8")
    assert kept_notes(report) == ""
