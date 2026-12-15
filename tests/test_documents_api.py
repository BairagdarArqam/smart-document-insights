"""Tests for the /documents and /chunks endpoints, using the real test documents."""

from pathlib import Path

import pytest

from app import config
from eval.readback import normalise

DOCS = Path(__file__).parent.parent / "eval" / "docs"
WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"


def eval_file(name: str) -> tuple[str, bytes]:
    return name, (DOCS / name).read_bytes()


def test_batch_with_password_protected_and_blank_pdfs(api):
    response = api.upload(
        WS,
        eval_file("mutual_nda_kestrel_orbitline.pdf"),
        eval_file("salary_slip_protected.pdf"),
        eval_file("blank_two_pages.pdf"),
        eval_file("kirayanama_bhopal_hi.pdf"),
    )
    assert response.status_code == 200
    body = response.json()
    stored = {d["filename"]: d for d in body["documents"]}
    assert set(stored) == {"mutual_nda_kestrel_orbitline.pdf", "kirayanama_bhopal_hi.pdf"}
    assert stored["kirayanama_bhopal_hi.pdf"]["language"] == "hi"
    assert all(d["status"] == "ready" and d["chunk_count"] > 0 for d in stored.values())
    errors = {e["filename"]: e["message"] for e in body["errors"]}
    assert "password-protected" in errors["salary_slip_protected.pdf"]
    assert "no text" in errors["blank_two_pages.pdf"]
    # Failed files are not stored at all.
    listed = api.client.get("/documents", headers=api.headers(WS)).json()
    assert {d["filename"] for d in listed} == set(stored)


def test_clause_over_a_page_break_stays_in_one_chunk_with_its_page_range(api):
    yaml = pytest.importorskip("yaml")
    sheet = yaml.safe_load((DOCS.parent / "factsheets" / "legal_leave_licence_pune.yaml")
                           .read_text(encoding="utf-8"))
    block = next(b for b in sheet["blocks"] if b.get("cross_page_break"))
    clause = normalise(" ".join(block["paragraphs"]))

    response = api.upload(WS, eval_file("leave_and_licence_kothrud.pdf"))
    doc = response.json()["documents"][0]
    chunks = api.vector_store.get(WS, [f"{doc['id']}:{i}" for i in range(doc["chunk_count"])])
    holders = [c for c in chunks if clause in normalise(c.text)]
    assert len(holders) == 1, "the whole clause should sit in one chunk"
    # The page range make_docs.py measured in the PDF, recorded in manifest.json.
    assert (holders[0].page_start, holders[0].page_end) == (2, 3)


def test_list_and_delete_only_see_the_callers_workspace(api):
    mine = api.upload(WS, ("a.txt", b"The rent is Rs 9,000.")).json()["documents"][0]
    theirs = api.upload(OTHER_WS, ("b.txt", b"The fee is Rs 7,000.")).json()["documents"][0]

    listed = api.client.get("/documents", headers=api.headers(WS)).json()
    assert [d["id"] for d in listed] == [mine["id"]]

    # Deleting another workspace's document looks exactly like "not found".
    response = api.client.delete(f"/documents/{theirs['id']}", headers=api.headers(WS))
    assert response.status_code == 404
    assert api.meta_store.get_document(OTHER_WS, theirs["id"]) is not None


def test_delete_removes_the_document_and_its_chunks(api):
    doc = api.upload(WS, ("a.txt", b"The rent is Rs 9,000.")).json()["documents"][0]
    response = api.client.delete(f"/documents/{doc['id']}", headers=api.headers(WS))
    assert response.status_code == 204
    assert api.client.get("/documents", headers=api.headers(WS)).json() == []
    assert api.vector_store.get(WS, [f"{doc['id']}:0"]) == []
    again = api.client.delete(f"/documents/{doc['id']}", headers=api.headers(WS))
    assert again.status_code == 404


def test_too_many_files_is_refused(api, monkeypatch):
    monkeypatch.setattr(config, "MAX_FILES_PER_UPLOAD", 2)
    response = api.upload(WS, ("a.txt", b"a"), ("b.txt", b"b"), ("c.txt", b"c"))
    assert response.status_code == 400
    assert response.text == "Please upload at most 2 files at a time."


def test_upload_needs_a_workspace(api):
    response = api.client.post("/documents", files=[("files", ("a.txt", b"text"))])
    assert response.status_code == 400


def test_upload_rate_limit(api):
    # The `api` fixture gives each test a fresh limiter, so the count starts at zero.
    for _ in range(config.RATE_LIMIT_UPLOAD):
        assert api.upload(WS, ("a.txt", b"Some text.")).status_code == 200
    response = api.upload(WS, ("a.txt", b"Some text."))
    assert response.status_code == 429


def test_passage_with_neighbours_and_page_label(api):
    text = "\n\n".join(f"Paragraph {i}. " + "word " * 230 for i in range(4))
    doc = api.upload(WS, ("long.txt", text.encode())).json()["documents"][0]
    assert doc["chunk_count"] >= 3
    response = api.client.get(f"/chunks/{doc['id']}:1", headers=api.headers(WS))
    assert response.status_code == 200
    passage = response.json()
    assert passage["filename"] == "long.txt" and passage["page_label"] == "p. 1"
    assert passage["previous_text"] and passage["next_text"]
    # Another workspace can't read it.
    other = api.client.get(f"/chunks/{doc['id']}:1", headers=api.headers(OTHER_WS))
    assert other.status_code == 404
