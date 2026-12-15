"""VectorStore backed by ChromaDB, for local development."""

import chromadb
from chromadb.config import Settings

from app.schemas import Chunk
from app.storage.base import SearchHit, VectorStore

COLLECTION = "chunks"


class ChromaVectorStore(VectorStore):
    def __init__(self, path: str) -> None:
        # Telemetry off: Chroma would otherwise send usage data on every start.
        client = chromadb.PersistentClient(
            path=path, settings=Settings(anonymized_telemetry=False)
        )
        self._collection = client.get_or_create_collection(
            name=COLLECTION,
            # We always pass our own e5 embeddings. Without `None`, Chroma would
            # download its own default model the first time we forgot to.
            embedding_function=None,
            # Cosine distance, so that similarity = 1 - distance. Our similarity
            # threshold assumes cosine.
            metadata={"hnsw:space": "cosine"},
        )

    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        if not chunks:
            return
        self._collection.upsert(
            ids=[c.id for c in chunks],
            embeddings=embeddings,
            documents=[c.text for c in chunks],
            metadatas=[_to_metadata(c) for c in chunks],
        )

    def search(
        self,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int,
        doc_ids: list[str] | None = None,
    ) -> list[SearchHit]:
        result = self._collection.query(
            query_embeddings=[query_embedding],
            n_results=top_k,
            where=_where(workspace_id, doc_ids),
            include=["documents", "metadatas", "distances"],
        )
        # Chroma returns one list per query embedding; we sent one, so take [0].
        hits = []
        for text, meta, distance in zip(
            result["documents"][0], result["metadatas"][0], result["distances"][0]
        ):
            chunk = _from_metadata(text, meta)
            hits.append(SearchHit(chunk=chunk, similarity=1.0 - distance))
        return hits

    def list_chunks(self, workspace_id: str, doc_ids: list[str] | None = None) -> list[Chunk]:
        result = self._collection.get(where=_where(workspace_id, doc_ids),
                                      include=["documents", "metadatas"])
        chunks = [_from_metadata(text, meta)
                  for text, meta in zip(result["documents"], result["metadatas"])]
        # Chroma gives no fixed order; sorting keeps keyword-search ties repeatable.
        return sorted(chunks, key=lambda c: (c.doc_id, c.chunk_index))

    def get_embeddings(self, workspace_id: str, chunk_ids: list[str]) -> dict[str, list[float]]:
        if not chunk_ids:
            return {}
        result = self._collection.get(ids=chunk_ids, where={"workspace_id": workspace_id},
                                      include=["embeddings"])
        return {chunk_id: [float(x) for x in vector]
                for chunk_id, vector in zip(result["ids"], result["embeddings"])}

    def get(self, workspace_id: str, chunk_ids: list[str]) -> list[Chunk]:
        if not chunk_ids:
            return []
        result = self._collection.get(
            ids=chunk_ids,
            where={"workspace_id": workspace_id},
            include=["documents", "metadatas"],
        )
        found = {
            meta["id"]: _from_metadata(text, meta)
            for text, meta in zip(result["documents"], result["metadatas"])
        }
        # Keep the order the caller asked for.
        return [found[i] for i in chunk_ids if i in found]

    def delete_doc(self, workspace_id: str, doc_id: str) -> None:
        self._collection.delete(where=_where(workspace_id, [doc_id]))

    def delete_workspace(self, workspace_id: str) -> None:
        self._collection.delete(where={"workspace_id": workspace_id})


def _where(workspace_id: str, doc_ids: list[str] | None) -> dict:
    """Build Chroma's metadata filter. The workspace filter is always included."""
    if not doc_ids:
        return {"workspace_id": workspace_id}
    return {"$and": [{"workspace_id": workspace_id}, {"doc_id": {"$in": doc_ids}}]}


def _to_metadata(chunk: Chunk) -> dict:
    # Chroma metadata cannot hold None, so an empty heading is stored as "".
    # The text is stored separately as the Chroma "document".
    meta = chunk.model_dump(exclude={"text"})
    meta["heading"] = chunk.heading or ""
    return meta


def _from_metadata(text: str, meta: dict) -> Chunk:
    return Chunk(**{**meta, "heading": meta["heading"] or None, "text": text})
