"""The page (app/static) is served, and its HTML, JS and CSS fit together.

There is no browser in CI, so these tests read the files as text and check the
mistakes that are easy to make by hand: an element id the JS looks for but the HTML
lacks, an import of a missing file, a call to an endpoint the server doesn't have, a
class used without rebuilding app.css, or server text turned into HTML. The one piece of
page logic worth running on its own, the word diff in diff.js, is run with Node where
Node is installed (it is not needed for anything else).
"""

import json
import re
import shutil
import subprocess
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

    # Reports and Compare accept the same four as Ask (output_language in language.py).
    for select_id, accepted in (("answer-language", ANSWER_LANGUAGES),
                                ("overview-language", OVERVIEW_LANGUAGES),
                                ("report-language", ANSWER_LANGUAGES),
                                ("compare-language", ANSWER_LANGUAGES)):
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
    class_line = re.compile(r'\bel\(|\bbutton\(|className|classList|evidenceChip\(|_CLASSES|BADGES')
    ternary = re.compile(r'\? "|^\s*: "')
    for line in all_js().splitlines():
        if class_line.search(line) or ternary.search(line):
            line = re.sub(r'\bel\("\w+"', "", line)  # the tag name is not a class
            # Nor a compared value or an event name on the same line.
            line = re.sub(r'(===|!==|addEventListener\()\s*"[^"]*"', "", line)
            strings = set(re.findall(r'"([^"]*)"', line))
            if not class_line.search(line):
                # A ternary that picks classes picks utilities like "rounded-md bg-red-700";
                # plain words there ("once", "its own language") are text, not classes.
                strings = {s for s in strings if any("-" in word for word in s.split())}
            found |= strings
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


def test_library_offers_exactly_the_sorts_the_api_accepts():
    from app.services.library import SORTS

    options = HTML.split('id="library-sort"')[1].split("</select>")[0]
    assert set(re.findall(r'<option value="(\w+)"', options)) == set(SORTS)


def test_library_filters_are_sent_with_the_names_the_api_reads(api):
    # The page sends q, section, language and sort; the route must take each of them.
    script = read(STATIC / "js" / "views" / "library.js")
    sent = set(re.findall(r"^\s+(\w+): document\.getElementById", script, re.M))
    assert sent == {"q", "section", "language", "sort"}
    params = api.client.get("/openapi.json").json()["paths"]["/documents"]["get"]["parameters"]
    assert sent <= {p["name"] for p in params}


def test_overview_peeks_before_it_builds():
    # Building an Overview spends Groq quota, so the page first asks for a cached one
    # (cached_only) and builds only after the user clicks.
    script = read(STATIC / "js" / "views" / "overview.js")
    calls = re.findall(r"api\.getOverview\(([^)]*)\)", script)
    assert calls == ["docId, language, !build"]
    assert "() => load(true)" in script and script.count("load(true)") == 1
    assert 'query.set("cached_only", "true")' in read(STATIC / "js" / "api.js")


def test_new_workspace_deletes_the_old_one_first():
    script = read(STATIC / "js" / "main.js")
    handler = script.split('getElementById("workspace-new")')[1]
    assert handler.index("api.deleteWorkspace()") < handler.index("api.startNewWorkspace()")


def test_ask_shows_the_documents_the_server_searched():
    assert "answer.searched_doc_ids" in read(STATIC / "js" / "views" / "ask.js")


# --- Reports and Compare ---


def _body_fields(api, path: str) -> set[str]:
    schema = api.client.get("/openapi.json").json()
    ref = schema["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    return set(schema["components"]["schemas"][ref.split("/")[-1]]["properties"])


def test_reports_and_compare_send_the_fields_the_api_reads(api):
    source = read(STATIC / "js" / "api.js")
    report = re.search(r'request\(`/reports[^`]*`, jsonBody\("POST", \{([^}]*)\}', source).group(1)
    compare = re.search(r'request\(`/compare[^`]*`, jsonBody\("POST", \{([^}]*)\}', source).group(1)
    # Field names before ":" or written short ({ template }); arrays dropped first.
    sent = lambda body: {part.split(":")[0].strip()
                         for part in re.sub(r"\[[^\]]*\]", "x", body).split(",")}
    assert sent(report) == _body_fields(api, "/reports") == {"doc_ids", "template", "language"}
    assert sent(compare) == _body_fields(api, "/compare") == {"doc_ids", "language"}


def test_report_picker_allows_as_many_documents_as_the_server():
    from app import config

    script = read(STATIC / "js" / "views" / "reports.js")
    assert int(re.search(r"const MAX_DOCS = (\d+);", script).group(1)) == config.REPORT_MAX_DOCS
    library = read(STATIC / "js" / "views" / "library.js")
    assert f"slice(0, {config.REPORT_MAX_DOCS})" in library


def test_report_templates_come_from_the_sections_endpoint(api):
    # The template list is read from GET /sections, never typed into the page.
    script = read(STATIC / "js" / "views" / "reports.js")
    assert "s.report_templates" in script
    sections = api.client.get("/sections").json()
    assert all(s["report_templates"] for s in sections)


def test_saved_can_filter_every_kind_the_page_saves():
    kinds = set(re.findall(r'kind: "(\w+)"', all_js()))
    options = HTML.split('id="saved-kind"')[1].split("</select>")[0]
    assert kinds == set(re.findall(r'<option value="(\w+)"', options)) == {
        "answer", "passage", "overview", "report"}


def test_reports_and_compare_peek_before_spending_quota(api):
    # Each change of choice first asks for a cached result (cached_only=true, free); the
    # quota note is shown only when there is none. The full call is only in the submit.
    source = read(STATIC / "js" / "api.js")
    assert 'new URLSearchParams({ cached_only: "true" })' in source
    for path in ("/reports", "/compare"):
        params = api.client.get("/openapi.json").json()["paths"][path]["post"]["parameters"]
        assert "cached_only" in {p["name"] for p in params}
    for view, call in (("reports.js", "api.createReport("), ("compare.js", "api.compare(")):
        script = read(STATIC / "js" / "views" / view)
        calls = re.findall(re.escape(call) + r"[^;]*;", script)  # each whole statement
        assert len(calls) == 2, view
        assert sum(", true);" in c for c in calls) == 1, view
        assert "QUOTA_NOTE" in script and "note.hidden = true;  // shown below at no cost" in script


def test_compare_shows_the_text_the_server_sends():
    # a_text / b_text come with each part, so Compare makes no GET /chunks call of its own.
    script = read(STATIC / "js" / "views" / "compare.js")
    assert "getPassage" not in script
    assert "wordDiff(part.a_text, part.b_text)" in script


def test_compare_never_asks_the_ai_to_highlight_words():
    # The highlighted words come from diff.js (code); the AI only writes the differences.
    script = read(STATIC / "js" / "views" / "compare.js")
    assert 'from "../diff.js"' in script and "wordDiff(" in script


WORD_DIFF_CASES = [
    # (A, B, expected runs as [op, text])
    ("Notice is 30 days.", "Notice is 30 days.", [["same", "Notice is 30 days."]]),
    ("Notice is 30 days in writing.", "Notice is 60 days in writing.",
     [["same", "Notice is"], ["removed", "30"], ["added", "60"], ["same", "days in writing."]]),
    ("Rent is Rs 25,000.", "Rent is Rs 25,000 plus GST.",
     [["same", "Rent is Rs"], ["removed", "25,000."], ["added", "25,000 plus GST."]]),
    ("The tenant pays  the\nelectricity bill.", "The tenant pays the electricity bill.",
     [["same", "The tenant pays the electricity bill."]]),  # spacing is not a change
    ("", "New clause.", [["added", "New clause."]]),
    ("Old clause.", "", [["removed", "Old clause."]]),
]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_word_diff_marks_exactly_the_words_that_changed():
    script = f"""
        import {{ wordDiff, sideOf }} from {json.dumps((STATIC / "js" / "diff.js").as_uri())};
        const cases = {json.dumps(WORD_DIFF_CASES)};
        console.log(JSON.stringify(cases.map(([a, b]) => {{
          const runs = wordDiff(a, b);
          const words = (rs) => rs.map((r) => r.text).join(" ");
          return {{ runs: runs.map((r) => [r.op, r.text]),
                   a: words(sideOf(runs, "a")), b: words(sideOf(runs, "b")) }};
        }})));
    """
    result = subprocess.run(["node", "--input-type=module", "-e", script],
                            capture_output=True, text=True, encoding="utf-8", check=True)
    for (a, b, expected), got in zip(WORD_DIFF_CASES, json.loads(result.stdout)):
        assert got["runs"] == expected, (a, b)
        # Each side, read on its own, is its passage with the spacing tidied.
        assert got["a"] == " ".join(a.split()) and got["b"] == " ".join(b.split())
