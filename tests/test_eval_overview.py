"""The helpers behind eval/overview.py (the script itself needs Groq and the real model)."""

from datetime import datetime, timezone

import pytest

from app.schemas import Coverage, Evidence, Extraction, Fact, PageRange, Warning
from app.errors import LLMUnavailableError
from eval.llm_cache import CachingLLM
from eval.overview import fact_found, item_texts, load_factsheets, matching_item, numbers_in


def test_a_fact_is_found_by_a_distinctive_number():
    texts = ["amount: ₹48.60 crore. approved air-jet looms at the Shiroli unit"]
    assert fact_found("add 96 air-jet looms at the Shiroli weaving unit at a total cost of "
                      "₹48.60 crore", texts)
    assert not fact_found("a total cost of ₹49.60 crore", texts)


def test_years_and_small_numbers_do_not_count_as_distinctive():
    texts = ["the meeting was held in 2026 with 5 directors"]
    assert not fact_found("dividend of 5 rupees declared in 2026", texts)


def test_a_fact_without_numbers_needs_half_its_words():
    texts = ["Leave of absence was granted to Mr. Suresh Bhosale"]
    assert fact_found("Leave of absence was granted to Mr. Suresh Bhosale, director", texts)
    assert not fact_found("The chairman thanked the auditors for their report", texts)


def test_devanagari_digits_count_as_the_same_number():
    assert fact_found("₹१२,००,०००/- (अक्षरी रुपये बारा लाख फक्त)",
                      ["कायमस्वरूपी पोटगी: ₹12,00,000/-"])


def test_item_texts_include_values_quotes_and_warnings():
    evidence = [Evidence(chunk_id="d:0", quote="the rent is Rs 9,000")]
    extraction = Extraction(
        doc_id="d", section="legal",
        facts=[Fact(kind="amount", value="Rs 9,000", evidence=evidence)],
        warnings=[Warning(title="Late fee", explanation="high", level="High", evidence=evidence)],
        laws=[], coverage=Coverage(parts_read=1, parts_total=1,
                                   pages=[PageRange(page_start=1, page_end=1)]),
        kept_evidence=2, dropped_evidence=0, model="m", generated_at=datetime.now(timezone.utc))
    texts = item_texts(extraction)
    assert texts[0] == "Rs 9,000 the rent is Rs 9,000"
    assert texts[1].startswith("Late fee high")


def test_every_test_document_with_text_has_facts_to_check():
    sheets = load_factsheets()
    assert len(sheets) >= 20
    assert all(sheet["facts"] for sheet in sheets)


def test_matching_item_returns_the_item_that_found_the_fact():
    texts = ["Rs 9,000 the rent is Rs 9,000", "approved 96 air-jet looms for ₹48.60 crore"]
    assert matching_item("a total cost of ₹48.60 crore", texts) == texts[1]
    assert matching_item("a total cost of ₹49.60 crore", texts) is None


def test_offline_cache_never_calls_groq(tmp_path):
    llm = CachingLLM(tmp_path / "cache.json", "some-model", offline=True)
    with pytest.raises(LLMUnavailableError):
        llm.complete("system", "user")
    assert llm.calls == 0


def test_a_word_match_also_needs_the_small_numbers():
    """The false positive found by hand: the item has the words but not the 15 days."""
    fact = "within 15 (fifteen) days of the Licensee handing over possession"
    assert not fact_found(fact, ["Licensee hands over vacant possession of the Premises"])
    assert fact_found(fact, ["deposit refunded within 15 days of the Licensee handing over "
                             "possession"])


def test_number_words_count_as_digits():
    fact = "The first 6 (six) months of the licence period shall be a lock-in period"
    assert fact_found(fact, ["Early exit during the first six months of the lock-in period"])
    assert not fact_found(fact, ["Early exit during the first three months of the lock-in "
                                 "period"])


def test_numbers_in_reads_english_compounds_and_hindi_marathi_words():
    assert numbers_in(["twenty", "four", "months"]) >= {"24"}
    assert numbers_in(["06", "छह", "सहा", "दो", "दोन"]) == {"6", "2"}
    assert numbers_in(["48.60"]) == {"48.60"}


def test_a_distinctive_number_match_does_not_need_the_small_numbers():
    # The amount already identifies the fact; the item need not repeat "96 looms".
    assert fact_found("add 96 air-jet looms at a total cost of ₹48.60 crore",
                      ["₹48.60 crore at a total cost of ₹48.60 crore"])
