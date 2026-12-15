"""Contract tests run against both InMemoryVectorStore and ChromaVectorStore."""

import pytest

from tests.conftest import make_chunk

TEXTS = {
    "a:0": "the tenant shall pay rent on the fifth day of every month",
    "a:1": "either party may terminate this agreement with thirty days notice",
    "b:0": "quarterly revenue grew twelve percent while debt declined",
}


@pytest.fixture
def filled_store(vector_store, embedder):
    """Workspace ws1 holds documents a and b. Workspace ws2 holds a copy of doc a."""
    chunks = [make_chunk("ws1", cid.split(":")[0], int(cid[-1]), t) for cid, t in TEXTS.items()]
    other = make_chunk("ws2", "a2", 0, TEXTS["a:0"])
    all_chunks = chunks + [other]
    vector_store.add(all_chunks, embedder.embed_passages([c.text for c in all_chunks]))
    return vector_store


def test_search_finds_the_matching_chunk_first(filled_store, embedder):
    hits = filled_store.search("ws1", embedder.embed_query("when must the tenant pay rent"), 3)
    assert hits[0].chunk.id == "a:0"
    # Most similar first.
    assert [h.similarity for h in hits] == sorted((h.similarity for h in hits), reverse=True)


def test_identical_text_has_similarity_one(filled_store, embedder):
    hits = filled_store.search("ws1", embedder.embed_query(TEXTS["b:0"]), 1)
    assert hits[0].similarity == pytest.approx(1.0, abs=1e-4)


def test_search_respects_top_k(filled_store, embedder):
    assert len(filled_store.search("ws1", embedder.embed_query("rent"), 2)) == 2


def test_search_never_returns_another_workspace(filled_store, embedder):
    hits = filled_store.search("ws2", embedder.embed_query("revenue debt terminate rent"), 10)
    assert {h.chunk.workspace_id for h in hits} == {"ws2"}
    assert filled_store.search("nobody", embedder.embed_query("rent"), 10) == []


def test_search_can_be_limited_to_some_documents(filled_store, embedder):
    hits = filled_store.search("ws1", embedder.embed_query("rent"), 10, doc_ids=["b"])
    assert {h.chunk.doc_id for h in hits} == {"b"}


def test_chunk_fields_survive_the_round_trip(filled_store, embedder):
    hit = filled_store.search("ws1", embedder.embed_query(TEXTS["a:1"]), 1)[0]
    assert hit.chunk == make_chunk("ws1", "a", 1, TEXTS["a:1"])


def test_page_range_survives_the_round_trip(vector_store, embedder):
    chunk = make_chunk("ws1", "d", 0, "a clause that runs onto the next page", 3, 4)
    vector_store.add([chunk], embedder.embed_passages([chunk.text]))
    assert vector_store.get("ws1", ["d:0"]) == [chunk]


def test_get_returns_chunks_in_requested_order(filled_store):
    chunks = filled_store.get("ws1", ["b:0", "a:0"])
    assert [c.id for c in chunks] == ["b:0", "a:0"]


def test_get_skips_ids_from_another_workspace(filled_store):
    assert filled_store.get("ws2", ["a:0", "a2:0"])[0].id == "a2:0"
    assert len(filled_store.get("ws2", ["a:0", "a2:0"])) == 1


def test_delete_doc_removes_only_that_document(filled_store, embedder):
    filled_store.delete_doc("ws1", "a")
    hits = filled_store.search("ws1", embedder.embed_query("rent"), 10)
    assert {h.chunk.doc_id for h in hits} == {"b"}
    # The copy in ws2 is untouched.
    assert filled_store.get("ws2", ["a2:0"])


def test_delete_workspace_leaves_other_workspaces(filled_store, embedder):
    filled_store.delete_workspace("ws1")
    assert filled_store.search("ws1", embedder.embed_query("rent"), 10) == []
    assert len(filled_store.search("ws2", embedder.embed_query("rent"), 10)) == 1


def test_list_chunks_returns_only_this_workspace_and_these_documents(filled_store):
    assert [c.id for c in filled_store.list_chunks("ws1")] == ["a:0", "a:1", "b:0"]
    assert [c.id for c in filled_store.list_chunks("ws1", ["b"])] == ["b:0"]
    assert [c.id for c in filled_store.list_chunks("ws2")] == ["a2:0"]
    assert filled_store.list_chunks("nobody") == []


def test_get_embeddings_returns_stored_vectors_for_this_workspace_only(filled_store, embedder):
    vectors = filled_store.get_embeddings("ws1", ["a:0", "b:0", "a2:0"])
    assert set(vectors) == {"a:0", "b:0"}  # a2:0 belongs to ws2
    expected = embedder.embed_passages([TEXTS["a:0"]])[0]
    assert vectors["a:0"] == pytest.approx(expected, abs=1e-6)
    assert filled_store.get_embeddings("ws1", []) == {}
