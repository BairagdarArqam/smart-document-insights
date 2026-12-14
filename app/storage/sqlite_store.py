"""MetaStore backed by SQLite, for local development.

Each record is stored as its Pydantic JSON, plus the few columns we filter or sort on.
That keeps the tables simple: adding a field to a schema needs no database migration.
"""

import sqlite3
import threading
from datetime import datetime, timezone

from app.schemas import Document, Overview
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
CREATE TABLE IF NOT EXISTS overviews (
    doc_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL,
    data TEXT NOT NULL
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
        self._run(
            "DELETE FROM overviews WHERE doc_id = ? AND workspace_id = ?",
            (doc_id, workspace_id),
        )

    def save_overview(self, workspace_id: str, overview: Overview) -> None:
        self._run(
            "INSERT OR REPLACE INTO overviews (doc_id, workspace_id, data) VALUES (?, ?, ?)",
            (overview.doc_id, workspace_id, overview.model_dump_json()),
        )

    def get_overview(self, workspace_id: str, doc_id: str) -> Overview | None:
        rows = self._run(
            "SELECT data FROM overviews WHERE doc_id = ? AND workspace_id = ?",
            (doc_id, workspace_id),
        )
        return Overview.model_validate_json(rows[0][0]) if rows else None

    def delete_workspace(self, workspace_id: str) -> None:
        for table, column in (
            ("overviews", "workspace_id"),
            ("documents", "workspace_id"),
            ("workspaces", "id"),
        ):
            self._run(f"DELETE FROM {table} WHERE {column} = ?", (workspace_id,))
