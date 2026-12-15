"""Hybrid search: BM25 keyword search merged with vector search by reciprocal rank fusion."""

import pytest

from app import config
from app.services import retrieve as retrieve_module
from app.services.retrieve import (is_relevant, keyword_search, retrieve, rrf_merge,
                                   tokenize)
from app.storage.base import SearchHit
from tests.conftest import make_chunk
from tests.fakes import FakeEmbedder, InMemoryVectorStore

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"

# Enough chunks that BM25's "rare word" weighting works as in a real library.
FILLER = [
    "the parties agree to the terms set out in this agreement",
    "payment shall be made by bank transfer within thirty days",
    "this agreement is governed by the laws of India",
    "notices must be sent in writing to the registered office",
    "the supplier shall keep all information confidential",
    "either party may end the agreement with written notice",
]
CLAUSE = "7.2 The service fee of Rs 5,00,000 is payable in two instalments."


@pytest.fixture
def store():
    """Workspace WS: doc "a" (filler) and doc "b" (the clause). OTHER_WS: a copy of the clause."""
    store, embedder = InMemoryVectorStore(), FakeEmbedder()
    chunks = [make_chunk(WS, "a", i, text) for i, text in enumerate(FILLER)]
    chunks += [make_chunk(WS, "b", 0, CLAUSE), make_chunk(OTHER_WS, "c", 0, CLAUSE)]
    store.add(chunks, embedder.embed_passages([c.text for c in chunks]))
    return store


def hit(chunk_id: str, similarity: float) -> SearchHit:
    doc_id, index = chunk_id.split(":")
    return SearchHit(chunk=make_chunk(WS, doc_id, int(index), chunk_id), similarity=similarity)


# --- Tokenizer ---


def test_tokenize_keeps_clause_numbers_and_amounts_whole():
    assert tokenize("Clause 7.2: pay Rs. 5,00,000 EBITDA") == [
        "clause", "7.2", "pay", "rs", "500000", "ebitda"]


def test_tokenize_matches_devanagari_digits_and_any_grouping():
    assert tokenize("₹१२,००,०००") == tokenize("Rs 12,00,000")[1:] == tokenize("1200000")


def test_tokenize_keeps_devanagari_words_whole_with_their_matras():
    assert tokenize("एकूण कायमस्वरूपी पोटगी।") == ["एकूण", "कायमस्वरूपी", "पोटगी"]


# --- Keyword search ---


def test_keyword_search_finds_the_exact_clause_number(store):
    hits = keyword_search("What does clause 7.2 say?", WS, store, top_k=3)
    assert hits[0].chunk.id == "b:0"
    assert hits[0].similarity == 0.0  # keyword hits carry no vector score


def test_keyword_search_finds_an_amount_written_another_way(store):
    assert keyword_search("Is the fee 500000?", WS, store, top_k=1)[0].chunk.id == "b:0"


def test_keyword_search_never_leaves_the_workspace(store):
    hits = keyword_search("clause 7.2 service fee", WS, store, top_k=10)
    assert {h.chunk.workspace_id for h in hits} == {WS}
    assert keyword_search("clause 7.2", "33333333-3333-3333-3333-333333333333", store, 10) == []


def test_keyword_search_respects_ticked_documents(store):
    assert keyword_search("clause 7.2 service fee", WS, store, 10, doc_ids=["a"]) == []
    hits = keyword_search("agreement notice", WS, store, 10, doc_ids=["a"])
    assert hits and {h.chunk.doc_id for h in hits} == {"a"}


def test_keyword_search_leaves_out_chunks_with_no_shared_word(store):
    assert keyword_search("zebra giraffe", WS, store, 10) == []
    assert keyword_search("", WS, store, 10) == []


# --- Reciprocal rank fusion ---


def test_rrf_puts_a_chunk_found_by_both_lists_first():
    vector = [hit("d:1", 0.85), hit("d:2", 0.80)]
    keyword = [hit("d:3", 0.0), hit("d:2", 0.0)]
    merged = rrf_merge([vector, keyword], top_k=8)
    assert [h.chunk.id for h in merged] == ["d:2", "d:1", "d:3"]


def test_rrf_keeps_the_vector_similarity_of_a_chunk_found_by_both():
    merged = rrf_merge([[hit("d:1", 0.85)], [hit("d:1", 0.0)]], top_k=8)
    assert merged[0].similarity == 0.85


def test_rrf_ties_keep_the_first_list_first_and_respect_top_k():
    merged = rrf_merge([[hit("d:1", 0.85)], [hit("d:9", 0.0)]], top_k=8)
    assert [h.chunk.id for h in merged] == ["d:1", "d:9"]
    many = [hit(f"d:{i}", 0.8) for i in range(10)]
    assert len(rrf_merge([many, many[::-1]], top_k=3)) == 3


def test_rrf_uses_one_over_k_plus_rank(monkeypatch):
    # With k = 0: d:1 scores 1/1, d:2 scores 1/2 + 1/1 = 1.5, so d:2 wins.
    monkeypatch.setattr(config, "RRF_K", 0)
    merged = rrf_merge([[hit("d:1", 0.9), hit("d:2", 0.8)], [hit("d:2", 0.0)]], top_k=8)
    assert [h.chunk.id for h in merged] == ["d:2", "d:1"]


# --- retrieve(): hybrid on and off ---


@pytest.fixture
def vector_misses_the_clause(monkeypatch, store):
    """Vector search returns only filler, as e5 can do for an exact clause number."""
    monkeypatch.setattr(config, "TOP_K", 3)

    def fake_search(workspace_id, query_embedding, top_k, doc_ids=None):
        return [hit("a:0", 0.80), hit("a:1", 0.79), hit("a:2", 0.78)][:top_k]

    monkeypatch.setattr(store, "search", fake_search)
    return store


def test_hybrid_adds_the_keyword_match_that_vector_search_missed(vector_misses_the_clause):
    hits = retrieve("clause 7.2", WS, FakeEmbedder(), vector_misses_the_clause, hybrid=True)
    assert "b:0" in [h.chunk.id for h in hits]
    assert len(hits) == 3


def test_hybrid_off_is_plain_vector_search(vector_misses_the_clause, monkeypatch):
    def no_listing(*args, **kwargs):
        raise AssertionError("keyword search must not run when hybrid is off")

    monkeypatch.setattr(vector_misses_the_clause, "list_chunks", no_listing)
    hits = retrieve("clause 7.2", WS, FakeEmbedder(), vector_misses_the_clause, hybrid=False)
    assert [h.chunk.id for h in hits] == ["a:0", "a:1", "a:2"]


def test_hybrid_follows_the_setting(vector_misses_the_clause, monkeypatch):
    monkeypatch.setattr(config, "ENABLE_HYBRID", False)
    assert "b:0" not in [h.chunk.id for h in
                         retrieve("clause 7.2", WS, FakeEmbedder(), vector_misses_the_clause)]
    monkeypatch.setattr(config, "ENABLE_HYBRID", True)
    assert "b:0" in [h.chunk.id for h in
                     retrieve("clause 7.2", WS, FakeEmbedder(), vector_misses_the_clause)]


def test_hybrid_is_on_by_default():
    assert config.ENABLE_HYBRID is True


def test_hybrid_respects_ticked_documents(store):
    hits = retrieve("clause 7.2 service fee", WS, FakeEmbedder(), store, doc_ids=["a"],
                    hybrid=True)
    assert {h.chunk.doc_id for h in hits} == {"a"}


def test_with_translations_keyword_search_uses_every_version(store, monkeypatch):
    seen = {}
    real = retrieve_module.keyword_search

    def spy(query, workspace_id, vector_store, top_k, doc_ids=None):
        seen["query"], seen["doc_ids"] = query, doc_ids
        return real(query, workspace_id, vector_store, top_k, doc_ids)

    monkeypatch.setattr(retrieve_module, "keyword_search", spy)
    routes = [("service fee", ["a"]), ("सेवा शुल्क", ["b"])]
    retrieve("service fee", WS, FakeEmbedder(), store, routes=routes, hybrid=True)
    assert seen == {"query": "service fee सेवा शुल्क", "doc_ids": ["a", "b"]}


# --- The threshold still looks only at the vector score ---


def test_a_keyword_only_match_cannot_pass_the_threshold(vector_misses_the_clause, monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.9)
    hits = retrieve("clause 7.2", WS, FakeEmbedder(), vector_misses_the_clause, hybrid=True)
    assert "b:0" in [h.chunk.id for h in hits]  # found by keywords ...
    assert not is_relevant(hits)  # ... but the best vector score (0.80) is below 0.9


def test_the_best_vector_hit_survives_the_merge(vector_misses_the_clause, monkeypatch):
    monkeypatch.setattr(config, "TOP_K", 2)
    hits = retrieve("clause 7.2", WS, FakeEmbedder(), vector_misses_the_clause, hybrid=True)
    assert max(h.similarity for h in hits) == 0.80


# --- Through /ask ---


def test_ask_never_cites_another_workspaces_keyword_match(api, monkeypatch):
    monkeypatch.setattr(config, "SIMILARITY_THRESHOLD", 0.0)
    api.upload(OTHER_WS, ("secret.txt", b"Clause 7.2: the secret fee is Rs 9,99,999."))
    api.upload(WS, ("mine.txt", b"The rent is due on the fifth of every month."))
    api.llm.replies = ["NOT_FOUND"] * 2
    api.client.post("/ask", json={"question": "What does clause 7.2 say about the fee?"},
                    headers=api.headers(WS))
    prompts = " ".join(call["user"] for call in api.llm.calls)
    assert "9,99,999" not in prompts
