"""The financial section pack: fact kinds, red-flag keywords and the report template
(fakes only, no Groq)."""

import json

import pytest

from app import config
from app.sections import get_pack
from app.services.overview import extract_document
from app.services.rank import keyword_density
from tests.conftest import make_chunk, make_document
from tests.fakes import FakeLLM

WS = "11111111-1111-1111-1111-111111111111"

RESULTS = (
    "The Board recommended a final dividend of Rs 6.00 per equity share of Rs 10 each.\n"
    "The new Ratlam plant, with a capacity of 12 tonnes per day, started production in July 2025.\n"
    "| Particulars | Q2 FY26 | Q2 FY25 |\n| --- | --- | --- |\n| Revenue from operations | 745.05 | 702.10 |\n"
    "A demand of Rs 4.37 crore was raised by the GST authorities; the company has appealed.")


def chunks():
    return [make_chunk(WS, "fin", 0, RESULTS)]


def test_the_map_prompt_asks_for_the_financial_kinds_and_no_acts():
    llm = FakeLLM(['{"facts": []}'])
    extract_document(make_document(WS, "fin"), chunks(), [], get_pack("financial"), llm)
    system = llm.calls[0]["system"]
    for kind in ("metric", "dividend", "operations", "cost", "debt", "liability"):
        assert kind in system
    assert "tax demands" in system and "write-downs" in system
    for headline in ("revenue", "EBITDA and its margin", "net profit", "EPS",
                     "the security with its value"):
        assert headline in system
    assert "contract_act_1872" not in system


def test_financial_facts_keep_their_kind_and_their_checked_quotes():
    reply = json.dumps({"facts": [
        {"kind": "dividend", "value": "Rs 6.00 per share", "source": "S1",
         "quote": "a final dividend of Rs 6.00 per equity share of Rs 10 each."},
        {"kind": "operations", "value": "Ratlam plant, 12 tonnes per day", "source": "S1",
         "quote": "Ratlam plant, with a capacity of 12 tonnes per day"},
        {"kind": "liability", "value": "GST demand Rs 4.37 crore", "source": "S1",
         "quote": "A demand of Rs 4.37 crore was raised by the GST authorities"},
        {"kind": "metric", "value": "Revenue 745.05", "source": "S1",
         "quote": "Revenue from operations 745.05"},  # a table row copied without bars
        {"kind": "rating", "value": "AA", "source": "S1", "quote": "the company has appealed"},
    ]})
    extraction = extract_document(make_document(WS, "fin"), chunks(), [], get_pack("financial"),
                                  FakeLLM([reply]))
    assert [f.kind for f in extraction.facts] == ["dividend", "operations", "liability",
                                                  "metric", "other"]
    assert extraction.dropped_evidence == 0


def test_red_flag_words_raise_signal_k_in_english_hindi_and_marathi():
    keywords = get_pack("financial").keywords
    calm = "Revenue from operations grew 7.6% and the new plant ran at full capacity."
    for risky in ("Inventory was written down and a tax demand is under dispute.",
                  "कंपनी को घाटा हुआ और ब्याज का बकाया बढ़ा।",
                  "कंपनीला तोटा झाला आणि व्याज थकबाकी वाढली."):
        assert keyword_density(risky, keywords) > keyword_density(calm, keywords) == 0


@pytest.fixture
def financial_doc(api) -> str:
    text = (RESULTS + "\nThe term loan of Rs 85 lakh carries interest at 10.40% per annum "
            "and is repaid in 78 monthly instalments.").encode()
    return api.upload(WS, ("results.txt", text)).json()["documents"][0]["id"]


def test_the_financial_report_template_is_listed_and_writes_cited_parts(api, financial_doc,
                                                                        monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.0)  # fake embedder scores are low
    [financial] = [s for s in api.client.get("/sections").json() if s["key"] == "financial"]
    [template] = financial["report_templates"]
    titles = [h["title"] for h in template["headings"]]
    assert template["id"] == "financial.financial_review"
    assert titles == ["Revenue and profit", "Margins and costs", "Operations and capital spending",
                      "Dividends", "Debt and borrowings", "Red flags and contingent liabilities"]
    assert len(financial["starter_questions"]) == 5

    api.llm.replies = [json.dumps({"parts": {
        "4": "A final dividend of Rs 6.00 per share is recommended [S1].",
        "5": "The term loan carries 10.40% interest [S1].",
    }})]
    response = api.client.post("/reports", json={"doc_ids": [financial_doc],
                                                 "template": template["id"]},
                               headers=api.headers(WS))
    assert response.status_code == 200, response.text
    sections = {s["title"]: s for s in response.json()["sections"]}
    assert sections["Dividends"]["verified"] and sections["Debt and borrowings"]["verified"]
    assert sections["Revenue and profit"]["not_found"]  # the LLM wrote nothing for it
    assert "## Red flags and contingent liabilities" in response.json()["markdown"]
