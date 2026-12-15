"""Tests for services/ingest.py and the file-type check in extract.py."""

import pytest

from app import config
from app.errors import FileTooLargeError, UnreadableFileError, UnsupportedFileError
from app.services.extract import check_file_type
from app.services.ingest import ingest_file, ingest_files
from app.services.language import detect_language
from tests.fakes import FakeEmbedder, InMemoryMetaStore, InMemoryVectorStore

WS = "11111111-1111-1111-1111-111111111111"
TEXT = b"The licence fee is Rs 25,000 per month.\n\nThe deposit is Rs 1,50,000."


def stores():
    return FakeEmbedder(), InMemoryVectorStore(), InMemoryMetaStore()


def test_ingest_stores_chunks_and_a_ready_document():
    embedder, vectors, meta = stores()
    doc = ingest_file(TEXT, "lease.txt", WS, embedder, vectors, meta)
    assert doc.status == "ready" and doc.language == "en" and doc.pages == 1
    assert meta.get_document(WS, doc.id) == doc
    hits = vectors.search(WS, embedder.embed_query("deposit"), top_k=8)
    assert hits and all(h.chunk.doc_id == doc.id for h in hits)
    assert len(hits) == doc.chunk_count


def test_one_bad_file_does_not_fail_the_others():
    embedder, vectors, meta = stores()
    result = ingest_files([("lease.txt", TEXT), ("photo.png", b"\x89PNG..."), ("b.txt", TEXT)],
                          WS, embedder, vectors, meta)
    assert [d.filename for d in result.documents] == ["lease.txt", "b.txt"]
    assert [(e.filename, e.message) for e in result.errors] == [
        ("photo.png", "Please upload a PDF, DOCX or TXT file.")]


def test_a_bug_while_ingesting_one_file_still_finishes_the_rest(monkeypatch):
    embedder, vectors, meta = stores()
    real_embed = embedder.embed_passages
    calls = []

    def flaky(texts):
        calls.append(texts)
        if len(calls) == 1:
            raise RuntimeError("boom")
        return real_embed(texts)

    monkeypatch.setattr(embedder, "embed_passages", flaky)
    result = ingest_files([("a.txt", TEXT), ("b.txt", TEXT)], WS, embedder, vectors, meta)
    assert [d.filename for d in result.documents] == ["b.txt"]
    assert result.errors[0].filename == "a.txt"
    assert "boom" not in result.errors[0].message  # no internal details for the user


def test_empty_text_is_refused_and_nothing_is_stored():
    embedder, vectors, meta = stores()
    with pytest.raises(UnreadableFileError, match="no text"):
        ingest_file(b"   \n  ", "empty.txt", WS, embedder, vectors, meta)
    assert meta.list_documents(WS) == []


def test_too_large_file_is_refused(monkeypatch):
    monkeypatch.setattr(config, "MAX_FILE_MB", 1)
    embedder, vectors, meta = stores()
    with pytest.raises(FileTooLargeError, match="1 MB"):
        ingest_file(b"a" * (1024 * 1024 + 1), "big.txt", WS, embedder, vectors, meta)


def test_chunks_are_removed_if_the_document_record_cannot_be_saved(monkeypatch):
    embedder, vectors, meta = stores()

    def broken_save(doc):
        raise RuntimeError("disk full")

    monkeypatch.setattr(meta, "save_document", broken_save)
    with pytest.raises(RuntimeError):
        ingest_file(TEXT, "lease.txt", WS, embedder, vectors, meta)
    assert vectors.search(WS, embedder.embed_query("deposit"), top_k=8) == []


@pytest.mark.parametrize("filename, data", [
    ("report.pdf", b"%PDF-1.7\n..."),
    ("letter.docx", b"PK\x03\x04..."),
    ("notes.txt", "नमस्ते".encode()),
])
def test_real_file_types_pass(filename, data):
    check_file_type(data, filename)


@pytest.mark.parametrize("filename, data", [
    ("report.pdf", b"just some text"),
    ("letter.docx", b"%PDF-1.7"),
    ("notes.txt", b"MZ\x00\x00binary"),
    ("photo.png", b"\x89PNG"),
])
def test_wrong_file_types_are_refused(filename, data):
    with pytest.raises(UnsupportedFileError):
        check_file_type(data, filename)


@pytest.mark.parametrize("text, language", [
    ("The tenant shall pay the rent on the 5th of every month.", "en"),
    ("किरायेदार हर महीने की 5 तारीख को किराया देगा और यह नियम है।", "hi"),
    ("भाडेकरू दर महिन्याच्या ५ तारखेला भाडे देईल आणि हे बंधनकारक आहे.", "mr"),
    ("", "en"),
])
def test_detect_language(text, language):
    assert detect_language(text) == language
