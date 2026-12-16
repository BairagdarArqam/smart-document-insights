"""Stand-ins for the embedding model, the LLM and the stores.

Tests use these so they never call Groq, never download the model and need no API key,
locally or in CI. The in-memory stores pass the same contract tests as the real
Chroma and SQLite stores, so code tested against them behaves the same for real.
"""

import hashlib
import math
from datetime import datetime, timezone

from app.config import EMBED_DIM
from app.schemas import Chunk, Document, Extraction, Overview
from app.storage.base import MetaStore, SearchHit, VectorStore


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


class FakeEmbedder:
    """Turns text into a vector by hashing each word into one of 384 slots.

    Texts that share words get similar vectors, so search tests behave sensibly,
    and the same text always gets the same vector.
    """

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * EMBED_DIM
        for word in text.lower().split():
            # md5, not hash(): Python's hash() changes between runs.
            slot = int(hashlib.md5(word.encode()).hexdigest(), 16) % EMBED_DIM
            vector[slot] += 1.0
        norm = math.sqrt(sum(x * x for x in vector))
        if norm == 0:
            # Empty text: return a fixed unit vector so cosine never divides by zero.
            vector[0] = 1.0
            return vector
        return [x / norm for x in vector]

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


class FakeLLM:
    """Returns pre-written replies in order and remembers every prompt it got.

    `llm.calls == []` lets a test prove the LLM was never called, e.g. when
    no chunk passes the similarity threshold.
    """

    def __init__(self, replies: list[str] | None = None) -> None:
        self.replies = list(replies or [])
        self.calls: list[dict] = []

    def complete(self, system: str, user: str, json_mode: bool = False) -> str:
        self.calls.append({"system": system, "user": user, "json_mode": json_mode})
        if not self.replies:
            raise AssertionError("FakeLLM was called more times than the test expected")
        return self.replies.pop(0)


class InMemoryVectorStore(VectorStore):
    def __init__(self) -> None:
        self._items: dict[str, tuple[Chunk, list[float]]] = {}

    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        for chunk, embedding in zip(chunks, embeddings):
            self._items[chunk.id] = (chunk, embedding)

    def search(
        self,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int,
        doc_ids: list[str] | None = None,
    ) -> list[SearchHit]:
        hits = [
            SearchHit(chunk=chunk, similarity=_cosine(query_embedding, embedding))
            for chunk, embedding in self._items.values()
            if chunk.workspace_id == workspace_id
            and (not doc_ids or chunk.doc_id in doc_ids)
        ]
        hits.sort(key=lambda h: h.similarity, reverse=True)
        return hits[:top_k]

    def list_chunks(self, workspace_id: str, doc_ids: list[str] | None = None) -> list[Chunk]:
        chunks = [chunk for chunk, _ in self._items.values()
                  if chunk.workspace_id == workspace_id
                  and (not doc_ids or chunk.doc_id in doc_ids)]
        return sorted(chunks, key=lambda c: (c.doc_id, c.chunk_index))

    def get_embeddings(self, workspace_id: str, chunk_ids: list[str]) -> dict[str, list[float]]:
        return {i: self._items[i][1] for i in chunk_ids
                if i in self._items and self._items[i][0].workspace_id == workspace_id}

    def get(self, workspace_id: str, chunk_ids: list[str]) -> list[Chunk]:
        return [
            self._items[i][0]
            for i in chunk_ids
            if i in self._items and self._items[i][0].workspace_id == workspace_id
        ]

    def delete_doc(self, workspace_id: str, doc_id: str) -> None:
        self._items = {
            i: item
            for i, item in self._items.items()
            if not (item[0].workspace_id == workspace_id and item[0].doc_id == doc_id)
        }

    def delete_workspace(self, workspace_id: str) -> None:
        self._items = {
            i: item for i, item in self._items.items() if item[0].workspace_id != workspace_id
        }


class InMemoryMetaStore(MetaStore):
    def __init__(self) -> None:
        self.workspaces: dict[str, datetime] = {}  # id -> last active time
        self._documents: dict[str, Document] = {}
        # Every record keeps its workspace id, so each lookup can check it.
        self._overviews: dict[tuple[str, str], tuple[str, Overview]] = {}  # (doc, lang)
        self._extractions: dict[str, tuple[str, Extraction]] = {}
        self._hits: dict[tuple[str, str, str], int] = {}  # (ws, doc, section) -> hits
        # (ws, kind, id) -> (doc_ids, JSON text): reports and comparisons
        self._generated: dict[tuple[str, str, str], tuple[list[str], str]] = {}

    def touch_workspace(self, workspace_id: str) -> None:
        self.workspaces[workspace_id] = datetime.now(timezone.utc)

    def idle_workspaces(self, before: datetime) -> list[str]:
        return [ws for ws, last_active in self.workspaces.items() if last_active < before]

    def save_document(self, doc: Document) -> None:
        self._documents[doc.id] = doc

    def get_document(self, workspace_id: str, doc_id: str) -> Document | None:
        doc = self._documents.get(doc_id)
        return doc if doc and doc.workspace_id == workspace_id else None

    def list_documents(self, workspace_id: str) -> list[Document]:
        docs = [d for d in self._documents.values() if d.workspace_id == workspace_id]
        return sorted(docs, key=lambda d: d.uploaded_at, reverse=True)

    def delete_document(self, workspace_id: str, doc_id: str) -> None:
        if self.get_document(workspace_id, doc_id):
            del self._documents[doc_id]
        self.clear_overviews(workspace_id, doc_id)
        self._hits = {k: v for k, v in self._hits.items() if k[:2] != (workspace_id, doc_id)}
        self._generated = {k: v for k, v in self._generated.items()
                           if not (k[0] == workspace_id and doc_id in v[0])}

    def save_generated(self, workspace_id: str, kind: str, item_id: str, doc_ids: list[str],
                       data: str) -> None:
        self._generated[(workspace_id, kind, item_id)] = (list(doc_ids), data)

    def get_generated(self, workspace_id: str, kind: str, item_id: str) -> str | None:
        item = self._generated.get((workspace_id, kind, item_id))
        return item[1] if item else None

    def save_overview(self, workspace_id: str, overview: Overview) -> None:
        self._overviews[(overview.doc_id, overview.language)] = (workspace_id, overview)

    def get_overview(self, workspace_id: str, doc_id: str, language: str) -> Overview | None:
        item = self._overviews.get((doc_id, language))
        return item[1] if item and item[0] == workspace_id else None

    def save_extraction(self, workspace_id: str, extraction: Extraction) -> None:
        self._extractions[extraction.doc_id] = (workspace_id, extraction)

    def get_extraction(self, workspace_id: str, doc_id: str) -> Extraction | None:
        item = self._extractions.get(doc_id)
        return item[1] if item and item[0] == workspace_id else None

    def clear_overviews(self, workspace_id: str, doc_id: str) -> None:
        self._overviews = {k: v for k, v in self._overviews.items()
                           if not (k[0] == doc_id and v[0] == workspace_id)}
        if self.get_extraction(workspace_id, doc_id):
            del self._extractions[doc_id]

    def add_question_hits(self, workspace_id: str, doc_id: str, section_keys: list[str]) -> None:
        for key in section_keys:
            self._hits[(workspace_id, doc_id, key)] = self._hits.get((workspace_id, doc_id, key), 0) + 1

    def get_question_hits(self, workspace_id: str, doc_id: str) -> dict[str, int]:
        return {k[2]: v for k, v in self._hits.items() if k[:2] == (workspace_id, doc_id)}

    def delete_workspace(self, workspace_id: str) -> None:
        for doc in self.list_documents(workspace_id):
            self.delete_document(workspace_id, doc.id)
        self._overviews = {k: v for k, v in self._overviews.items() if v[0] != workspace_id}
        self._extractions = {k: v for k, v in self._extractions.items() if v[0] != workspace_id}
        self._hits = {k: v for k, v in self._hits.items() if k[0] != workspace_id}
        self._generated = {k: v for k, v in self._generated.items() if k[0] != workspace_id}
        self.workspaces.pop(workspace_id, None)
