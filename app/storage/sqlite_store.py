"""MetaStore backed by SQLite, for local development.

Each record is stored as its Pydantic JSON, plus the few columns we filter or sort on.
That keeps the tables simple: adding a field to a schema needs no database migration.
"""

import json
import sqlite3
import threading
from datetime import datetime, timezone

from app.schemas import Document, Extraction, Overview
from app.storage.base import MetaStore

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspaces (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    last_active_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    uploaded_at TEXT NOT NULL,
    data TEXT NOT NULL
);
-- Phase 1 had a one-language "overviews" table that was never filled; replaced below.
DROP TABLE IF EXISTS overviews;
CREATE TABLE IF NOT EXISTS overview_cache (
    doc_id TEXT NOT NULL,
    language TEXT NOT NULL,
    workspace_id TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (doc_id, language)
);
CREATE TABLE IF NOT EXISTS extractions (
    doc_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    data TEXT NOT NULL
);
-- Signal Q: how often each section of a document was in the top chunks of a question.
CREATE TABLE IF NOT EXISTS section_hits (
    workspace_id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    section_key TEXT NOT NULL,
    hits INTEGER NOT NULL,
    PRIMARY KEY (workspace_id, doc_id, section_key)
);
-- Reports and comparisons. doc_ids is a JSON list, so deleting a document can find
-- everything made from it.
CREATE TABLE IF NOT EXISTS generated (
    workspace_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    id TEXT NOT NULL,
    doc_ids TEXT NOT NULL,
    data TEXT NOT NULL,
    PRIMARY KEY (workspace_id, kind, id)
);
CREATE INDEX IF NOT EXISTS idx_documents_ws ON documents (workspace_id);
"""


class SqliteMetaStore(MetaStore):
    def __init__(self, path: str) -> None:
        # FastAPI runs our plain `def` endpoints on worker threads, so one connection
        # is shared across threads. The lock makes sure only one thread uses it at a time.
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._lock = threading.Lock()
        with self._lock:
            self._conn.executescript(SCHEMA)

    def _run(self, sql: str, params: tuple = ()) -> list[tuple]:
        """Run one statement, commit it, and return any rows."""
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
            self._conn.commit()
        return rows

    def touch_workspace(self, workspace_id: str) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self._run(
            "INSERT INTO workspaces (id, created_at, last_active_at) VALUES (?, ?, ?) "
            "ON CONFLICT(id) DO UPDATE SET last_active_at = excluded.last_active_at",
            (workspace_id, now, now),
        )

    def idle_workspaces(self, before: datetime) -> list[str]:
        # Times are stored as UTC ISO strings, which sort the same way as the times.
        rows = self._run("SELECT id FROM workspaces WHERE last_active_at < ?",
                         (before.astimezone(timezone.utc).isoformat(),))
        return [row[0] for row in rows]

    def save_document(self, doc: Document) -> None:
        self._run(
            "INSERT OR REPLACE INTO documents (id, workspace_id, uploaded_at, data) "
            "VALUES (?, ?, ?, ?)",
            (doc.id, doc.workspace_id, doc.uploaded_at.isoformat(), doc.model_dump_json()),
        )

    def get_document(self, workspace_id: str, doc_id: str) -> Document | None:
        rows = self._run(
            "SELECT data FROM documents WHERE id = ? AND workspace_id = ?",
            (doc_id, workspace_id),
        )
        return Document.model_validate_json(rows[0][0]) if rows else None

    def list_documents(self, workspace_id: str) -> list[Document]:
        rows = self._run(
            "SELECT data FROM documents WHERE workspace_id = ? ORDER BY uploaded_at DESC",
            (workspace_id,),
        )
        return [Document.model_validate_json(row[0]) for row in rows]

    def delete_document(self, workspace_id: str, doc_id: str) -> None:
        self._run(
            "DELETE FROM documents WHERE id = ? AND workspace_id = ?", (doc_id, workspace_id)
        )
        self.clear_overviews(workspace_id, doc_id)
        self._run(
            "DELETE FROM section_hits WHERE doc_id = ? AND workspace_id = ?",
            (doc_id, workspace_id),
        )
        # json_each reads the JSON list row by row: "any of its documents is this one".
        self._run(
            "DELETE FROM generated WHERE workspace_id = ? AND EXISTS "
            "(SELECT 1 FROM json_each(generated.doc_ids) WHERE value = ?)",
            (workspace_id, doc_id),
        )

    def save_generated(self, workspace_id: str, kind: str, item_id: str, doc_ids: list[str],
                       data: str) -> None:
        self._run(
            "INSERT OR REPLACE INTO generated (workspace_id, kind, id, doc_ids, data) "
            "VALUES (?, ?, ?, ?, ?)",
            (workspace_id, kind, item_id, json.dumps(doc_ids), data),
        )

    def get_generated(self, workspace_id: str, kind: str, item_id: str) -> str | None:
        rows = self._run(
            "SELECT data FROM generated WHERE workspace_id = ? AND kind = ? AND id = ?",
            (workspace_id, kind, item_id),
        )
        return rows[0][0] if rows else None

    def save_overview(self, workspace_id: str, overview: Overview) -> None:
        self._run(
            "INSERT OR REPLACE INTO overview_cache (doc_id, language, workspace_id, data) "
            "VALUES (?, ?, ?, ?)",
            (overview.doc_id, overview.language, workspace_id, overview.model_dump_json()),
        )

    def get_overview(self, workspace_id: str, doc_id: str, language: str) -> Overview | None:
        rows = self._run(
            "SELECT data FROM overview_cache WHERE doc_id = ? AND language = ? "
            "AND workspace_id = ?",
            (doc_id, language, workspace_id),
        )
        return Overview.model_validate_json(rows[0][0]) if rows else None

    def save_extraction(self, workspace_id: str, extraction: Extraction) -> None:
        self._run(
            "INSERT OR REPLACE INTO extractions (doc_id, workspace_id, data) VALUES (?, ?, ?)",
            (extraction.doc_id, workspace_id, extraction.model_dump_json()),
        )

    def get_extraction(self, workspace_id: str, doc_id: str) -> Extraction | None:
        rows = self._run(
            "SELECT data FROM extractions WHERE doc_id = ? AND workspace_id = ?",
            (doc_id, workspace_id),
        )
        return Extraction.model_validate_json(rows[0][0]) if rows else None

    def clear_overviews(self, workspace_id: str, doc_id: str) -> None:
        for table in ("overview_cache", "extractions"):
            self._run(f"DELETE FROM {table} WHERE doc_id = ? AND workspace_id = ?",
                      (doc_id, workspace_id))

    def add_question_hits(self, workspace_id: str, doc_id: str, section_keys: list[str]) -> None:
        for key in section_keys:
            self._run(
                "INSERT INTO section_hits (workspace_id, doc_id, section_key, hits) "
                "VALUES (?, ?, ?, 1) ON CONFLICT(workspace_id, doc_id, section_key) "
                "DO UPDATE SET hits = hits + 1",
                (workspace_id, doc_id, key),
            )

    def get_question_hits(self, workspace_id: str, doc_id: str) -> dict[str, int]:
        rows = self._run(
            "SELECT section_key, hits FROM section_hits WHERE workspace_id = ? AND doc_id = ?",
            (workspace_id, doc_id),
        )
        return dict(rows)

    def delete_workspace(self, workspace_id: str) -> None:
        for table, column in (
            ("overview_cache", "workspace_id"),
            ("extractions", "workspace_id"),
            ("section_hits", "workspace_id"),
            ("generated", "workspace_id"),
            ("documents", "workspace_id"),
            ("workspaces", "id"),
        ):
            self._run(f"DELETE FROM {table} WHERE {column} = ?", (workspace_id,))
