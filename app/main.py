"""The FastAPI app: error handlers, shared dependencies and static files."""

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app import config
# Re-exported so tests can write `from app.main import get_meta_store`.
from app.deps import (  # noqa: F401
    cleanup_if_due,
    get_embedder,
    get_llm,
    get_map_llm,
    get_meta_store,
    get_vector_store,
    get_workspace_id,
)
from app.errors import AppError
from app.routes import ask, compare, documents, overview, reports, workspace

# Other libraries log warnings only; our own code ("app.*") logs at LOG_LEVEL, so
# LOG_LEVEL=DEBUG shows each /ask step without drowning it in library noise.
logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("app")
logger.setLevel(config.LOG_LEVEL)

STATIC_DIR = Path(__file__).parent / "static"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Open the stores and load the embedding model once at startup, not per request.
    # Imported here so tests that replace them with fakes never touch the real Chroma or
    # SQLite files, and never load the model.
    from app.services.embed import E5Embedder
    from app.services.llm import GroqLLM
    from app.storage.chroma_store import ChromaVectorStore
    from app.storage.sqlite_store import SqliteMetaStore

    app.state.vector_store = ChromaVectorStore(path=config.CHROMA_DIR)
    app.state.meta_store = SqliteMetaStore(path=config.SQLITE_PATH)
    logger.info("Loading embedding model %s", config.EMBED_MODEL)
    started = time.perf_counter()
    app.state.embedder = E5Embedder()
    # Worth seeing in the Cloud Run logs: most of a cold start is this line.
    logger.info("Embedding model loaded in %.1f s", time.perf_counter() - started)
    app.state.llm = GroqLLM()
    app.state.map_llm = GroqLLM(model=config.MAP_MODEL)
    yield


# Every API request first gives the cleanup a chance to run (at most once an hour).
app = FastAPI(title="Smart Document Insights", lifespan=lifespan,
              dependencies=[Depends(cleanup_if_due)])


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


app.include_router(documents.router)
app.include_router(ask.router)
app.include_router(overview.router)
app.include_router(reports.router)
app.include_router(compare.router)
app.include_router(workspace.router)


# Mounted last so it never hides an API route. Serves index.html at "/".
app.mount("/", StaticFiles(directory=STATIC_DIR, html=True), name="static")
