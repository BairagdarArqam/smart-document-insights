"""Embeddings: turn text into vectors so similar meanings end up close together.

We use `intfloat/multilingual-e5-small`, which runs on a CPU and understands English,
Hindi and Marathi. e5 was trained with a prefix on every input: "passage: " for text we
store and "query: " for questions. Leaving the prefix out makes retrieval noticeably
worse, so the embedder adds it and callers never have to remember.

Tests use `FakeEmbedder` from tests/fakes.py instead, so they never download the model.
"""

from typing import Protocol

from app import config

PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "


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


class E5Embedder:
    """The real multilingual-e5-small model. Load it once at startup, never per request.

    Loading takes a few seconds and about 500 MB of memory, so `main.py` makes one
    instance when the app starts and every request shares it.
    """

    def __init__(self, model_name: str = config.EMBED_MODEL, model=None) -> None:
        if model is None:
            # Imported here, not at the top of the file: torch is a large optional
            # install ("ml" extra), and tests and CI must run without it.
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(model_name, device="cpu")
        dim = model.get_embedding_dimension()
        if dim != config.EMBED_DIM:
            # Fail at startup rather than when the vector store rejects a vector.
            raise ValueError(f"{model_name} makes {dim}-dim vectors, expected {config.EMBED_DIM}")
        self._model = model

    def _encode(self, texts: list[str]) -> list[list[float]]:
        # Normalised vectors have length 1, so cosine similarity is a plain dot product
        # and every score sits on the same scale as SIMILARITY_THRESHOLD.
        vectors = self._model.encode(
            texts,
            batch_size=config.EMBED_BATCH_SIZE,
            normalize_embeddings=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in vector] for vector in vectors]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        return self._encode([PASSAGE_PREFIX + text for text in texts])

    def embed_query(self, text: str) -> list[float]:
        return self._encode([QUERY_PREFIX + text])[0]
