"""The page (app/static) is served, and its HTML, JS and CSS fit together.

There is no browser or Node in CI, so these tests read the files as text and check the
mistakes that are easy to make by hand: an element id the JS looks for but the HTML
lacks, an import of a missing file, a call to an endpoint the server doesn't have, a
class used without rebuilding app.css, or server text turned into HTML.
"""

import re
from pathlib import Path

import pytest

STATIC = Path(__file__).parent.parent / "app" / "static"
JS_FILES = sorted((STATIC / "js").rglob("*.js"))
HTML = (STATIC / "index.html").read_text(encoding="utf-8")


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def all_js() -> str:
    return "\n".join(read(path) for path in JS_FILES)


def test_page_and_its_files_are_served(api):
    page = api.client.get("/")
    assert page.status_code == 200
    assert api.client.get("/app.css").status_code == 200
    for path in JS_FILES:
        response = api.client.get("/" + path.relative_to(STATIC).as_posix())
        assert response.status_code == 200
        # Browsers refuse to run a module script served with another type.
        assert "javascript" in response.headers["content-type"], path.name


def test_scripts_never_turn_text_into_html():
    # Answers, passages and quotes come from documents and the LLM. Putting them on the
    # page as HTML would let a document run code in the user's browser.
    for path in JS_FILES:
        script = read(path)
        for risky in (".innerHTML", ".outerHTML", ".insertAdjacentHTML(", "document.write(", "eval("):
            assert risky not in script, f"{risky} in {path.name}"


def test_every_element_the_scripts_look_up_is_in_the_page():
    ids = set(re.findall(r'\bid="([^"]+)"', HTML))
    wanted = set(re.findall(r'getElementById\("([^"]+)"\)', all_js()))
    wanted |= set(re.findall(r'querySelector(?:All)?\("#([\w-]+)', all_js()))
    assert wanted - ids == set()


def test_every_import_points_at_a_file():
    for path in JS_FILES:
        for target in re.findall(r'from "(\.[^"]+)"', read(path)):
            assert (path.parent / target).resolve().is_file(), f"{path.name} imports {target}"
    entry = re.search(r'<script type="module" src="([^"]+)"', HTML).group(1)
    assert (STATIC / entry).is_file()


def _route_table() -> list[tuple[str, re.Pattern]]:
    """(method, path pattern) for every API route, read from the OpenAPI schema."""
    from app.main import app

    table = []
    for path, methods in app.openapi()["paths"].items():
        pattern = re.compile("^" + re.sub(r"\{[^}]+\}", "[^/]+", path) + "$")
        table += [(method.upper(), pattern) for method in methods]
    return table


def test_every_endpoint_the_page_calls_exists_on_the_server():
    # api.js holds every call the page makes, as request(path, options).
    source = read(STATIC / "js" / "api.js")
    calls = re.findall(r'request\(([`"])(.*?)\1(?:, (?:jsonBody\("(\w+)"|\{ method: "(\w+)"))?', source)
    assert len(calls) >= 8
    table = _route_table()
    for _, path, json_method, plain_method in calls:
        method = json_method or plain_method or "GET"
        path = re.sub(r"\$\{[^}]+\}", "x", path).split("?")[0]
        assert any(m == method and p.match(path) for m, p in table), f"{method} {path}"


def test_page_offers_exactly_the_languages_the_api_accepts():
    from app.services.answer import ANSWER_LANGUAGES
    from app.services.overview import OVERVIEW_LANGUAGES

    for select_id, accepted in (("answer-language", ANSWER_LANGUAGES),
                                ("overview-language", OVERVIEW_LANGUAGES)):
        options = HTML.split(f'id="{select_id}"')[1].split("</select>")[0]
        assert set(re.findall(r'<option value="([a-z]+)"', options)) == set(accepted)


def test_page_offers_exactly_the_sections_the_api_has():
    from app.sections import SECTIONS

    # Fallback list in state.js, used when GET /sections can't be reached.
    fallback = re.search(r'\["legal"[^\]]*\]', read(STATIC / "js" / "state.js")).group()
    assert set(re.findall(r'"(\w+)"', fallback)) == set(SECTIONS)


def test_each_tab_has_a_view_and_each_view_a_tab():
    tabs = set(re.findall(r'data-view="(\w+)"', HTML))
    panels = set(re.findall(r'data-view-panel="(\w+)"', HTML))
    routed = re.search(r"const VIEWS = \{([^}]*)\}", read(STATIC / "js" / "main.js")).group(1)
    routes = {part.split(":")[0].strip() for part in routed.split(",")}
    assert tabs == panels == routes


def test_links_to_other_sites_cannot_reach_our_page():
    script = all_js()
    assert script.count('.target = "_blank"') == script.count('.rel = "noopener noreferrer"') >= 1


def test_session_note_and_workspace_warning_are_on_the_page():
    note = HTML.split('id="session-note"')[1].split("</p>")[0]
    assert "only for this session" in note and "never stored" in note
    assert "not a password" in HTML


# --- app.css must be rebuilt after classes change (python scripts/build_css.py) ---


def _class_strings() -> set[str]:
    """Class strings in the HTML, and in the JS where the code passes classes."""
    found = set(re.findall(r'\bclass="([^"]*)"', HTML))
    class_line = re.compile(r'\bel\(|\bbutton\(|className|classList|evidenceChip\(|_CLASSES|BADGES|\? "|^\s*: "')
    for line in all_js().splitlines():
        if class_line.search(line):
            line = re.sub(r'\bel\("\w+"', "", line)  # the tag name is not a class
            # Nor a compared value or an event name on the same line.
            line = re.sub(r'(===|!==|addEventListener\()\s*"[^"]*"', "", line)
            found |= set(re.findall(r'"([^"]*)"', line))
    return found


CLASS_TOKEN = re.compile(r"^-?[a-z][a-z0-9-]*(?::[a-z0-9-]+)*(?::?-?[a-z0-9.\-/\[\]%_]+)?$")


def _css_selector(token: str) -> str:
    return "." + re.sub(r"([:/.\[\]%])", r"\\\1", token)


def test_every_class_in_use_is_in_the_built_css():
    css = read(STATIC / "app.css")
    missing = set()
    for text in _class_strings():
        tokens = text.split()
        # Only strings made of class-like words: skips messages, event names and so on.
        if not tokens or not all(CLASS_TOKEN.match(t) for t in tokens):
            continue
        missing |= {t for t in tokens if _css_selector(t) not in css}
    assert missing == set(), "Run: python scripts/build_css.py"


@pytest.mark.parametrize("token, selector", [
    ("hover:bg-slate-50", r".hover\:bg-slate-50"),
    ("max-w-[90%]", r".max-w-\[90\%\]"),
    ("py-0.5", r".py-0\.5"),
])
def test_class_names_are_escaped_like_tailwind_does(token, selector):
    assert _css_selector(token) == selector


def test_overview_explains_q_and_shows_one_rank_number():
    script = read(STATIC / "js" / "views" / "overview.js")
    assert ("Q counts once questions are asked; until then its weight is shared by C, D and K. "
            "Scores are relative within this document.") in script
    # The order is the rank; a "#1" badge next to a numbered title read as two numbers.
    assert "`#${" not in script
