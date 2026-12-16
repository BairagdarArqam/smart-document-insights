"""Shared FastAPI dependencies. Tests swap these with `app.dependency_overrides`.

The stores, embedder and LLM are made once at startup (see `lifespan` in main.py) and
kept on `app.state`; these functions hand them to each request.
"""

import uuid

from fastapi import Depends, Header, Request

from app.errors import BadWorkspaceError
from app.services import cleanup
from app.services.embed import Embedder
from app.storage.base import MetaStore, VectorStore


def get_vector_store(request: Request) -> VectorStore:
    return request.app.state.vector_store


def get_meta_store(request: Request) -> MetaStore:
    return request.app.state.meta_store


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


def cleanup_if_due(
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
) -> None:
    """Runs before every API request (see main.py): deletes idle workspaces, at most once
    an hour. Through Depends, so tests' fake stores are used here too."""
    cleanup.timer.run_if_due(vector_store, meta_store)


def get_llm(request: Request):
    return request.app.state.llm


def get_map_llm(request: Request):
    """The LLM for the Overview's map step (MAP_MODEL): its own Groq quota."""
    return request.app.state.map_llm


def get_workspace_id(x_workspace_id: str | None = Header(default=None)) -> str:
    """Read the workspace from the X-Workspace-Id header.

    Every query is filtered by this id, so no one can see another workspace's data.

    The browser makes a random UUID. We insist on that shape so a typo or an empty
    header can never match somebody else's workspace.
    """
    if not x_workspace_id:
        raise BadWorkspaceError("Missing workspace. Please reload the page.")
    try:
        return str(uuid.UUID(x_workspace_id))
    except ValueError:
        raise BadWorkspaceError("Invalid workspace. Please reload the page.") from None
