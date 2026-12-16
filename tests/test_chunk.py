"""Tests for services/chunk.py."""

from pathlib import Path

import pytest

from app import config
from app.schemas import ExtractedPage
from app.services.chunk import chunk_pages, heading_blocks, is_heading
from app.services.extract import extract_pages
from app.services.rank import rank_sections


def page(number: int, text: str, is_scan: bool = False, headings: list[str] | None = None) -> ExtractedPage:
    return ExtractedPage(page=number, text=text, is_scan=is_scan, headings=headings)


def long_text(words: int, word: str = "rent") -> str:
    """Several paragraphs of numbered sentences, so every chunk is different."""
    sentences = [f"Sentence {i} is about the {word} and nothing else." for i in range(words)]
    paragraphs = [" ".join(sentences[i : i + 6]) for i in range(0, len(sentences), 6)]
    return "\n\n".join(paragraphs)


# --- Page ranges ---


def test_clause_over_a_page_break_stays_in_one_chunk_with_both_pages():
    pages = [
        page(1, long_text(18, "intro") + "\n\n7.2 Termination\nEither party may end this agreement by giving"),
        page(2, "thirty days written notice to the other party.\n\n" + long_text(18, "notice")),
    ]
    chunks = chunk_pages(pages, "ws", "doc")
    clause = "Either party may end this agreement by giving\nthirty days written notice"
    holding = [c for c in chunks if clause in c.text]
    assert len(holding) >= 1
    assert all((c.page_start, c.page_end) == (1, 2) for c in holding)


def test_chunk_inside_one_page_has_a_single_page_range():
    chunks = chunk_pages([page(5, long_text(300))], "ws", "doc")
    assert all((c.page_start, c.page_end) == (5, 5) for c in chunks)


def test_every_page_range_matches_where_the_text_came_from():
    # A different word on each page, so we can tell which page a sentence is from.
    pages = [page(1, long_text(40, "rent")), page(2, long_text(40, "deposit")), page(3, long_text(40, "fee"))]
    chunks = chunk_pages(pages, "ws", "doc")
    assert {c.page_start for c in chunks} | {c.page_end for c in chunks} == {1, 2, 3}
    for chunk in chunks:
        assert chunk.text[:40] in pages[chunk.page_start - 1].text
        assert chunk.text[-40:] in pages[chunk.page_end - 1].text


def test_page_range_spans_a_skipped_scanned_page():
    pages = [
        page(1, "The tenant agrees to pay the rent by"),
        page(2, "", is_scan=True),
        page(3, "the fifth day of every month."),
    ]
    chunks = chunk_pages(pages, "ws", "doc")
    assert len(chunks) == 1
    assert (chunks[0].page_start, chunks[0].page_end) == (1, 3)


# --- Sizes and overlap ---


def test_chunks_are_not_longer_than_the_limit():
    chunks = chunk_pages([page(1, long_text(300))], "ws", "doc")
    assert len(chunks) > 3
    assert all(len(c.text) <= config.CHUNK_SIZE for c in chunks)


def test_a_long_paragraph_that_gets_cut_has_overlapping_chunks():
    # One paragraph far longer than a chunk, so it must be cut at sentences.
    text = " ".join(f"Sentence {i} is about the rent and nothing else." for i in range(120))
    chunks = chunk_pages([page(1, text)], "ws", "doc")
    assert len(chunks) > 2
    for first, second in zip(chunks, chunks[1:]):
        # The next chunk starts with a sentence the previous chunk already had.
        first_sentence = second.text.split(". ")[0] + "."
        assert first_sentence in first.text


def test_a_cut_between_paragraphs_falls_on_the_paragraph_break():
    # Paragraphs longer than the overlap: the splitter keeps them whole and
    # does not repeat any of them in the next chunk.
    text = long_text(300)
    paragraphs = text.split("\n\n")
    chunks = chunk_pages([page(1, text)], "ws", "doc")
    assert len(chunks) > 2
    for chunk in chunks:
        assert chunk.text.split("\n\n")[0] in paragraphs
        assert chunk.text.split("\n\n")[-1] in paragraphs


def test_ids_and_indexes_run_across_the_whole_document():
    pages = [page(1, long_text(80)), page(2, long_text(80))]
    chunks = chunk_pages(pages, "ws", "doc")
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    assert [c.id for c in chunks] == [f"doc:{i}" for i in range(len(chunks))]
    assert all(c.workspace_id == "ws" and c.doc_id == "doc" for c in chunks)


def test_scanned_and_empty_pages_make_no_chunks():
    pages = [page(1, "", is_scan=True), page(2, "   \n "), page(3, "Real text on page three.")]
    chunks = chunk_pages(pages, "ws", "doc")
    assert [(c.page_start, c.page_end) for c in chunks] == [(3, 3)]


def test_no_pages_gives_no_chunks():
    assert chunk_pages([], "ws", "doc") == []


def test_marathi_text_splits_at_the_devanagari_full_stop():
    sentence = "भाडेकरूने दर महिन्याच्या पाच तारखेला ठरलेले भाडे मालकाला द्यावे"
    text = " ".join(f"{sentence} {i}।" for i in range(60))  # one long paragraph
    chunks = chunk_pages([page(1, text)], "ws", "doc")
    assert len(chunks) > 1
    # Every chunk except possibly the last ends at a full stop, not mid-sentence.
    assert all(c.text.endswith("।") for c in chunks[:-1])


# --- Headings ---


@pytest.mark.parametrize(
    "line",
    [
        "1. Definitions",
        "7.2 Termination",
        "IV. Payment Terms",
        "(a) Scope of Work",
        "Clause 7",
        "SCHEDULE A",
        "१. व्याख्या",
        "कलम ५",
        "धारा 12: भाडे",
    ],
)
def test_headings_are_recognised(line):
    assert is_heading(line)


@pytest.mark.parametrize(
    "line",
    [
        "The tenant shall pay rent on the fifth day of every month.",
        "1. The tenant shall pay the rent on time.",
        "भाडेकरूने भाडे द्यावे।",
        "Payment terms",
        "PAYMENT TERMS",  # ALL CAPS alone is not enough: "RAG" and "FY 2024-25" are not headings
        "",
        "SECTION " + "X" * 100,
    ],
)
def test_ordinary_lines_are_not_headings(line):
    assert not is_heading(line)


def test_chunk_gets_the_nearest_heading_above_it():
    # Each clause is long enough to fill several chunks.
    text = "1. Rent\n" + long_text(60, "rent") + "\n\n2. Deposit\n" + long_text(60, "deposit")
    chunks = chunk_pages([page(1, text)], "ws", "doc")
    only_rent = [c for c in chunks if "deposit" not in c.text.lower()]
    only_deposit = [c for c in chunks if "rent" not in c.text.lower()]
    assert only_rent and only_deposit
    assert {c.heading for c in only_rent} == {"1. Rent"}
    assert {c.heading for c in only_deposit} == {"2. Deposit"}


def test_heading_carries_over_to_the_next_page():
    pages = [
        page(1, "PAYMENT TERMS\n" + long_text(30, "rent"), headings=["PAYMENT TERMS"]),
        page(2, long_text(30, "fee"), headings=[]),
    ]
    chunks = chunk_pages(pages, "ws", "doc")
    assert any(c.page_start == 2 for c in chunks)
    assert {c.heading for c in chunks} == {"PAYMENT TERMS"}


def test_text_before_any_heading_has_no_heading():
    pages = [page(1, long_text(30, "intro"), headings=[]), page(2, "TERMS\n" + long_text(30, "rent"), headings=["TERMS"])]
    chunks = chunk_pages(pages, "ws", "doc")
    assert chunks[0].heading is None
    assert chunks[-1].heading == "TERMS"


# --- Section keys ---


def test_section_key_changes_when_the_heading_changes():
    pages = [
        page(1, long_text(30, "intro"), headings=[]),
        page(2, "RENT\n" + long_text(30, "rent"), headings=["RENT"]),
        page(3, "DEPOSIT\n" + long_text(30, "deposit"), headings=["DEPOSIT"]),
    ]
    chunks = chunk_pages(pages, "ws", "doc")
    expected = {None: "h0", "RENT": "h1", "DEPOSIT": "h2"}
    assert [c.section_key for c in chunks] == [expected[c.heading] for c in chunks]
    assert chunks[0].section_key == "h0" and chunks[-1].section_key == "h2"


def test_without_headings_chunks_are_grouped_in_fives():
    chunks = chunk_pages([page(1, long_text(400))], "ws", "doc")
    assert len(chunks) > 10
    assert [c.section_key for c in chunks] == [f"g{i // 5}" for i in range(len(chunks))]


# --- Tables ---

TABLE_HEADER = "| Month | Plant | Output (t) |\n| --- | --- | --- |"


def table_text(rows: int) -> str:
    months = ["April", "May", "June", "July", "August", "September"]
    lines = [f"| {months[i % 6]} {i} | Dewas flour mill line {i} | {1000 + i} |" for i in range(rows)]
    return TABLE_HEADER + "\n" + "\n".join(lines)


def test_a_chunk_that_starts_inside_a_table_gets_the_header_row():
    pages = [page(1, "Monthly production is shown below.\n" + table_text(60) + "\nThat ends the table.")]
    chunks = chunk_pages(pages, "ws", "doc")
    assert len(chunks) >= 3
    for chunk in chunks:
        if "| April 0 |" not in chunk.text and chunk.text.lstrip().startswith("|"):
            assert chunk.text.startswith(TABLE_HEADER)


def test_the_header_does_not_change_the_page_range():
    pages = [page(1, "Production below.\n" + table_text(30)), page(2, table_text(30)[len(TABLE_HEADER) + 1 :])]
    chunks = chunk_pages(pages, "ws", "doc")
    last = chunks[-1]
    assert last.text.startswith(TABLE_HEADER)
    assert last.page_start == 2


def test_text_after_a_table_gets_no_header():
    pages = [page(1, table_text(5) + "\n\n" + long_text(60, "notice"))]
    chunks = chunk_pages(pages, "ws", "doc")
    assert not chunks[-1].text.startswith(TABLE_HEADER)


def test_table_rows_are_never_headings():
    assert not is_heading("| 640 | people trained |")
    assert not is_heading("| PRIORITY | TIME |")


# --- Headings found by extract.py ---


def test_headings_from_extract_are_used_instead_of_text_rules():
    # "1. Rent" would match the text rules, but extract.py says only "Deposit" is a heading.
    pages = [page(1, "1. Rent\n" + long_text(20, "rent") + "\nDeposit\n" + long_text(60, "deposit"), headings=["Deposit"])]
    chunks = chunk_pages(pages, "ws", "doc")
    assert chunks[0].heading is None
    assert chunks[-1].heading == "Deposit"


def test_a_heading_wrapped_over_two_lines_is_one_heading():
    text = "Report on Corporate\nGovernance\n" + long_text(20, "board")
    chunks = chunk_pages([page(1, text, headings=["Report on Corporate\nGovernance"])], "ws", "doc")
    assert chunks[0].heading == "Report on Corporate Governance"


def test_marathi_headings_from_extract_are_used():
    text = "पक्षकार\nपहिला पक्षकार पुणे येथे राहतो।\nअटी व शर्ती\n" + "पती पत्नीला पोटगी देईल। " * 80
    chunks = chunk_pages([page(1, text, headings=["पक्षकार", "अटी व शर्ती"])], "ws", "doc")
    assert chunks[-1].heading == "अटी व शर्ती"


def test_text_rules_are_used_when_the_file_has_no_formatting():
    chunks = chunk_pages([page(1, "1. Rent\n" + long_text(20, "rent"))], "ws", "doc")
    assert chunks[0].heading == "1. Rent"



# --- Cutting at headings: a chunk never runs across a heading ---


def test_short_clauses_each_start_their_own_chunk():
    """Three short clauses fit in one 1,200-character chunk, but each gets its own, so
    every heading becomes a section (before, only the first one did)."""
    text = ("1. Rent\nThe rent is Rs 9,000 a month.\n"
            "2. Deposit\nThe deposit is Rs 50,000.\n"
            "3. Notice\nEither party gives one month's notice.")
    headings = ["1. Rent", "2. Deposit", "3. Notice"]
    chunks = chunk_pages([page(1, text, headings=headings)], "ws", "doc")
    assert [c.heading for c in chunks] == headings
    assert chunks[2].text == "3. Notice\nEither party gives one month's notice."
    assert len({c.section_key for c in chunks}) == 3


def test_a_heading_with_nothing_under_it_joins_the_next_block():
    """ "PART A" sits right above "1. Definitions": one chunk, under the more specific
    heading. A two-line clause with text of its own stays separate however short."""
    text = ("PART A\n1. Definitions\nRent means the monthly licence fee.\n"
            "2. Term\nEleven months.")
    blocks = heading_blocks(text, [(0, "PART A"), (7, "1. Definitions"),
                                   (text.index("2. Term"), "2. Term")])
    assert [(text[s:e].split("\n")[0], h) for s, e, h in blocks] == [
        ("PART A", "1. Definitions"), ("2. Term", "2. Term")]


def test_a_wrapped_heading_with_nothing_under_it_also_joins_the_next_block():
    """ "C\nRESULTS" is one heading over two lines (as extract.py gives it), right above
    "C.1\nANALYSIS": both have nothing under them, so they join the analysis text."""
    text = "C\nRESULTS\nC.1\nANALYSIS\nRetrieval helps most on long-form tasks."
    blocks = heading_blocks(text, [(0, "C RESULTS"), (text.index("C.1"), "C.1 ANALYSIS")])
    assert blocks == [(0, len(text), "C.1 ANALYSIS")]


def test_a_heading_is_placed_where_it_starts_a_line_not_in_the_contents():
    text = ("Contents: 1. Key Findings; 2. Method\n"
            "1. Key Findings\nMost buyers want electric.\n2. Method\nWe asked 1,200 people.")
    chunks = chunk_pages([page(1, text, headings=["1. Key Findings", "2. Method"])], "ws", "doc")
    assert chunks[0].text == "Contents: 1. Key Findings; 2. Method"
    assert chunks[0].heading is None
    assert [c.heading for c in chunks[1:]] == ["1. Key Findings", "2. Method"]


def test_text_before_the_first_heading_is_its_own_block():
    text = "Agreement made at Pune.\n1. Rent\nRs 9,000."
    blocks = heading_blocks(text, [(text.index("1. Rent"), "1. Rent")])
    assert [h for _, _, h in blocks] == [None, "1. Rent"]


def test_board_minutes_every_agenda_item_is_a_section():
    """The real test document: agenda items 1, 3, 5 and 6 used to vanish inside the
    chunk of the item before them, and item 3's text was filed under item 2."""
    path = Path(__file__).parent.parent / "eval" / "docs" / "board_minutes_suryoday_textiles.pdf"
    pages = extract_pages(path.read_bytes(), path.name)
    chunks = chunk_pages(pages, "ws", "minutes")
    items = ["1. Quorum and Leave of Absence", "2. Minutes of the Previous Meeting",
             "3. Unaudited Results for the Quarter Ended 31st December, 2025",
             "4. Expansion of the Weaving Unit at Shiroli", "5. Interim Dividend",
             "6. Appointment of Internal Auditors", "7. Any Other Business"]
    headings = [c.heading for c in chunks]
    assert all(item in headings for item in items)
    # Item 3's text is under item 3, not item 2.
    results = next(c for c in chunks if c.text.startswith("3. Unaudited Results"))
    assert results.heading == items[2]
    assert not any(c.heading == items[1] and "Unaudited Results" in c.text for c in chunks)
    # And the Overview's ranking sees all seven.
    titles = {s.title for s in rank_sections(chunks, {}, [], {})}
    assert set(items) <= titles
