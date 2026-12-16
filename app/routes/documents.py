"""Library endpoints: upload, list and delete documents, and read one passage."""

from fastapi import APIRouter, Depends, File, Response, UploadFile

from app import config
from app.deps import get_embedder, get_meta_store, get_vector_store, get_workspace_id
from app.errors import AppError, FileTooLargeError, NotFoundError
from app.rate_limit import limit
from app.schemas import Document, DocumentUpdate, Passage, UploadResult
from app.sections import SECTIONS
from app.services.embed import Embedder
from app.services.ingest import ingest_files
from app.services.library import list_library
from app.storage.base import MetaStore, VectorStore

router = APIRouter()

GONE = "That document no longer exists."


@router.post(
    "/documents",
    response_model=UploadResult,
    dependencies=[Depends(limit("upload", config.RATE_LIMIT_UPLOAD))],
)
def upload_documents(
    files: list[UploadFile] = File(...),
    workspace_id: str = Depends(get_workspace_id),
    embedder: Embedder = Depends(get_embedder),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
) -> UploadResult:
    if len(files) > config.MAX_FILES_PER_UPLOAD:
        raise AppError(f"Please upload at most {config.MAX_FILES_PER_UPLOAD} files at a time.")
    meta_store.touch_workspace(workspace_id)
    received = [(file.filename or "unnamed file", file.file.read()) for file in files]
    if sum(len(data) for _, data in received) > config.MAX_UPLOAD_MB * 1024 * 1024:
        raise FileTooLargeError(f"One upload can be at most {config.MAX_UPLOAD_MB} MB in "
                                "total. Please upload fewer files at a time.")
    return ingest_files(received, workspace_id, embedder, vector_store, meta_store)


@router.get("/documents", response_model=list[Document])
def list_documents(
    section: str | None = None,
    language: str | None = None,
    q: str | None = None,
    sort: str = "uploaded",
    workspace_id: str = Depends(get_workspace_id),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
) -> list[Document]:
    """The Library: filter by section and language, search name and text, sort."""
    meta_store.touch_workspace(workspace_id)
    return list_library(workspace_id, meta_store, vector_store, section, language, q, sort)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(
    doc_id: str,
    workspace_id: str = Depends(get_workspace_id),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
) -> Response:
    # Looked up in the caller's workspace only, so another workspace's document is
    # "not found" here, exactly as if it didn't exist.
    if meta_store.get_document(workspace_id, doc_id) is None:
        raise NotFoundError(GONE)
    vector_store.delete_doc(workspace_id, doc_id)
    meta_store.delete_document(workspace_id, doc_id)
    return Response(status_code=204)


@router.patch("/documents/{doc_id}", response_model=Document)
def update_document(
    doc_id: str,
    update: DocumentUpdate,
    workspace_id: str = Depends(get_workspace_id),
    meta_store: MetaStore = Depends(get_meta_store),
) -> Document:
    """Change a document's section. The user's choice wins over detection, and the
    cached Overview is cleared because it was built for the old section."""
    document = meta_store.get_document(workspace_id, doc_id)
    if document is None:
        raise NotFoundError(GONE)
    if update.section not in SECTIONS:
        raise AppError("The section must be one of: " + ", ".join(SECTIONS) + ".")
    document = document.model_copy(update={"section": update.section, "section_source": "user"})
    meta_store.save_document(document)
    meta_store.clear_overviews(workspace_id, doc_id)
    return document


@router.get("/chunks/{chunk_id}", response_model=Passage)
def get_passage(
    chunk_id: str,
    workspace_id: str = Depends(get_workspace_id),
    vector_store: VectorStore = Depends(get_vector_store),
    meta_store: MetaStore = Depends(get_meta_store),
) -> Passage:
    """One chunk plus the text around it, for when a user clicks a citation."""
    found = vector_store.get(workspace_id, [chunk_id])
    if not found:
        raise NotFoundError("That passage no longer exists.")
    chunk = found[0]
    document = meta_store.get_document(workspace_id, chunk.doc_id)
    if document is None:
        raise NotFoundError(GONE)
    # Chunk ids are "{doc_id}:{chunk_index}", so the neighbours' ids are easy to build.
    neighbours = {
        c.chunk_index: c.text
        for c in vector_store.get(
            workspace_id,
            [f"{chunk.doc_id}:{chunk.chunk_index - 1}", f"{chunk.doc_id}:{chunk.chunk_index + 1}"],
        )
    }
    return Passage(
        chunk_id=chunk.id,
        doc_id=chunk.doc_id,
        filename=document.filename,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        text=chunk.text,
        previous_text=neighbours.get(chunk.chunk_index - 1),
        next_text=neighbours.get(chunk.chunk_index + 1),
    )
