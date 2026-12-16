"""The Library list: filter and sort a workspace's documents.

All of it is plain code on stored values (section, language, page count, upload date,
times opened); nothing here is scored by the LLM.
"""

from app.errors import AppError
from app.schemas import Document
from app.sections import SECTIONS
from app.storage.base import MetaStore, VectorStore

# sort value -> (sort key, biggest first?)
SORTS = {
    "uploaded": (lambda d: d.uploaded_at, True),  # newest first (the default)
    "pages": (lambda d: d.pages, True),  # longest first
    "opened": (lambda d: d.times_opened, True),  # most opened first
    "name": (lambda d: d.filename.lower(), False),  # A to Z
}


def matches_text(query: str, workspace_id: str, documents: list[Document],
                 vector_store: VectorStore) -> set[str]:
    """Ids of the documents whose name or text contains the query (any case).

    Text means the stored chunk text, so this is a simple "contains" search, not the
    meaning-based search of Ask. Chunks are only read for documents whose name did
    not match already.
    """
    query = query.lower()
    found = {d.id for d in documents if query in d.filename.lower()}
    rest = [d.id for d in documents if d.id not in found]
    if rest:
        found |= {c.doc_id for c in vector_store.list_chunks(workspace_id, rest)
                  if query in c.text.lower()}
    return found


def list_library(
    workspace_id: str,
    meta_store: MetaStore,
    vector_store: VectorStore,
    section: str | None = None,
    language: str | None = None,
    q: str | None = None,
    sort: str = "uploaded",
) -> list[Document]:
    if section and section not in SECTIONS:
        raise AppError("The section must be one of: " + ", ".join(SECTIONS) + ".")
    if sort not in SORTS:
        raise AppError("Sort must be one of: " + ", ".join(SORTS) + ".")
    documents = meta_store.list_documents(workspace_id)
    if section:
        documents = [d for d in documents if d.section == section]
    if language:
        documents = [d for d in documents if d.language == language]
    if q and q.strip():
        found = matches_text(q.strip(), workspace_id, documents, vector_store)
        documents = [d for d in documents if d.id in found]
    key, biggest_first = SORTS[sort]
    return sorted(documents, key=key, reverse=biggest_first)
