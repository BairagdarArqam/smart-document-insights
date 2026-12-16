"""Contract tests run against both InMemoryMetaStore and SqliteMetaStore."""

from datetime import datetime, timedelta, timezone

from app.schemas import Coverage, Extraction, PageRange
from tests.conftest import make_document, make_overview


def make_extraction(doc_id: str) -> Extraction:
    return Extraction(doc_id=doc_id, section="legal", facts=[], warnings=[], laws=[],
                      coverage=Coverage(parts_read=1, parts_total=1,
                                        pages=[PageRange(page_start=1, page_end=2)]),
                      kept_evidence=3, dropped_evidence=1, model="test",
                      generated_at=datetime.now(timezone.utc))


def test_saved_document_comes_back_unchanged(meta_store):
    doc = make_document("ws1", "d1")
    meta_store.save_document(doc)
    assert meta_store.get_document("ws1", "d1") == doc


def test_saving_again_replaces_the_document(meta_store):
    doc = make_document("ws1", "d1")
    meta_store.save_document(doc)
    meta_store.save_document(doc.model_copy(update={"section": "legal", "section_source": "user"}))
    assert meta_store.get_document("ws1", "d1").section == "legal"
    assert len(meta_store.list_documents("ws1")) == 1


def test_list_is_newest_first(meta_store):
    meta_store.save_document(make_document("ws1", "old", days_ago=3))
    meta_store.save_document(make_document("ws1", "new", days_ago=0))
    meta_store.save_document(make_document("ws1", "mid", days_ago=1))
    assert [d.id for d in meta_store.list_documents("ws1")] == ["new", "mid", "old"]


def test_documents_are_invisible_to_other_workspaces(meta_store):
    meta_store.save_document(make_document("ws1", "d1"))
    meta_store.save_overview("ws1", make_overview("d1"))
    assert meta_store.get_document("ws2", "d1") is None
    assert meta_store.list_documents("ws2") == []
    assert meta_store.get_overview("ws2", "d1", "en") is None
    # A delete from the wrong workspace does nothing.
    meta_store.delete_document("ws2", "d1")
    assert meta_store.get_document("ws1", "d1") is not None


def test_overview_cache_round_trip(meta_store):
    assert meta_store.get_overview("ws1", "d1", "en") is None
    overview = make_overview("d1")
    meta_store.save_overview("ws1", overview)
    assert meta_store.get_overview("ws1", "d1", "en") == overview


def test_delete_document_also_deletes_its_overview(meta_store):
    meta_store.save_document(make_document("ws1", "d1"))
    meta_store.save_overview("ws1", make_overview("d1"))
    meta_store.delete_document("ws1", "d1")
    assert meta_store.get_document("ws1", "d1") is None
    assert meta_store.get_overview("ws1", "d1", "en") is None


def test_delete_workspace_leaves_other_workspaces(meta_store):
    meta_store.touch_workspace("ws1")
    meta_store.touch_workspace("ws2")
    meta_store.save_document(make_document("ws1", "d1"))
    meta_store.save_document(make_document("ws2", "d2"))
    meta_store.delete_workspace("ws1")
    assert meta_store.list_documents("ws1") == []
    assert [d.id for d in meta_store.list_documents("ws2")] == ["d2"]


def test_touch_workspace_twice_is_fine(meta_store):
    meta_store.touch_workspace("ws1")
    meta_store.touch_workspace("ws1")


def test_overviews_are_cached_per_language(meta_store):
    meta_store.save_overview("ws1", make_overview("d1", "en"))
    meta_store.save_overview("ws1", make_overview("d1", "mr"))
    assert meta_store.get_overview("ws1", "d1", "mr").language == "mr"
    assert meta_store.get_overview("ws1", "d1", "en").language == "en"
    assert meta_store.get_overview("ws1", "d1", "hi") is None


def test_extraction_round_trip_and_workspace_check(meta_store):
    extraction = make_extraction("d1")
    meta_store.save_extraction("ws1", extraction)
    assert meta_store.get_extraction("ws1", "d1") == extraction
    assert meta_store.get_extraction("ws2", "d1") is None


def test_clear_overviews_removes_every_language_and_the_extraction(meta_store):
    for language in ("en", "hi"):
        meta_store.save_overview("ws1", make_overview("d1", language))
    meta_store.save_extraction("ws1", make_extraction("d1"))
    meta_store.save_overview("ws1", make_overview("d2"))
    meta_store.clear_overviews("ws2", "d1")  # wrong workspace: nothing happens
    assert meta_store.get_overview("ws1", "d1", "en") is not None
    meta_store.clear_overviews("ws1", "d1")
    assert meta_store.get_overview("ws1", "d1", "en") is None
    assert meta_store.get_overview("ws1", "d1", "hi") is None
    assert meta_store.get_extraction("ws1", "d1") is None
    assert meta_store.get_overview("ws1", "d2", "en") is not None


def test_question_hits_count_per_document_and_section(meta_store):
    meta_store.add_question_hits("ws1", "d1", ["h0", "h2"])
    meta_store.add_question_hits("ws1", "d1", ["h2"])
    meta_store.add_question_hits("ws2", "d1", ["h0"])
    assert meta_store.get_question_hits("ws1", "d1") == {"h0": 1, "h2": 2}
    assert meta_store.get_question_hits("ws2", "d1") == {"h0": 1}
    assert meta_store.get_question_hits("ws1", "other") == {}


def test_deleting_a_document_or_workspace_removes_its_hits_and_caches(meta_store):
    meta_store.save_document(make_document("ws1", "d1"))
    meta_store.add_question_hits("ws1", "d1", ["h0"])
    meta_store.save_extraction("ws1", make_extraction("d1"))
    meta_store.delete_document("ws1", "d1")
    assert meta_store.get_question_hits("ws1", "d1") == {}
    assert meta_store.get_extraction("ws1", "d1") is None
    meta_store.add_question_hits("ws1", "d2", ["h0"])
    meta_store.save_overview("ws1", make_overview("d2"))
    meta_store.delete_workspace("ws1")
    assert meta_store.get_question_hits("ws1", "d2") == {}
    assert meta_store.get_overview("ws1", "d2", "en") is None


def test_reports_and_comparisons_round_trip_and_go_with_their_documents(meta_store):
    meta_store.save_document(make_document("ws-1", "doc-a"))
    meta_store.save_document(make_document("ws-1", "doc-b"))
    meta_store.save_generated("ws-1", "report", "r1", ["doc-a"], '{"x": 1}')
    meta_store.save_generated("ws-1", "compare", "c1", ["doc-a", "doc-b"], '{"y": 2}')
    meta_store.save_generated("ws-1", "report", "r2", ["doc-b"], '{"z": 3}')
    assert meta_store.get_generated("ws-1", "report", "r1") == '{"x": 1}'
    assert meta_store.get_generated("ws-1", "compare", "r1") is None  # kind is part of the key
    assert meta_store.get_generated("ws-2", "report", "r1") is None

    # Deleting doc-a removes everything made from it, and nothing else.
    meta_store.delete_document("ws-1", "doc-a")
    assert meta_store.get_generated("ws-1", "report", "r1") is None
    assert meta_store.get_generated("ws-1", "compare", "c1") is None
    assert meta_store.get_generated("ws-1", "report", "r2") == '{"z": 3}'

    meta_store.delete_workspace("ws-1")
    assert meta_store.get_generated("ws-1", "report", "r2") is None


def test_idle_workspaces_are_those_last_used_before_the_time(meta_store):
    meta_store.touch_workspace("ws1")
    now = datetime.now(timezone.utc)
    assert meta_store.idle_workspaces(now + timedelta(minutes=1)) == ["ws1"]
    assert meta_store.idle_workspaces(now - timedelta(minutes=1)) == []
