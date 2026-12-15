"""Tests for services/embed.py without the real model.

`E5Embedder` takes a stand-in model, so we can check the prefixes and settings it sends
to sentence-transformers without downloading anything or installing torch.
"""

import subprocess
import sys

import pytest

from app import config
from app.services.embed import E5Embedder


class RecordingModel:
    """Looks like a SentenceTransformer: remembers each encode() call."""

    def __init__(self, dim: int = config.EMBED_DIM) -> None:
        self.dim = dim
        self.calls: list[dict] = []

    def get_embedding_dimension(self) -> int:
        return self.dim

    def encode(self, texts, **settings):
        self.calls.append({"texts": list(texts), **settings})
        # The real model returns a numpy array; plain lists behave the same here.
        return [[0.5] * self.dim for _ in texts]


def test_passages_get_the_passage_prefix():
    model = RecordingModel()
    E5Embedder(model=model).embed_passages(["rent is due", "किराया देय है"])
    assert model.calls[0]["texts"] == ["passage: rent is due", "passage: किराया देय है"]


def test_query_gets_the_query_prefix_and_returns_one_vector():
    model = RecordingModel()
    vector = E5Embedder(model=model).embed_query("when is rent due?")
    assert model.calls[0]["texts"] == ["query: when is rent due?"]
    assert len(vector) == config.EMBED_DIM
    assert all(isinstance(x, float) for x in vector)


def test_vectors_are_normalised_and_batched():
    # Normalised vectors keep similarity scores on the scale of SIMILARITY_THRESHOLD.
    model = RecordingModel()
    E5Embedder(model=model).embed_passages(["a"])
    assert model.calls[0]["normalize_embeddings"] is True
    assert model.calls[0]["batch_size"] == config.EMBED_BATCH_SIZE


def test_no_passages_means_no_model_call():
    model = RecordingModel()
    assert E5Embedder(model=model).embed_passages([]) == []
    assert model.calls == []


def test_a_model_with_the_wrong_vector_size_is_refused():
    with pytest.raises(ValueError, match="384"):
        E5Embedder(model=RecordingModel(dim=768))


def test_importing_the_app_does_not_load_torch():
    # CI does not install torch. This fails if anyone moves the sentence-transformers
    # import to the top of a module. A fresh Python process starts with nothing loaded.
    code = (
        "import sys, app.main, app.services.embed; "
        "loaded = [m for m in ('torch', 'sentence_transformers') if m in sys.modules]; "
        "print(','.join(loaded))"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == ""
