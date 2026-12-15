"""The helpers behind eval/retrieval.py (the script itself needs the real model)."""

from app.storage.base import SearchHit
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


def test_group_of_tells_cross_language_questions_apart():
    assert group_of({"language": "mr", "question_language": "en"}).startswith("cross-language")
    assert group_of({"language": "hi", "question_language": "hi"}) == "same language, hi/mr"
    assert group_of({"language": "en", "question_language": "en"}) == "same language, en"


def test_report_without_translation_has_only_plain_search_columns():
    row = {"id": "q#1", "group": "same language, en", "answerable": True,
           "alone": {"before_rank": 1, "before_best": 0.85, "before_deep_rank": 1},
           "library": {"before_rank": None, "before_best": 0.85, "before_deep_rank": 12}}
    report = summary([row])
    assert "| Questions | n | alone before | library before |" in report
    assert "Translation off" in report and "after" not in report.split("## Threshold")[0]
    assert "`q#1` (library): plain-search rank 12" in report


def test_report_says_when_translations_failed():
    row = {"id": "q#1", "group": "same language, en", "answerable": True,
           "alone": {"before_rank": 1, "before_best": 0.85, "after_rank": 1, "after_best": 0.85,
                     "before_deep_rank": 1},
           "library": {"before_rank": 1, "before_best": 0.85, "after_rank": 1, "after_best": 0.85,
                       "before_deep_rank": 1}}
    assert "INCOMPLETE: 3 translation calls failed" in summary([row], failed_calls=3)
    assert "INCOMPLETE" not in summary([row])
