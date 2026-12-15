"""Retrieval: find the chunks most likely to answer a question.

The question is embedded the same way as the chunks (with e5's "query: " prefix), and
the vector store returns the closest chunks by cosine similarity, always filtered by
workspace. Phase 4 adds keyword search (BM25) next to this.
"""

from app import config
from app.services.embed import Embedder
from app.storage.base import SearchHit, VectorStore


def retrieve(
    question: str,
    workspace_id: str,
    embedder: Embedder,
    vector_store: VectorStore,
    doc_ids: list[str] | None = None,
) -> list[SearchHit]:
    """The top `config.TOP_K` chunks for the question, best first."""
    return vector_store.search(
        workspace_id, embedder.embed_query(question), config.TOP_K, doc_ids or None
    )


def is_relevant(hits: list[SearchHit]) -> bool:
    """True if the best chunk is similar enough to be worth asking the LLM about.

    Below the threshold the documents almost certainly don't cover the question, so we
    say "not found" without an LLM call: no cost, and no chance to make something up.
    """
    return bool(hits) and hits[0].similarity >= config.SIMILARITY_THRESHOLD
