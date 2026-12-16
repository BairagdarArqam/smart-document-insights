"""Things the app needs on Cloud Run: cleanup of idle workspaces inside requests, and a
total upload size under Cloud Run's 32 MiB request limit (fakes only)."""

from datetime import datetime, timedelta, timezone

from app import config
from app.services import cleanup
from tests.conftest import make_chunk

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"
NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def with_workspace(api, workspace: str, last_active: datetime) -> None:
    api.meta_store.touch_workspace(workspace)
    api.meta_store.workspaces[workspace] = last_active
    api.vector_store.add([make_chunk(workspace, "d", 0, "some text")], [[0.1] * config.EMBED_DIM])


def test_only_workspaces_idle_longer_than_the_ttl_are_deleted(api):
    with_workspace(api, WS, NOW - timedelta(days=config.WORKSPACE_TTL_DAYS, minutes=1))
    with_workspace(api, OTHER_WS, NOW - timedelta(days=config.WORKSPACE_TTL_DAYS - 1))
    deleted = cleanup.delete_idle_workspaces(api.vector_store, api.meta_store, NOW)
    assert deleted == [WS]
    assert api.vector_store.list_chunks(WS) == []  # its chunks went too
    assert len(api.vector_store.list_chunks(OTHER_WS)) == 1
    assert list(api.meta_store.workspaces) == [OTHER_WS]


def test_the_cleanup_runs_at_most_once_per_interval(api):
    timer = cleanup.CleanupTimer()
    assert timer.run_if_due(api.vector_store, api.meta_store, NOW)
    with_workspace(api, WS, NOW - timedelta(days=30))
    later = NOW + timedelta(minutes=config.CLEANUP_EVERY_MINUTES - 1)
    assert not timer.run_if_due(api.vector_store, api.meta_store, later)
    assert WS in api.meta_store.workspaces  # not yet: the hour isn't over
    much_later = NOW + timedelta(minutes=config.CLEANUP_EVERY_MINUTES)
    assert timer.run_if_due(api.vector_store, api.meta_store, much_later)
    assert WS not in api.meta_store.workspaces


def test_an_ordinary_api_request_runs_the_cleanup(api, monkeypatch):
    monkeypatch.setattr(cleanup, "timer", cleanup.CleanupTimer())  # due now
    with_workspace(api, OTHER_WS, datetime.now(timezone.utc) - timedelta(days=30))
    response = api.client.get("/documents", headers=api.headers(WS))
    assert response.status_code == 200
    assert OTHER_WS not in api.meta_store.workspaces
    assert WS in api.meta_store.workspaces  # the caller's own, just used


def test_an_upload_over_the_total_limit_gets_a_friendly_413(api, monkeypatch):
    monkeypatch.setattr(config, "MAX_UPLOAD_MB", 1)
    half = b"x" * (600 * 1024)
    response = api.upload(WS, ("a.txt", half), ("b.txt", half))
    assert response.status_code == 413
    assert response.text == ("One upload can be at most 1 MB in total. "
                             "Please upload fewer files at a time.")
    assert api.vector_store.list_chunks(WS) == []  # nothing was stored
    assert api.upload(WS, ("a.txt", b"A short note about the office move.")).status_code == 200
