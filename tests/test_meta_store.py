"""Contract tests run against both InMemoryMetaStore and SqliteMetaStore."""

from tests.conftest import make_document, make_overview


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
    assert meta_store.get_overview("ws2", "d1") is None
    # A delete from the wrong workspace does nothing.
    meta_store.delete_document("ws2", "d1")
    assert meta_store.get_document("ws1", "d1") is not None


def test_overview_cache_round_trip(meta_store):
    assert meta_store.get_overview("ws1", "d1") is None
    overview = make_overview("d1")
    meta_store.save_overview("ws1", overview)
    assert meta_store.get_overview("ws1", "d1") == overview


def test_delete_document_also_deletes_its_overview(meta_store):
    meta_store.save_document(make_document("ws1", "d1"))
    meta_store.save_overview("ws1", make_overview("d1"))
    meta_store.delete_document("ws1", "d1")
    assert meta_store.get_document("ws1", "d1") is None
    assert meta_store.get_overview("ws1", "d1") is None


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
