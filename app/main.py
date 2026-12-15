"""The FastAPI app: error handlers, shared dependencies and static files."""

import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app import config
from app.errors import AppError, BadWorkspaceError
from app.services.embed import Embedder
from app.storage.base import MetaStore, VectorStore

logger = logging.getLogger("app")

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open the stores and load the embedding model once at startup, not per request.
    # Imported here so tests that replace them with fakes never touch the real Chroma or
    # SQLite files, and never load the model.
    from app.services.embed import E5Embedder
    from app.storage.chroma_store import ChromaVectorStore
    from app.storage.sqlite_store import SqliteMetaStore

    app.state.vector_store = ChromaVectorStore(path=config.CHROMA_DIR)
    app.state.meta_store = SqliteMetaStore(path=config.SQLITE_PATH)
    logger.info("Loading embedding model %s", config.EMBED_MODEL)
    app.state.embedder = E5Embedder()
    yield


app = FastAPI(title="Smart Document Insights", lifespan=lifespan)


# --- Shared dependencies. Tests swap these with app.dependency_overrides. ---


def get_vector_store(request: Request) -> VectorStore:
    return request.app.state.vector_store


def get_meta_store(request: Request) -> MetaStore:
    return request.app.state.meta_store


def get_embedder(request: Request) -> Embedder:
    return request.app.state.embedder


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


# --- Error handlers: the user always gets a short plain-text message. ---


@app.exception_handler(AppError)
def handle_app_error(request: Request, exc: AppError) -> PlainTextResponse:
    return PlainTextResponse(exc.message, status_code=exc.status_code)


@app.exception_handler(RequestValidationError)
def handle_validation_error(request: Request, exc: RequestValidationError) -> PlainTextResponse:
    logger.info("Bad request to %s: %s", request.url.path, exc.errors())
    return PlainTextResponse("The request was not in the expected format.", status_code=422)


@app.exception_handler(Exception)
def handle_unexpected_error(request: Request, exc: Exception) -> PlainTextResponse:
    # A bug, not a user mistake: keep the details in the log, not in the response.
    logger.exception("Unexpected error on %s", request.url.path)
    return PlainTextResponse("Something went wrong. Please try again.", status_code=500)


# --- Routes ---


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# Mounted last so it never hides an API route. Serves index.html at "/".
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
