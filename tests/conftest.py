"""Shared test fixtures and sample data."""

from datetime import datetime, timedelta, timezone

import pytest

from app.schemas import Chunk, Document, Overview
from app.storage.chroma_store import ChromaVectorStore
from app.storage.sqlite_store import SqliteMetaStore
from tests.fakes import FakeEmbedder, InMemoryMetaStore, InMemoryVectorStore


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


def make_overview(doc_id: str) -> Overview:
    return Overview(
        doc_id=doc_id,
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
