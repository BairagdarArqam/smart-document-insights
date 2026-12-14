"""Embeddings.

Phase 0 has only the interface. The real multilingual-e5-small model arrives in
Phase 1. Tests use `FakeEmbedder` from tests/fakes.py.
"""

from typing import Protocol


class Embedder(Protocol):
    """Anything that turns text into vectors of length `config.EMBED_DIM`.

    e5 needs different prefixes for stored text and for questions, which is why there
    are two methods instead of one.
    """

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        """Embed document chunks (e5 prefix: "passage: ")."""
        ...

    def embed_query(self, text: str) -> list[float]:
        """Embed a user question (e5 prefix: "query: ")."""
        ...
