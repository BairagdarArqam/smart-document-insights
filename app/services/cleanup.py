"""Delete workspaces nobody has used for WORKSPACE_TTL_DAYS (7) days.

There is no scheduler: the check runs inside ordinary requests, at most once every
CLEANUP_EVERY_MINUTES (60). On Cloud Run the CPU only runs while a request is being
served, so a background timer would not run reliably anyway, and a request is free.
Deleting a workspace removes its chunks (vector store) and everything else (metadata
store), exactly like DELETE /workspace.
"""

import logging
import threading
from datetime import datetime, timedelta, timezone

from app import config
from app.storage.base import MetaStore, VectorStore

logger = logging.getLogger(__name__)


def delete_idle_workspaces(vector_store: VectorStore, meta_store: MetaStore,
                           now: datetime) -> list[str]:
    """Delete every workspace idle for longer than the TTL; return their ids."""
    before = now - timedelta(days=config.WORKSPACE_TTL_DAYS)
    idle = meta_store.idle_workspaces(before)
    for workspace_id in idle:
        vector_store.delete_workspace(workspace_id)
        meta_store.delete_workspace(workspace_id)
    if idle:
        logger.info("Cleanup deleted %d idle workspaces", len(idle))
    return idle


class CleanupTimer:
    """Remembers when the cleanup last ran, so it runs at most once per interval.

    Requests run on several threads at once; the lock makes sure only one of them runs
    the cleanup, and the others go on without waiting.
    """

    def __init__(self) -> None:
        self.last_run: datetime | None = None
        self._lock = threading.Lock()

    def run_if_due(self, vector_store: VectorStore, meta_store: MetaStore,
                   now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        if not self._lock.acquire(blocking=False):
            return False  # another request is running it right now
        try:
            interval = timedelta(minutes=config.CLEANUP_EVERY_MINUTES)
            if self.last_run is not None and now - self.last_run < interval:
                return False
            self.last_run = now
            delete_idle_workspaces(vector_store, meta_store, now)
            return True
        finally:
            self._lock.release()


timer = CleanupTimer()
