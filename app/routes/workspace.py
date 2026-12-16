"""Workspace endpoint: delete everything in the caller's workspace now."""

from fastapi import APIRouter, Depends, Response

from app.deps import get_meta_store, get_vector_store, get_workspace_id
from app.storage.base import MetaStore, VectorStore

router = APIRouter()


@router.delete("/workspace", status_code=204)
def delete_workspace(
    workspace_id: str = Depends(get_workspace_id),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
) -> Response:
    """Delete all documents, chunks, cached Overviews and reports of this workspace.

    The same as the 7-day cleanup, but now. Deleting an empty or unknown workspace is
    fine too: the result is the same, nothing left.
    """
    vector_store.delete_workspace(workspace_id)
    meta_store.delete_workspace(workspace_id)
    return Response(status_code=204)
