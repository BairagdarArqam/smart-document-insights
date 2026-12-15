"""The Phase 1 page is served, and its script never turns server text into HTML."""

import re
from pathlib import Path

STATIC = Path(__file__).parent.parent / "app" / "static"


def test_page_and_its_files_are_served(api):
    page = api.client.get("/")
    assert page.status_code == 200
    for element_id in ("upload-form", "doc-list", "ask-form", "answer-language", "answer", "passage",
                       "overview-panel", "overview-section", "overview-language", "overview"):
        assert f'id="{element_id}"' in page.text
    assert api.client.get("/app.js").status_code == 200
    assert api.client.get("/style.css").status_code == 200


def test_script_never_uses_inner_html():
    # Answers and passages come from documents and the LLM. Putting them on the page as
    # HTML would let a document run code in the user's browser.
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    for risky in (".innerHTML", ".outerHTML", ".insertAdjacentHTML(", "document.write("):
        assert risky not in script, risky


def test_api_routes_are_not_hidden_by_the_static_files(api):
    # The static mount at "/" must come after the API routes.
    response = api.client.get("/documents", headers=api.headers(
        "11111111-1111-1111-1111-111111111111"))
    assert response.status_code == 200 and response.json() == []


def test_page_offers_exactly_the_answer_languages_the_api_accepts(api):
    from app.services.answer import ANSWER_LANGUAGES

    from app.services.overview import OVERVIEW_LANGUAGES

    page = api.client.get("/").text
    answer_select = page.split('id="answer-language"')[1].split("</select>")[0]
    overview_select = page.split('id="overview-language"')[1].split("</select>")[0]
    assert set(re.findall(r'<option value="([a-z]+)"', answer_select)) == set(ANSWER_LANGUAGES)
    assert set(re.findall(r'<option value="([a-z]+)"', overview_select)) == set(OVERVIEW_LANGUAGES)


def test_act_links_open_in_a_new_tab_without_access_to_our_page():
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'link.rel = "noopener noreferrer"' in script
