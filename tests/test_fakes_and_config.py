"""Checks on the fakes themselves and on config defaults."""

import math

import pytest

from app import config
from tests.fakes import FakeEmbedder, FakeLLM


def test_fake_embedder_gives_unit_vectors_of_the_right_size():
    for vector in FakeEmbedder().embed_passages(["hello world", "", "नमस्ते दुनिया"]):
        assert len(vector) == config.EMBED_DIM
        assert math.isclose(math.sqrt(sum(x * x for x in vector)), 1.0)


def test_fake_embedder_is_deterministic():
    assert FakeEmbedder().embed_query("rent due") == FakeEmbedder().embed_query("rent due")


def test_fake_llm_replies_in_order_and_records_calls():
    llm = FakeLLM(["first", "second"])
    assert llm.complete("sys", "q1") == "first"
    assert llm.complete("sys", "q2", json_mode=True) == "second"
    assert [c["user"] for c in llm.calls] == ["q1", "q2"]
    with pytest.raises(AssertionError):
        llm.complete("sys", "q3")


def test_config_defaults_match_the_plan():
    # Run without a .env: these are the defaults from docs/PLAN.md.
    assert config.EMBED_DIM == 384
    assert config.CHUNK_SIZE == 1200
    assert config.CHUNK_OVERLAP == 200
    assert config.TOP_K == 8
    assert 0 < config.SIMILARITY_THRESHOLD < 1
    # One extra LLM call per question, so it is opt-in (see docs/PLAN.md, Future work).
    assert config.ENABLE_TRANSLATION is False
