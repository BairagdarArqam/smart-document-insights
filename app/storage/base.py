"""The two storage interfaces.

Services only talk to these interfaces, never to Chroma or SQLite directly. That lets
us run fully offline (Chroma + SQLite), swap in Pinecone + Firestore in production,
and use in-memory fakes in tests, without changing any service code.

Every read and delete takes a `workspace_id`. It is a required argument on purpose:
no caller can forget the workspace filter, and no endpoint can return another
workspace's data.
"""

from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel

from app.schemas import Chunk, Document, Extraction, Overview


class SearchHit(BaseModel):
    chunk: Chunk
    # Cosine similarity: 1.0 = same direction, 0 = unrelated. A chunk found only by
    # keyword search (BM25) has no vector score and gets 0.0.
    similarity: float


class VectorStore(ABC):
    """Stores chunks with their embeddings and finds the closest ones to a query."""

    @abstractmethod
    def add(self, chunks: list[Chunk], embeddings: list[list[float]]) -> None:
        """Store chunks. `embeddings[i]` belongs to `chunks[i]`."""

    @abstractmethod
    def search(
        self,
        workspace_id: str,
        query_embedding: list[float],
        top_k: int,
        doc_ids: list[str] | None = None,
    ) -> list[SearchHit]:
        """Return up to `top_k` chunks from this workspace, most similar first.

        If `doc_ids` is given, only those documents are searched.
        """

    @abstractmethod
    def list_chunks(self, workspace_id: str, doc_ids: list[str] | None = None) -> list[Chunk]:
        """Every chunk of this workspace (or of these documents), for keyword search."""

    @abstractmethod
    def get_embeddings(self, workspace_id: str, chunk_ids: list[str]) -> dict[str, list[float]]:
        """The stored embedding of each chunk, by chunk id (for ranking signal C)."""

    @abstractmethod
    def get(self, workspace_id: str, chunk_ids: list[str]) -> list[Chunk]:
        """Return the chunks with these ids. Ids from other workspaces are skipped."""

    @abstractmethod
    def delete_doc(self, workspace_id: str, doc_id: str) -> None:
        """Delete every chunk of one document."""

    @abstractmethod
    def delete_workspace(self, workspace_id: str) -> None:
        """Delete every chunk in the workspace."""


class MetaStore(ABC):
    """Stores workspaces, documents and cached overviews (everything except vectors)."""

    @abstractmethod
    def touch_workspace(self, workspace_id: str) -> None:
        """Create the workspace if new, and record that it was just used.

        The cleanup job uses this time to delete idle workspaces.
        """

    @abstractmethod
    def idle_workspaces(self, before: datetime) -> list[str]:
        """Ids of the workspaces last used before this time (for the cleanup job)."""

    @abstractmethod
    def save_document(self, doc: Document) -> None:
        """Insert a document, or replace it if the id already exists."""

    @abstractmethod
    def get_document(self, workspace_id: str, doc_id: str) -> Document | None:
        """Return one document, or None if it is not in this workspace."""

    @abstractmethod
    def list_documents(self, workspace_id: str) -> list[Document]:
        """Return all documents in the workspace, newest upload first."""

    @abstractmethod
    def delete_document(self, workspace_id: str, doc_id: str) -> None:
        """Delete a document, its cached overview, and the reports and comparisons that
        used it."""

    @abstractmethod
    def save_overview(self, workspace_id: str, overview: Overview) -> None:
        """Cache an Overview, one per document and language."""

    @abstractmethod
    def get_overview(self, workspace_id: str, doc_id: str, language: str) -> Overview | None:
        """The cached Overview in this language, or None."""

    @abstractmethod
    def save_extraction(self, workspace_id: str, extraction: Extraction) -> None:
        """Cache the map results of a document (shared by every language)."""

    @abstractmethod
    def get_extraction(self, workspace_id: str, doc_id: str) -> Extraction | None:
        """The cached map results, or None."""

    @abstractmethod
    def clear_overviews(self, workspace_id: str, doc_id: str) -> None:
        """Forget the document's Overviews (all languages) and map results."""

    @abstractmethod
    def add_question_hits(self, workspace_id: str, doc_id: str, section_keys: list[str]) -> None:
        """Count one question hit for each section key (signal Q)."""

    @abstractmethod
    def get_question_hits(self, workspace_id: str, doc_id: str) -> dict[str, int]:
        """Question hits per section key of one document."""

    @abstractmethod
    def save_generated(self, workspace_id: str, kind: str, item_id: str, doc_ids: list[str],
                       data: str) -> None:
        """Cache a report or comparison (`kind` = "report" or "compare") as JSON text.

        `doc_ids` are the documents it was made from: deleting any of them deletes it.
        """

    @abstractmethod
    def get_generated(self, workspace_id: str, kind: str, item_id: str) -> str | None:
        """The cached JSON text, or None."""

    @abstractmethod
    def delete_workspace(self, workspace_id: str) -> None:
        """Delete the workspace with all its documents, overviews, reports and comparisons."""
