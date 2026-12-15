"""Section ranking: signals C, D, K, Q computed in code, never by the LLM."""

import pytest

from app import config
from app.services.rank import fact_density, keyword_density, rank_sections, weights
from tests.conftest import make_chunk

WS = "11111111-1111-1111-1111-111111111111"
KEYWORDS = ["shall", "terminat", "penalt"]


def chunk(index: int, section: str, text: str, page: int = 1, heading: str | None = None):
    c = make_chunk(WS, "d", index, text, page_start=page, page_end=page)
    return c.model_copy(update={"section_key": section, "heading": heading})


def test_fact_density_counts_amounts_dates_percentages_and_durations():
    text = "Rs 25,000 on 05/03/2026; 12% interest; 30 days notice; 5 March 2026."
    assert fact_density(text) == pytest.approx(1000 * 5 / len(text))
    assert fact_density("Nothing concrete here at all.") == 0.0
    assert fact_density("") == 0.0


def test_fact_density_reads_devanagari_digits_and_words():
    text = "दरमहा ₹१५,००० आणि ३० दिवस"
    assert fact_density(text) == pytest.approx(1000 * 2 / len(text))


def test_keyword_density_counts_word_starts_and_phrases():
    text = "The Tenant shall not terminate. Termination needs notice."
    assert keyword_density(text, KEYWORDS) == pytest.approx(1000 * 3 / len(text))
    assert keyword_density("Results show that we propose X.", ["we propose", "results show"]) > 0
    assert keyword_density("पती करेल आणि बंधनकारक राहील", ["करेल", "बंधनकारक"]) > 0


def test_without_questions_q_weight_is_shared_by_the_others():
    shared = weights(any_questions=False)
    assert shared["Q"] == 0
    assert sum(shared.values()) == pytest.approx(1.0)
    assert shared["C"] == pytest.approx(config.RANK_WEIGHTS["C"] + 0.05)
    assert weights(any_questions=True) == config.RANK_WEIGHTS


@pytest.fixture
def sections():
    chunks = [
        chunk(0, "h0", "Introduction and background of the parties.", page=1, heading="Background"),
        chunk(1, "h1", "The Licensee shall pay Rs 25,000 on 05/03/2026. Termination: a penalty "
                       "of Rs 500 per day applies; notice 30 days.", page=2, heading="Payment"),
        chunk(2, "h2", "General words about the agreement and nothing else.", page=3),
        chunk(3, "h2", "More general words.", page=4),
    ]
    embeddings = {"d:0": [1.0, 0.0], "d:1": [0.8, 0.6], "d:2": [0.0, 1.0], "d:3": [0.0, 1.0]}
    return chunks, embeddings


def test_the_section_with_facts_and_keywords_ranks_first(sections):
    chunks, embeddings = sections
    ranked = rank_sections(chunks, embeddings, KEYWORDS, question_hits={})
    assert ranked[0].section_key == "h1"
    assert ranked[0].title == "Payment"
    assert all(0.0 <= value <= 1.0 for s in ranked for value in s.signals.values())
    assert all(s.signals["Q"] == 0.0 for s in ranked)
    assert [s.score for s in ranked] == sorted((s.score for s in ranked), reverse=True)


def test_sections_carry_their_page_range_and_a_title_without_heading(sections):
    chunks, embeddings = sections
    by_key = {s.section_key: s for s in rank_sections(chunks, embeddings, KEYWORDS, {})}
    assert (by_key["h2"].page_start, by_key["h2"].page_end) == (3, 4)
    assert by_key["h2"].title == "Part 3"


def test_question_hits_raise_a_sections_score(sections):
    chunks, embeddings = sections

    def h0(hits):
        return next(s for s in rank_sections(chunks, embeddings, KEYWORDS, hits)
                    if s.section_key == "h0")

    assert h0({}).score == 0.0  # least central, no facts, no keywords
    asked = h0({"h0": 20})
    assert asked.signals["Q"] == 1.0
    assert asked.score == pytest.approx(config.RANK_WEIGHTS["Q"])


def test_centrality_is_closeness_to_the_whole_document(sections):
    chunks, embeddings = sections
    by_key = {s.section_key: s for s in rank_sections(chunks, embeddings, KEYWORDS, {})}
    # The document's mean vector leans towards h2 (two chunks at [0, 1]).
    assert by_key["h2"].signals["C"] > by_key["h0"].signals["C"]


def test_one_section_or_equal_signals_give_zero_not_errors():
    ranked = rank_sections([chunk(0, "g0", "Same text.")], {"d:0": [1.0, 0.0]}, KEYWORDS, {})
    assert ranked[0].signals == {"C": 0.0, "D": 0.0, "K": 0.0, "Q": 0.0}
    assert rank_sections([], {}, KEYWORDS, {}) == []
