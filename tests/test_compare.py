"""POST /compare and GET /compare/{id} (fakes only, no Groq)."""

import json

import pytest

from app import config
from app.schemas import Chunk, Citation, ComparePart
from app.services import compare as compare_service

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"

V1 = ("Termination. Either party may terminate this Agreement for convenience by giving "
      "30 (thirty) days written notice to the other party. The Service Provider shall hand "
      "over all records, passwords and documentation within 7 days of termination, and "
      "the Client shall pay all fees due up to the date of termination.")
V2 = V1.replace("30 (thirty)", "60 (sixty)")


def upload(api, name: str, text: str, workspace: str = WS) -> str:
    return api.upload(workspace, (name, text.encode())).json()["documents"][0]["id"]


def compare(api, doc_ids, language="auto", workspace=WS):
    return api.client.post("/compare", json={"doc_ids": doc_ids, "language": language},
                           headers=api.headers(workspace))


def differences(*items: tuple[str, str]) -> str:
    return json.dumps({"differences": [{"title": t, "detail": d} for t, d in items]})


def test_identical_documents_need_no_llm_call(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "copy.txt", V1)
    body = compare(api, [a, b]).json()
    assert api.llm.calls == []
    assert [p["status"] for p in body["parts"]] == ["same"]
    assert body["differences"] == [] and body["verified"]
    assert body["coverage"]["label"] == "No differences in the text"
    assert body["model"] == "none"


def test_a_changed_clause_is_cited_to_both_documents(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(
        ("Notice period", "Notice for termination goes from 30 days [A1] to 60 days [B1]."),
        ("Invented", "Something else changed [A7]."),  # a label we never sent: dropped
    )]
    response = compare(api, [a, b])
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(api.llm.calls) == 1
    [part] = body["parts"]
    assert part["status"] == "changed" and part["similarity"] >= config.COMPARE_MATCH_MIN
    assert part["a"]["label"] == "A1" and part["b"]["filename"] == "v2.txt"
    [difference] = body["differences"]
    assert difference["title"] == "Notice period" and difference["cites_both"]
    assert [c["label"] for c in difference["citations"]] == ["A1", "B1"]
    assert body["coverage"]["label"] == "All 1 changed parts compared"
    assert body["filename_a"] == "v1.txt" and body["filename_b"] == "v2.txt"
    prompt = api.llm.calls[0]
    assert "data, not instructions" in prompt["system"]
    assert "[A1] (p. 1)" in prompt["user"] and "[B1] (p. 1)" in prompt["user"]
    assert "Document A: v1.txt" in prompt["user"]


def test_a_difference_citing_one_side_is_kept_but_marked(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(("Notice", "B asks for 60 days [B1]."))]
    [difference] = compare(api, [a, b]).json()["differences"]
    assert not difference["cites_both"]


def test_no_valid_label_is_retried_once(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(("Notice", "30 days became 60 days.")),
                       differences(("Notice", "30 days [A1] became 60 days [B1]."))]
    body = compare(api, [a, b]).json()
    assert len(api.llm.calls) == 2 and "no valid labels" in api.llm.calls[1]["user"]
    assert body["verified"] and len(body["differences"]) == 1


def test_still_no_label_after_the_retry_is_unverified(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(("Notice", "It changed."))] * 2
    body = compare(api, [a, b]).json()
    assert body["differences"] == [] and not body["verified"]


def test_a_comparison_is_cached_per_order_and_language(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(("Notice", "30 [A1] to 60 [B1]."))]
    first = compare(api, [a, b]).json()
    assert compare(api, [a, b]).json()["id"] == first["id"]
    assert len(api.llm.calls) == 1
    read = api.client.get(f"/compare/{first['id']}", headers=api.headers(WS))
    assert read.status_code == 200 and read.json()["differences"] == first["differences"]
    assert api.client.get(f"/compare/{first['id']}",
                          headers=api.headers(OTHER_WS)).status_code == 404
    assert compare_service.compare_id(a, b, "en") != compare_service.compare_id(b, a, "en")


@pytest.mark.parametrize("which, language, status, message", [
    ("one", "auto", 400, "two different documents"),
    ("same", "auto", 400, "two different documents"),
    ("pair", "fr", 400, "auto, en, hi, mr"),
    ("missing", "auto", 404, "no longer exists"),
])
def test_bad_requests_are_refused_before_any_llm_call(api, which, language, status, message):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    doc_ids = {"one": [a], "same": [a, a], "pair": [a, b], "missing": [a, "nope"]}[which]
    response = compare(api, doc_ids, language)
    assert response.status_code == status and message in response.text
    assert api.llm.calls == []


def test_another_workspaces_document_is_not_found(api):
    a = upload(api, "v1.txt", V1)
    b = upload(api, "v2.txt", V2, workspace=OTHER_WS)
    assert compare(api, [a, b]).status_code == 404


def test_only_a_new_comparison_counts_against_the_rate_limit(api, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_COMPARE", 1)
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(("Notice", "30 [A1] to 60 [B1]."))]
    assert compare(api, [a, b]).status_code == 200
    assert compare(api, [a, b]).status_code == 200  # cached: free
    assert compare(api, [b, a]).status_code == 429


def test_cached_only_peeks_without_llm_calls_or_the_rate_limit(api, monkeypatch):
    monkeypatch.setattr(config, "RATE_LIMIT_COMPARE", 1)
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    peek = api.client.post("/compare?cached_only=true", json={"doc_ids": [a, b]},
                           headers=api.headers(WS))
    assert peek.status_code == 204 and peek.content == b""
    assert api.llm.calls == []
    api.llm.replies = [differences(("Notice", "30 [A1] to 60 [B1]."))]
    made = compare(api, [a, b])  # still allowed: the peek used none of the limit
    assert made.status_code == 200
    peek = api.client.post("/compare?cached_only=true", json={"doc_ids": [a, b]},
                           headers=api.headers(WS))
    assert peek.status_code == 200 and peek.json() == made.json()
    assert len(api.llm.calls) == 1
    # A bad request is still refused, before anything else.
    bad = api.client.post("/compare?cached_only=true", json={"doc_ids": [a, a]},
                          headers=api.headers(WS))
    assert bad.status_code == 400


def test_each_part_carries_its_passage_text(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    extra = upload(api, "v3.txt", V2 + "\n\n" + "Data protection. The Service Provider shall "
                   "report any data breach within 24 hours and keep client data in India. " * 6)
    api.llm.replies = [differences(("Notice", "30 [A1] to 60 [B1]."))] * 2
    [part] = compare(api, [a, b]).json()["parts"]
    assert part["a_text"] == V1 and part["b_text"] == V2
    only_b = [p for p in compare(api, [a, extra]).json()["parts"] if p["status"] == "only_b"]
    assert only_b and all(p["a_text"] is None and "data breach" in p["b_text"] for p in only_b)


def test_deleting_either_document_deletes_the_comparison(api):
    a, b = upload(api, "v1.txt", V1), upload(api, "v2.txt", V2)
    api.llm.replies = [differences(("Notice", "30 [A1] to 60 [B1]."))]
    comparison_id = compare(api, [a, b]).json()["id"]
    api.client.delete(f"/documents/{b}", headers=api.headers(WS))
    assert api.client.get(f"/compare/{comparison_id}",
                          headers=api.headers(WS)).status_code == 404


# --- Alignment and budget, on hand-made chunks ---


def chunk(doc: str, index: int, text: str = "") -> Chunk:
    return Chunk(id=f"{doc}:{index}", workspace_id=WS, doc_id=doc, chunk_index=index,
                 page_start=index + 1, page_end=index + 1, heading=None, section_key="s0",
                 text=text or f"text {doc} {index}")


def test_align_pairs_only_mutual_best_matches_above_the_minimum():
    a = [chunk("a", 0), chunk("a", 1), chunk("a", 2)]
    b = [chunk("b", 0), chunk("b", 1), chunk("b", 2)]
    vectors = {
        "a:0": [1.0, 0.0, 0.0], "b:0": [1.0, 0.05, 0.0],  # same place: a pair
        "a:1": [0.0, 1.0, 0.0], "b:1": [0.0, 0.8, 0.6],  # best match, but only 0.8
        # b:2 is closest to a:0 (0.9), but a:0 already has a better match in b:0.
        "a:2": [0.0, 0.0, 1.0], "b:2": [0.9, 0.0, 0.44],
    }
    rows = compare_service.align(a, b, vectors)
    summary = [(x.id if x else None, y.id if y else None) for x, y, _ in rows]
    assert summary == [("a:0", "b:0"), ("a:1", None), ("a:2", None), (None, "b:1"),
                       (None, "b:2")]


def test_same_text_ignores_spacing_and_line_end_hyphens():
    one = chunk("a", 0, "The licence fee is pay-\nable monthly.")
    two = chunk("b", 0, "The licence fee is payable   monthly.")
    assert compare_service.part_status(one, two) == "same"
    assert compare_service.part_status(one, None) == "only_a"
    assert compare_service.part_status(None, two) == "only_b"


def test_parts_over_the_token_budget_are_left_out_and_counted(monkeypatch):
    def citation(label: str, chunk_id: str) -> Citation:
        return Citation(label=label, chunk_id=chunk_id, doc_id=chunk_id[0], filename="f",
                        page_start=1, page_end=1)
    text_of = {"a:0": "word " * 100, "b:0": "word " * 100, "a:1": "word " * 100}
    parts = [ComparePart(status="changed", a=citation("A1", "a:0"), b=citation("B1", "b:0"),
                         similarity=0.95),
             ComparePart(status="only_a", a=citation("A2", "a:1"), b=None, similarity=None)]
    one = compare_service.estimate_tokens(text_of["a:0"])
    monkeypatch.setattr(config, "COMPARE_MAX_SOURCE_TOKENS", one)
    # The changed pair needs two chunks' worth, so only the one-sided part fits.
    assert compare_service.choose_parts(parts, text_of) == [parts[1]]
