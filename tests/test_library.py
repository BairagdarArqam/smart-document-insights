"""GET /documents filters and sort, GET /sections report templates, DELETE /workspace."""

from datetime import datetime, timedelta, timezone

from app.sections import PACKS, TEMPLATES
from tests.conftest import make_overview

WS = "11111111-1111-1111-1111-111111111111"
OTHER_WS = "22222222-2222-2222-2222-222222222222"


def upload_library(api) -> dict[str, dict]:
    """Three small documents with different sections, languages, sizes and dates."""
    docs = {}
    for name, text in (
        ("rent.txt", "The licence fee is Rs 9,000 per month. Lock-in of six months."),
        ("minutes.txt", "The board approved the new looms. Owner: plant head."),
        ("kirayanama.txt", "किराया हर महीने 9,000 रुपये होगा। लॉक-इन अवधि छह महीने है।"),
    ):
        docs[name] = api.upload(WS, (name, text.encode())).json()["documents"][0]
    # Set the stored values the filters and sorts read, as if detected and used.
    now = datetime.now(timezone.utc)
    changes = {
        "rent.txt": {"section": "legal", "pages": 4, "times_opened": 1,
                     "uploaded_at": now - timedelta(days=2)},
        "minutes.txt": {"section": "business", "pages": 2, "times_opened": 5,
                        "uploaded_at": now - timedelta(days=1)},
        "kirayanama.txt": {"section": "legal", "pages": 9, "times_opened": 0,
                           "uploaded_at": now},
    }
    for name, update in changes.items():
        document = api.meta_store.get_document(WS, docs[name]["id"])
        api.meta_store.save_document(document.model_copy(update=update))
    return docs


def names(api, **params) -> list[str]:
    response = api.client.get("/documents", params=params, headers=api.headers(WS))
    assert response.status_code == 200, response.text
    return [d["filename"] for d in response.json()]


def test_default_list_is_newest_first(api):
    upload_library(api)
    assert names(api) == ["kirayanama.txt", "minutes.txt", "rent.txt"]


def test_filter_by_section_and_language(api):
    upload_library(api)
    assert names(api, section="legal") == ["kirayanama.txt", "rent.txt"]
    assert names(api, language="hi") == ["kirayanama.txt"]
    assert names(api, section="legal", language="en") == ["rent.txt"]
    assert names(api, language="fr") == []


def test_search_finds_the_name_or_the_text_in_any_case(api):
    upload_library(api)
    assert names(api, q="MINUTES") == ["minutes.txt"]  # file name
    assert names(api, q="lock-in") == ["rent.txt"]  # chunk text
    assert names(api, q="9,000") == ["kirayanama.txt", "rent.txt"]
    assert names(api, q="किराया") == ["kirayanama.txt"]
    assert names(api, q="  ") == ["kirayanama.txt", "minutes.txt", "rent.txt"]  # blank = all


def test_sorts(api):
    upload_library(api)
    assert names(api, sort="pages") == ["kirayanama.txt", "rent.txt", "minutes.txt"]
    assert names(api, sort="opened") == ["minutes.txt", "rent.txt", "kirayanama.txt"]
    assert names(api, sort="name") == ["kirayanama.txt", "minutes.txt", "rent.txt"]


def test_bad_section_or_sort_gets_a_friendly_400(api):
    response = api.client.get("/documents", params={"section": "cooking"},
                              headers=api.headers(WS))
    assert response.status_code == 400
    assert "legal, research" in response.text
    response = api.client.get("/documents", params={"sort": "size"}, headers=api.headers(WS))
    assert response.status_code == 400
    assert "uploaded, pages, opened, name" in response.text


def test_search_never_sees_another_workspace(api):
    upload_library(api)
    api.upload(OTHER_WS, ("secret.txt", b"The looms cost a lot."))
    assert names(api, q="looms") == ["minutes.txt"]


def test_sections_list_one_report_template_each(api):
    body = api.client.get("/sections").json()
    for section in body:
        [template] = section["report_templates"]
        assert template["id"].startswith(section["key"] + ".")
        assert template["name"]
        assert all(h["title"] and h["question"].endswith("?") for h in template["headings"])
    assert set(TEMPLATES) == {pack.report.id for pack in PACKS.values()}
    assert "legal.contract_review" in TEMPLATES


def test_delete_workspace_removes_everything_and_only_that_workspace(api):
    docs = upload_library(api)
    rent_id = docs["rent.txt"]["id"]
    api.meta_store.save_overview(WS, make_overview(rent_id))
    api.meta_store.add_question_hits(WS, rent_id, ["s0"])
    theirs = api.upload(OTHER_WS, ("b.txt", b"The fee is Rs 7,000.")).json()["documents"][0]

    response = api.client.delete("/workspace", headers=api.headers(WS))
    assert response.status_code == 204
    assert WS not in api.meta_store.workspaces
    assert api.vector_store.list_chunks(WS) == []
    assert api.meta_store.get_overview(WS, rent_id, "en") is None
    assert api.meta_store.get_question_hits(WS, rent_id) == {}
    # (Listing makes the workspace again, empty: the page keeps using the same id.)
    assert api.client.get("/documents", headers=api.headers(WS)).json() == []
    # The other workspace is untouched.
    assert api.meta_store.get_document(OTHER_WS, theirs["id"]) is not None
    assert api.vector_store.list_chunks(OTHER_WS)
    # Deleting again is fine: nothing is left either way.
    assert api.client.delete("/workspace", headers=api.headers(WS)).status_code == 204


def test_delete_workspace_needs_the_header(api):
    assert api.client.delete("/workspace").status_code == 400
