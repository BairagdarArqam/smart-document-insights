"""scripts/dev_frontend.py's stub LLM: its replies must pass the server's checks, so the
frontend can be built without Groq. Runs the real services with the stub (fakes otherwise)."""

import importlib.util
from pathlib import Path

import pytest

from app import config
from tests.test_compare import V1, V2, upload
from tests.test_reports import NOTICE, WS

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "dev_frontend.py"


def load_stub():
    spec = importlib.util.spec_from_file_location("dev_frontend", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.StubLLM(fail=False, delay=0)


@pytest.fixture
def stub_api(api, monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.0)  # fake embedder scores are low
    api.llm = load_stub()
    return api


def test_the_stub_writes_a_report_with_checked_citations_and_one_not_found(stub_api):
    doc = stub_api.upload(WS, ("notice.txt", NOTICE)).json()["documents"][0]["id"]
    response = stub_api.client.post("/reports", json={"doc_ids": [doc], "template": "general.summary"},
                                    headers=stub_api.headers(WS))
    assert response.status_code == 200, response.text
    sections = response.json()["sections"]
    assert sections[-1]["not_found"]
    written = [s for s in sections if not s["not_found"]]
    assert written and all(s["verified"] and s["citations"] for s in written)


def test_the_stub_lists_a_cited_difference_for_each_changed_part(stub_api):
    a, b = upload(stub_api, "v1.txt", V1), upload(stub_api, "v2.txt", V2)
    response = stub_api.client.post("/compare", json={"doc_ids": [a, b]},
                                    headers=stub_api.headers(WS))
    assert response.status_code == 200, response.text
    body = response.json()
    [difference] = body["differences"]
    assert body["verified"] and difference["cites_both"]
    assert [c["label"] for c in difference["citations"]] == ["A1", "B1"]
    assert body["parts"][0]["a_text"] == V1 and body["parts"][0]["b_text"] == V2
    peek = stub_api.client.post("/compare?cached_only=true", json={"doc_ids": [a, b]},
                                headers=stub_api.headers(WS))
    assert peek.status_code == 200 and peek.json()["id"] == body["id"]
