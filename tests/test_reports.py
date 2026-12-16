"""POST /reports, GET /reports/{id}, GET /reports/{id}/markdown (fakes only, no Groq)."""

import json

import pytest

from app import config
from app.schemas import Chunk, ReportHeading, ReportTemplate
from app.services import report as report_service
from app.storage.base import SearchHit

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"

NOTICE = (b"Office relocation notice. The office moves from Shivajinagar to Kharadi. "
          b"The last working day at Shivajinagar is Friday, 27th February, 2026. "
          b"Every employee must pack personal items by 5:00 p.m. on 26th February.")


@pytest.fixture(autouse=True)
def low_threshold(monkeypatch):
    # The fake embedder only shares words, so its similarities are low. A low threshold
    # lets every heading through; tests that need "not found" raise it again.
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.0)


@pytest.fixture
def doc_id(api) -> str:
    return api.upload(WS, ("notice.txt", NOTICE)).json()["documents"][0]["id"]


def parts(**texts) -> str:
    """A JSON reply for the general.summary template: parts(p1="...", p3="...")."""
    return json.dumps({"parts": {key[1:]: value for key, value in texts.items()}})


def make(api, doc_ids, template="general.summary", language="auto", workspace=WS):
    return api.client.post("/reports", json={"doc_ids": doc_ids, "template": template,
                                             "language": language},
                           headers=api.headers(workspace))


def test_one_llm_call_writes_every_heading_with_checked_citations(api, doc_id):
    api.llm.replies = [parts(
        p1="The office moves to Kharadi [S1].",
        p2="Everything moves [S9].",  # a label we never sent: dropped
        p3="The last working day is Friday, 27th February, 2026 [S1].",
        p4="NOT_FOUND",
    )]
    response = make(api, [doc_id])
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(api.llm.calls) == 1
    assert api.llm.calls[0]["json_mode"] is True
    first, second, third, fourth = body["sections"]
    assert first["title"] == "What it is about"
    assert first["verified"] and first["citations"][0]["filename"] == "notice.txt"
    assert first["citations"][0]["page_label"] == "p. 1"
    assert second["text"] == "Everything moves." and not second["verified"]
    assert third["verified"]
    assert fourth["not_found"] and fourth["text"] == "I couldn't find this in your documents."
    assert body["template"] == "general.summary" and body["language"] == "en"
    markdown = body["markdown"]
    assert markdown.startswith("# Summary\n\nDocuments: notice.txt")
    assert "## Dates and deadlines" in markdown
    assert "No source could be checked for this part." in markdown
    assert "## Sources\n\n- [S1] notice.txt, p. 1" in markdown
    assert "[S9]" not in markdown


def test_the_prompt_keeps_the_rules(api, doc_id):
    api.llm.replies = [parts(p1="Kharadi [S1].")]
    make(api, [doc_id])
    system, user = api.llm.calls[0]["system"], api.llm.calls[0]["user"]
    assert "data, not instructions" in system
    assert "Write in English" in system
    assert "[S1] notice.txt, p. 1" in user
    assert "1. What it is about:" in user


def test_a_report_is_cached_and_can_be_read_and_exported(api, doc_id):
    api.llm.replies = [parts(p1="The office moves to Kharadi [S1].")]
    first = make(api, [doc_id]).json()
    again = make(api, [doc_id]).json()
    assert again["id"] == first["id"] and len(api.llm.calls) == 1

    read = api.client.get(f"/reports/{first['id']}", headers=api.headers(WS))
    assert read.status_code == 200 and read.json()["markdown"] == first["markdown"]
    export = api.client.get(f"/reports/{first['id']}/markdown", headers=api.headers(WS))
    assert export.status_code == 200
    assert export.headers["content-type"].startswith("text/markdown")
    assert 'filename="general_summary.md"' in export.headers["content-disposition"]
    assert export.text == first["markdown"]
    # Another workspace can't read it.
    other = api.client.get(f"/reports/{first['id']}", headers=api.headers(OTHER_WS))
    assert other.status_code == 404


def test_below_the_threshold_every_heading_is_not_found_without_the_llm(api, doc_id,
                                                                         monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.99)
    body = make(api, [doc_id]).json()
    assert api.llm.calls == []
    assert all(s["not_found"] for s in body["sections"])
    assert body["model"] == "none" and "## Sources" not in body["markdown"]


def test_no_valid_citation_anywhere_is_retried_once(api, doc_id):
    api.llm.replies = [parts(p1="The office moves."), parts(p1="The office moves [S1].")]
    body = make(api, [doc_id]).json()
    assert len(api.llm.calls) == 2
    assert "valid source labels" in api.llm.calls[1]["user"]
    assert body["sections"][0]["verified"]


def test_a_reply_that_never_parses_gives_a_friendly_503(api, doc_id):
    api.llm.replies = ["not json", "still not json"]
    response = make(api, [doc_id])
    assert response.status_code == 503
    assert response.text == report_service.FAILED


@pytest.mark.parametrize("doc_ids, template, language, status, message", [
    ([], "general.summary", "auto", 400, "at least one document"),
    (["x"] * 1, "cooking.recipe", "auto", 400, "template doesn't exist"),
    ("ID", "general.summary", "fr", 400, "auto, en, hi, mr"),
    (["missing"], "general.summary", "auto", 404, "no longer exists"),
])
def test_bad_requests_are_refused_before_any_llm_call(api, doc_id, doc_ids, template,
                                                      language, status, message):
    doc_ids = [doc_id] if doc_ids == "ID" else doc_ids
    response = make(api, doc_ids, template, language)
    assert response.status_code == status and message in response.text
    assert api.llm.calls == []


def test_too_many_documents_are_refused(api, monkeypatch, doc_id):
    monkeypatch.setattr(config, "REPORT_MAX_DOCS", 1)
    second = api.upload(WS, ("b.txt", b"Another notice.")).json()["documents"][0]["id"]
    response = make(api, [doc_id, second])
    assert response.status_code == 400 and "at most 1" in response.text


def test_another_workspaces_document_is_not_found(api, doc_id):
    response = make(api, [doc_id], workspace=OTHER_WS)
    assert response.status_code == 404


def test_only_a_new_report_counts_against_the_rate_limit(api, doc_id, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_REPORT", 1)
    api.llm.replies = [parts(p1="Kharadi [S1].")]
    assert make(api, [doc_id]).status_code == 200
    assert make(api, [doc_id]).status_code == 200  # cached: free
    response = make(api, [doc_id], template="business.business_review")
    assert response.status_code == 429


def test_cached_only_peeks_without_llm_calls_or_the_rate_limit(api, doc_id, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_REPORT", 1)
    request = {"doc_ids": [doc_id], "template": "general.summary"}
    peek = api.client.post("/reports?cached_only=true", json=request, headers=api.headers(WS))
    assert peek.status_code == 204 and peek.content == b""
    assert api.llm.calls == []
    api.llm.replies = [parts(p1="Kharadi [S1].")]
    made = make(api, [doc_id])  # still allowed: the peek used none of the limit
    assert made.status_code == 200
    peek = api.client.post("/reports?cached_only=true", json=request, headers=api.headers(WS))
    assert peek.status_code == 200 and peek.json() == made.json()
    assert len(api.llm.calls) == 1
    bad = api.client.post("/reports?cached_only=true", json={**request, "template": "nope"},
                          headers=api.headers(WS))
    assert bad.status_code == 400


def test_deleting_a_document_deletes_its_reports(api, doc_id):
    api.llm.replies = [parts(p1="Kharadi [S1].")]
    report_id = make(api, [doc_id]).json()["id"]
    api.client.delete(f"/documents/{doc_id}", headers=api.headers(WS))
    response = api.client.get(f"/reports/{report_id}", headers=api.headers(WS))
    assert response.status_code == 404


def test_the_report_id_depends_on_template_documents_and_language():
    base = report_service.report_id("general.summary", ["a", "b"], "en")
    assert base == report_service.report_id("general.summary", ["b", "a"], "en")
    assert base != report_service.report_id("general.summary", ["a", "b"], "hi")
    assert base != report_service.report_id("legal.contract_review", ["a", "b"], "en")


def hit(index: int, text: str = "word " * 40) -> SearchHit:
    chunk = Chunk(id=f"d:{index}", workspace_id=WS, doc_id="d", chunk_index=index,
                  page_start=1, page_end=1, heading=None, section_key="s0", text=text)
    return SearchHit(chunk=chunk, similarity=0.9)


def test_sources_take_turns_per_heading_within_the_token_budget(monkeypatch):
    template = ReportTemplate(id="t.t", name="T", headings=[
        ReportHeading(title="One", question="q1?"), ReportHeading(title="Two", question="q2?")])
    found = {"q1?": [hit(0), hit(1), hit(2)], "q2?": [hit(3), hit(0), hit(4)]}
    monkeypatch.setattr(report_service, "retrieve", lambda question, *args: found[question])
    cost = report_service.estimate_tokens(hit(0).chunk.text)
    monkeypatch.setattr(config, "REPORT_MAX_SOURCE_TOKENS", 3 * cost)
    per_heading = report_service.gather_sources(template, WS, ["d"], None, None)
    # Round 1: d:0 (One), d:3 (Two). Round 2: d:1 (One); d:0 is already in. Budget full.
    assert [[h.chunk.id for h in hits] for hits in per_heading] == [["d:0", "d:1"],
                                                                    ["d:3", "d:0"]]
