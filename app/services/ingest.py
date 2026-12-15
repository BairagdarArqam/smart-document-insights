"""Ingestion: turn uploaded files into stored, searchable chunks.

For each file: check size and type → extract pages → chunk → embed → store the chunks
in the vector store and the document record in the metadata store. It runs inside the
upload request (synchronous), so when the response arrives the document is ready.

The original file is never saved: only its chunk text and metadata are kept.
"""

import logging
import re
import uuid
from datetime import datetime, timezone

from app import config
from app.errors import AppError, FileTooLargeError, UnreadableFileError
from app.schemas import Document, UploadError, UploadResult
from app.services.chunk import chunk_pages
from app.services.embed import Embedder
from app.services.extract import check_file_type, extract_pages
from app.storage.base import MetaStore, VectorStore

logger = logging.getLogger(__name__)

NO_TEXT = ("We found no text in this file. If it is a scanned document, "
           "scanned pages aren't supported yet.")
UNEXPECTED = "Something went wrong while reading this file. Please try again."

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
LATIN = re.compile(r"[A-Za-z]")
# Very common words that exist in only one of the two languages. Both are written in
# Devanagari, so the script alone can't tell Hindi from Marathi.
MARATHI_WORDS = {"आहे", "आणि", "नाही", "आहेत", "करण्यात", "हे", "तसेच", "म्हणून", "असेल", "केले"}
HINDI_WORDS = {"है", "और", "नहीं", "हैं", "के", "की", "में", "से", "को", "किया"}


def detect_language(text: str) -> str:
    """Return "hi", "mr" or "en" from the letters and common words in the text.

    Good enough for the three languages we support; anything written in Latin letters
    counts as English.
    """
    if len(DEVANAGARI.findall(text)) <= len(LATIN.findall(text)):
        return "en"
    words = re.findall(r"[ऀ-ॿ]+", text)
    marathi = sum(word in MARATHI_WORDS for word in words)
    hindi = sum(word in HINDI_WORDS for word in words)
    return "mr" if marathi > hindi else "hi"


def ingest_file(
    data: bytes,
    filename: str,
    workspace_id: str,
    embedder: Embedder,
    vector_store: VectorStore,
    meta_store: MetaStore,
) -> Document:
    """Process one file and store it. Raises an AppError with a friendly message."""
    if len(data) > config.MAX_FILE_MB * 1024 * 1024:
        raise FileTooLargeError(f"This file is larger than {config.MAX_FILE_MB} MB.")
    check_file_type(data, filename)
    pages = extract_pages(data, filename)

    doc_id = uuid.uuid4().hex
    chunks = chunk_pages(pages, workspace_id, doc_id)
    if not chunks:
        raise UnreadableFileError(NO_TEXT)
    vectors = embedder.embed_passages([chunk.text for chunk in chunks])

    document = Document(
        id=doc_id,
        workspace_id=workspace_id,
        filename=filename,
        section="general",  # detected by the LLM from Phase 2
        section_source="auto",
        language=detect_language(" ".join(page.text for page in pages)),
        pages=len(pages),
        ocr_pages=[],  # OCR arrives in Phase 5
        chunk_count=len(chunks),
        status="ready",
        uploaded_at=datetime.now(timezone.utc),
    )
    vector_store.add(chunks, vectors)
    try:
        meta_store.save_document(document)
    except Exception:
        # Without its record the chunks could never be listed or deleted: remove them.
        vector_store.delete_doc(workspace_id, doc_id)
        raise
    return document


def ingest_files(
    files: list[tuple[str, bytes]],
    workspace_id: str,
    embedder: Embedder,
    vector_store: VectorStore,
    meta_store: MetaStore,
) -> UploadResult:
    """Process each (filename, bytes) pair on its own, so one bad file never fails the rest."""
    documents, errors = [], []
    for filename, data in files:
        try:
            documents.append(
                ingest_file(data, filename, workspace_id, embedder, vector_store, meta_store)
            )
        except AppError as error:
            errors.append(UploadError(filename=filename, message=error.message))
        except Exception:
            # A bug, not a bad file: log it in full, but still finish the other files.
            logger.exception("Unexpected error while ingesting %s", filename)
            errors.append(UploadError(filename=filename, message=UNEXPECTED))
    return UploadResult(documents=documents, errors=errors)
