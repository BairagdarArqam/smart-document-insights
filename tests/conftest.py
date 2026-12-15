"""Shared test fixtures and sample data."""

from datetime import datetime, timedelta, timezone

import pytest

from app.schemas import Chunk, Coverage, Document, Overview, PageRange
from app.storage.chroma_store import ChromaVectorStore
from app.storage.sqlite_store import SqliteMetaStore
from tests.fakes import FakeEmbedder, FakeLLM, InMemoryMetaStore, InMemoryVectorStore


@pytest.fixture
def embedder() -> FakeEmbedder:
    return FakeEmbedder()


# Each store fixture runs every test twice: once on the fake, once on the real store.
# If both pass, the fake is a faithful stand-in.
@pytest.fixture(params=["memory", "chroma"])
def vector_store(request, tmp_path):
    if request.param == "memory":
        return InMemoryVectorStore()
    return ChromaVectorStore(path=str(tmp_path / "chroma"))


@pytest.fixture(params=["memory", "sqlite"])
def meta_store(request):
    if request.param == "memory":
        return InMemoryMetaStore()
    return SqliteMetaStore(path=":memory:")


def make_chunk(
    workspace_id: str, doc_id: str, index: int, text: str, page_start: int = 1, page_end: int = 1
) -> Chunk:
    return Chunk(
        id=f"{doc_id}:{index}",
        workspace_id=workspace_id,
        doc_id=doc_id,
        chunk_index=index,
        page_start=page_start,
        page_end=page_end,
        heading=None,
        section_key="s0",
        text=text,
    )


def make_document(workspace_id: str, doc_id: str, days_ago: int = 0) -> Document:
    return Document(
        id=doc_id,
        workspace_id=workspace_id,
        filename=f"{doc_id}.pdf",
        section="general",
        section_source="auto",
        language="en",
        pages=3,
        ocr_pages=[],
        chunk_count=5,
        status="ready",
        uploaded_at=datetime.now(timezone.utc) - timedelta(days=days_ago),
    )


def make_overview(doc_id: str, language: str = "en") -> Overview:
    return Overview(
        doc_id=doc_id,
        language=language,
        section="general",
        coverage=Coverage(parts_read=1, parts_total=1,
                          pages=[PageRange(page_start=1, page_end=1)]),
        key_takeaway="The rent is due on the 5th.",
        key_takeaway_evidence=[],
        biggest_risk=None,
        facts=[],
        sections=[],
        warnings=[],
        extras={},
        model="test-model",
        generated_at=datetime.now(timezone.utc),
    )


# --- API fixtures: the real app with fakes for the stores, embedder and LLM. ---


class Api:
    """A TestClient plus the fakes behind it, so a test can look inside the stores."""

    def __init__(self) -> None:
        from fastapi.testclient import TestClient

        from app.main import app

        self.vector_store = InMemoryVectorStore()
        self.meta_store = InMemoryMetaStore()
        self.embedder = FakeEmbedder()
        self.llm = FakeLLM()
        self.client = TestClient(app, raise_server_exceptions=False)

    def headers(self, workspace_id: str) -> dict:
        return {"X-Workspace-Id": workspace_id}

    def upload(self, workspace_id: str, *files: tuple[str, bytes]):
        return self.client.post(
            "/documents",
            files=[("files", (name, data)) for name, data in files],
            headers=self.headers(workspace_id),
        )


@pytest.fixture
def api(monkeypatch):
    from app import rate_limit
    from app.main import (app, get_embedder, get_llm, get_map_llm, get_meta_store,
                          get_vector_store)

    # A fresh limiter per test, so limits used up in one test don't leak into the next.
    monkeypatch.setattr(rate_limit, "limiter", rate_limit.RateLimiter())
    api = Api()
    # No `with TestClient(...)`: the startup hook (real stores, real model) never runs.
    app.dependency_overrides[get_vector_store] = lambda: api.vector_store
    app.dependency_overrides[get_meta_store] = lambda: api.meta_store
    app.dependency_overrides[get_embedder] = lambda: api.embedder
    app.dependency_overrides[get_llm] = lambda: api.llm
    # The same fake for the map step, so a test queues every reply in one list.
    app.dependency_overrides[get_map_llm] = lambda: api.llm
    yield api
    app.dependency_overrides.clear()
