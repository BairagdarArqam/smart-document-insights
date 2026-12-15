"""Tests for services/extract.py. Every test file is built here, in memory."""

import io

import docx
import pymupdf
import pytest
from docx.oxml import OxmlElement

from app import config
from app.errors import UnreadableFileError, UnsupportedFileError
from app.services.extract import (
    _join_hyphenated_lines,
    _remove_repeated_edges,
    _table_rows,
    extract_pages,
)


def make_pdf(page_texts: list[str], **save_options) -> bytes:
    pdf = pymupdf.open()
    for text in page_texts:
        page = pdf.new_page()
        if text:
            page.insert_text((72, 72), text)
    return pdf.tobytes(**save_options)


def docx_bytes(document) -> bytes:
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


# --- PDF ---


def test_pdf_pages_are_numbered_from_one_with_their_own_text():
    data = make_pdf(
        [
            "First page talks about the rent amount.",
            "Second page covers the security deposit.",
            "Third page explains how to end the agreement.",
        ]
    )
    pages = extract_pages(data, "lease.pdf")
    assert [p.page for p in pages] == [1, 2, 3]
    assert "rent amount" in pages[0].text
    assert "security deposit" in pages[1].text
    assert "end the agreement" in pages[2].text
    assert not any(p.is_scan for p in pages)


def test_pdf_page_with_almost_no_text_is_marked_as_scan():
    data = make_pdf(["A normal page with enough words on it.", "", "p3"])
    pages = extract_pages(data, "scan.pdf")
    assert [p.is_scan for p in pages] == [False, True, True]
    assert pages[1].text == "" and pages[2].text == ""


# --- Repeated headers and footers ---


TOPICS = ["rent", "deposit", "repairs", "notice", "parking"]


def body(n: int) -> str:
    # Real pages differ in their words, not only in their numbers.
    topic = TOPICS[n - 1]
    return f"This page explains the {topic} rules.\nMore about {topic} follows here."


def test_footer_with_changing_page_numbers_is_removed():
    texts = [f"{body(n)}\nAcme Ltd · Page {n} of 4" for n in range(1, 5)]
    cleaned = _remove_repeated_edges(texts)
    assert all("Acme Ltd" not in t for t in cleaned)
    assert all(f"More about {TOPICS[n - 1]}" in cleaned[n - 1] for n in range(1, 5))


def test_repeated_top_header_is_removed():
    texts = [f"ANNUAL REPORT 2024-25\n{body(n)}" for n in range(1, 4)]
    assert all("ANNUAL REPORT" not in t for t in _remove_repeated_edges(texts))


def test_line_on_fewer_than_half_the_pages_is_kept():
    texts = [f"{body(n)}\nDraft" if n == 1 else body(n) for n in range(1, 5)]
    assert "Draft" in _remove_repeated_edges(texts)[0]


def test_repeated_line_in_the_middle_of_a_page_is_kept():
    # The same line repeats on every page, but never in the top or bottom two lines.
    texts = [f"Top {n}\nAlso top {n}\nConfidential\nBottom {n}\nAlso bottom {n}" for n in range(1, 4)]
    assert all("Confidential" in t for t in _remove_repeated_edges(texts))


def test_one_page_document_is_unchanged():
    texts = [f"{body(1)}\nPage 1 of 1"]
    assert _remove_repeated_edges(texts) == texts


def test_two_page_document_needs_the_line_on_both_pages():
    only_once = [f"{body(1)}\nPage 1 of 2", body(2)]
    assert "Page 1 of 2" in _remove_repeated_edges(only_once)[0]
    on_both = [f"{body(1)}\nPage 1 of 2", f"{body(2)}\nPage 2 of 2"]
    assert all("Page" not in t for t in _remove_repeated_edges(on_both))


def test_bare_page_numbers_that_count_up_are_removed():
    texts = [f"{body(n)}\n{n}" for n in range(1, 5)]
    assert [t.splitlines()[-1] for t in _remove_repeated_edges(texts)] == [
        f"More about {TOPICS[n - 1]} follows here." for n in range(1, 5)
    ]


def test_a_repeated_number_that_is_not_a_page_number_is_kept():
    # A table that ends with the cell "6" on every page: the same number, not counting up.
    texts = [f"{body(n)}\n6" for n in range(1, 5)]
    assert all(t.endswith("6") for t in _remove_repeated_edges(texts))


def test_devanagari_page_numbers_are_matched():
    texts = [f"कलम {n} मधील मजकूर\nपुढील ओळ {n}\nपृष्ठ {'१२३'[n - 1]}" for n in range(1, 4)]
    assert all("पृष्ठ" not in t for t in _remove_repeated_edges(texts))


def test_pdf_footer_is_removed_and_page_numbers_stay_correct():
    texts = [f"{body(n)}\nAcme Ltd - Page {n} of 3" for n in range(1, 4)]
    pages = extract_pages(make_pdf(texts), "lease.pdf")
    assert [p.page for p in pages] == [1, 2, 3]
    assert all("Acme Ltd" not in p.text for p in pages)
    assert "deposit rules" in pages[1].text


def test_page_with_only_a_footer_keeps_its_number_and_counts_as_a_scan():
    texts = [f"{body(n)}\nAcme Ltd - Page {n} of 3" for n in (1, 2)]
    texts.append("Acme Ltd - Page 3 of 3")
    pages = extract_pages(make_pdf(texts), "mixed.pdf")
    assert [p.page for p in pages] == [1, 2, 3]
    assert pages[2].is_scan and pages[2].text == ""
    assert not pages[0].is_scan


# --- Words split by a hyphen at a line end ---


@pytest.mark.parametrize(
    "text, expected",
    [
        ("detecting halluci-\nnation in answers", "detecting hallucination in answers"),
        ("we train Self-\nRAG on 150k pairs", "we train Self-RAG on 150k pairs"),
        ("during the COVID-\n19 lockdown", "during the COVID-19 lockdown"),
        ("a soft hy\u00ad\nphen here", "a soft hyphen here"),
        ("spaces after the fo-  \n  cus", "spaces after the focus"),
    ],
)
def test_split_words_are_joined(text, expected):
    assert _join_hyphenated_lines(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "a well-known clause stays as it is",  # hyphen in the middle of a line
        "Items:\n- rent\n- deposit",  # list dashes
        "पती-\nपत्नी दोघेही सहमत आहेत",  # Devanagari: never joined
        "the amount is 5 -\nfive",  # a hyphen after a space is not a split word
    ],
)
def test_other_hyphens_and_line_breaks_are_kept(text):
    assert _join_hyphenated_lines(text) == text


def test_a_word_split_across_pages_is_not_joined():
    texts = ["This page explains the deposit rules and its refun-", "dable part follows on the next page."]
    pages = extract_pages(make_pdf(texts), "split.pdf")
    assert pages[0].text.endswith("refun-")
    assert pages[1].text.startswith("dable")


def test_pdf_text_has_split_words_joined():
    pages = extract_pages(make_pdf(["Ragas checks the faithful-\nness of the generated answer."]), "paper.pdf")
    assert "faithfulness of the generated answer" in pages[0].text


# --- Tables ---


def table_pdf(rows: list[list[str]], before: str, after: str, height: int = 30) -> bytes:
    """A page with a paragraph, a bordered table drawn cell by cell, then a paragraph."""
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), before)
    top, width = 100, 110
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = pymupdf.Rect(72 + c * width, top + r * height, 72 + (c + 1) * width, top + (r + 1) * height)
            page.draw_rect(cell, color=(0, 0, 0), width=0.8)
            page.insert_text((cell.x0 + 4, cell.y0 + 12), value, fontsize=9)
    page.insert_text((72, top + len(rows) * height + 30), after)
    return pdf.tobytes()


ROWS = [["Priority", "Response time", "Resolution"], ["P1", "1 hour", "6 hours"], ["P2", "4 hours", "1 day"]]


def test_table_is_written_as_rows_under_its_header_in_place():
    data = table_pdf(ROWS, "The service levels are below.", "Credits apply after two misses.")
    text = extract_pages(data, "sla.pdf")[0].text
    assert text.splitlines() == [
        "The service levels are below.",
        "| Priority | Response time | Resolution |",
        "| --- | --- | --- |",
        "| P1 | 1 hour | 6 hours |",
        "| P2 | 4 hours | 1 day |",
        "Credits apply after two misses.",
    ]


class FakeTable:
    """Stands in for a PyMuPDF table, to test how we write one out."""

    def __init__(self, names, rows, external=False):
        self.header = type("Header", (), {"names": names, "external": external})()
        self._rows = rows

    def extract(self):
        return self._rows


def test_a_cell_written_on_several_lines_becomes_one_line():
    # PyMuPDF returns a multi-line cell with line breaks, e.g. "Quarter\nended 30\nJune 2025".
    table = FakeTable(["Particulars", "Quarter\nended 30\nJune 2025"],
                      [["Particulars", "Quarter\nended 30\nJune 2025"], ["Revenue", "768.60"]])
    assert _table_rows(table).splitlines() == [
        "| Particulars | Quarter ended 30 June 2025 |",
        "| --- | --- |",
        "| Revenue | 768.60 |",
    ]


def test_a_header_found_above_the_table_is_not_repeated_as_a_row():
    table = FakeTable(["Item", "Value"], [["Payback", "3.6 years"]], external=True)
    assert _table_rows(table).splitlines()[2] == "| Payback | 3.6 years |"


def test_empty_cells_and_pipes_in_cells_are_safe():
    table = FakeTable(["Item", None], [["Item", None], ["A | B", None]])
    assert _table_rows(table).splitlines() == ["| Item |  |", "| --- | --- |", "| A / B |  |"]


def test_an_empty_header_cell_stays_as_an_empty_column():
    rows = [["", "Faith.", "Ans. Rel."], ["Ragas", "0.95", "0.78"]]
    text = extract_pages(table_pdf(rows, "Table 1 below.", "End of table."), "t.pdf")[0].text
    assert "|  | Faith. | Ans. Rel. |" in text
    assert "| Ragas | 0.95 | 0.78 |" in text


def test_a_page_without_drawn_lines_skips_table_detection(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("find_tables should not be called")

    monkeypatch.setattr(pymupdf.Page, "find_tables", fail)
    pages = extract_pages(make_pdf(["Plain text with no table and no lines at all."]), "plain.pdf")
    assert "no table" in pages[0].text


def test_table_detection_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(config, "DETECT_TABLES", False)
    text = extract_pages(table_pdf(ROWS, "Above.", "Below."), "sla.pdf")[0].text
    assert "|" not in text
    assert "Response time" in text


def test_a_table_header_repeated_at_the_top_of_pages_is_kept():
    header = "| Month | Revenue |\n| --- | --- |"
    texts = [f"{header}\n| {m} | {n} |\n{body(n)}" for n, m in enumerate(["April", "May", "June"], start=1)]
    assert all(t.startswith("| Month | Revenue |") for t in _remove_repeated_edges(texts))


# --- Headings from font size and bold ---

BODY = [
    "The tenant pays the rent before the fifth day of each month by bank transfer.",
    "Late payment attracts a charge of two hundred rupees for each day of delay.",
    "The deposit is refunded within fifteen days after the keys are handed back.",
    "Either party may end the licence by giving one month of written notice.",
]


def styled_pdf(items: list[tuple[str, float, str]]) -> bytes:
    """One page of (text, font size, font name) lines. "helv" is regular, "hebo" bold."""
    pdf = pymupdf.open()
    page = pdf.new_page()
    y = 72
    for text, size, font in items:
        page.insert_text((72, y), text, fontsize=size, fontname=font)
        y += size * 1.6 * (text.count("\n") + 1)
    return pdf.tobytes()


def test_a_larger_line_is_a_heading():
    pages = extract_pages(styled_pdf([("Payment Terms", 16, "helv")] + [(b, 10, "helv") for b in BODY]), "a.pdf")
    assert pages[0].headings == ["Payment Terms"]


def test_a_bold_line_at_body_size_is_a_heading():
    pages = extract_pages(styled_pdf([("Security deposit", 10, "hebo")] + [(b, 10, "helv") for b in BODY]), "a.pdf")
    assert pages[0].headings == ["Security deposit"]


def test_a_paragraph_starting_with_a_bold_word_is_not_a_heading():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_htmlbox(
        pymupdf.Rect(72, 72, 520, 300),
        "<p><b>Faithfulness</b> We say that the answer is faithful to the context.</p>"
        + "".join(f"<p>{b}</p>" for b in BODY),
    )
    pages = extract_pages(pdf.tobytes(), "a.pdf")
    assert "Faithfulness" not in (pages[0].headings or [])


def test_a_heading_wrapped_over_two_lines_stays_one_heading():
    pages = extract_pages(styled_pdf([("Report on Corporate\nGovernance", 16, "helv")] + [(b, 10, "helv") for b in BODY]), "a.pdf")
    assert pages[0].headings == ["Report on Corporate\nGovernance"]


def test_a_wrapped_heading_ending_in_a_number_stays_whole():
    items = [("Results for the Quarter Ended 30 September", 16, "helv"), ("2025", 16, "helv")]
    pages = extract_pages(styled_pdf(items + [(b, 10, "helv") for b in BODY]), "a.pdf")
    assert pages[0].headings == ["Results for the Quarter Ended 30 September\n2025"]


def test_sideways_text_is_never_a_heading():
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Payment Terms", fontsize=16)
    page.insert_text((30, 500), "arXiv:2401.00001v1 [cs.CL] 1 Jan 2024", fontsize=20, rotate=90)
    for i, b in enumerate(BODY):
        page.insert_text((72, 110 + i * 16), b, fontsize=10)
    assert extract_pages(pdf.tobytes(), "a.pdf")[0].headings == ["Payment Terms"]


def test_a_pdf_without_any_formatting_leaves_headings_to_the_text_rules():
    pages = extract_pages(styled_pdf([(b, 10, "helv") for b in BODY]), "a.pdf")
    assert pages[0].headings is None


def test_a_document_printed_all_in_bold_has_no_bold_headings():
    pages = extract_pages(styled_pdf([("Short bold line", 10, "hebo")] + [(b, 10, "hebo") for b in BODY]), "a.pdf")
    assert pages[0].headings is None


def test_word_heading_styles_and_bold_paragraphs_are_headings():
    document = docx.Document()
    document.add_heading("Notice of Relocation", level=1)
    document.add_paragraph("All employees are informed that the office will move.")
    document.add_paragraph().add_run("Transport").bold = True
    document.add_paragraph("Buses will run on four new routes.")
    pages = extract_pages(docx_bytes(document), "notice.docx")
    assert pages[0].headings == ["Notice of Relocation", "Transport"]


def test_word_file_without_headings_leaves_them_to_the_text_rules():
    document = docx.Document()
    document.add_paragraph("Just one plain paragraph of text.")
    assert extract_pages(docx_bytes(document), "plain.docx")[0].headings is None


def test_txt_has_no_formatting_for_headings():
    assert extract_pages("1. Rent\nThe rent is due monthly.".encode(), "a.txt")[0].headings is None


def test_extension_check_ignores_case():
    assert extract_pages(make_pdf(["Upper case extension still works."]), "A.PDF")


def test_corrupt_pdf_gives_friendly_error():
    with pytest.raises(UnreadableFileError):
        extract_pages(b"%PDF-1.7 this is not really a pdf", "broken.pdf")


def test_password_protected_pdf_gives_friendly_error():
    data = make_pdf(
        ["Secret contents of the file."],
        encryption=pymupdf.PDF_ENCRYPT_AES_256,
        user_pw="user",
        owner_pw="owner",
    )
    with pytest.raises(UnreadableFileError):
        extract_pages(data, "locked.pdf")


def test_unknown_extension_is_rejected():
    with pytest.raises(UnsupportedFileError):
        extract_pages(b"hello", "notes.odt")


# --- TXT ---


def test_txt_without_page_breaks_is_one_page():
    pages = extract_pages(b"line one\nline two\n", "a.txt")
    assert len(pages) == 1
    assert pages[0].text == "line one\nline two"


def test_txt_splits_on_form_feed():
    pages = extract_pages(b"page one\fpage two\fpage three", "a.txt")
    assert [p.text for p in pages] == ["page one", "page two", "page three"]
    assert [p.page for p in pages] == [1, 2, 3]


def test_txt_with_bom_is_read_without_the_marker():
    pages = extract_pages(b"\xef\xbb\xbfHello", "bom.txt")
    assert pages[0].text == "Hello"


def test_txt_keeps_hindi_and_marathi_text_unchanged():
    text = "भाडेकरूने दर महिन्याच्या पाच तारखेला भाडे द्यावे।\nकिराया हर महीने देना होगा।"
    pages = extract_pages(text.encode("utf-8"), "hi.txt")
    assert pages[0].text == text


def test_zero_width_spaces_are_removed_but_joiners_kept():
    text = "दि\u200bनांक क्\u200dष"  # a zero-width space, then a zero-width joiner
    pages = extract_pages(text.encode("utf-8"), "zw.txt")
    assert pages[0].text == "दिनांक क्\u200dष"


def test_txt_not_in_utf8_gives_friendly_error():
    with pytest.raises(UnreadableFileError, match="UTF-8"):
        extract_pages("café résumé".encode("cp1252"), "old.txt")


def test_whitespace_is_tidied_but_line_breaks_kept():
    pages = extract_pages(b"Heading   \n\n\n\n\nBody text  ", "a.txt")
    assert pages[0].text == "Heading\n\nBody text"


# --- DOCX ---


def test_docx_without_breaks_is_one_page():
    document = docx.Document()
    document.add_paragraph("First paragraph.")
    document.add_paragraph("Second paragraph.")
    pages = extract_pages(docx_bytes(document), "a.docx")
    assert len(pages) == 1
    assert pages[0].text == "First paragraph.\nSecond paragraph."


def test_docx_splits_on_manual_page_breaks():
    document = docx.Document()
    document.add_paragraph("Page one text.")
    document.add_page_break()
    document.add_paragraph("Page two text.")
    pages = extract_pages(docx_bytes(document), "a.docx")
    assert [p.text for p in pages] == ["Page one text.", "Page two text."]


def test_docx_splits_on_word_last_rendered_markers():
    document = docx.Document()
    document.add_paragraph("Page one text.")
    paragraph = document.add_paragraph()
    paragraph.add_run()._r.append(OxmlElement("w:lastRenderedPageBreak"))
    paragraph.add_run("Page two text.")
    pages = extract_pages(docx_bytes(document), "a.docx")
    assert [p.text for p in pages] == ["Page one text.", "Page two text."]


def test_docx_break_and_marker_at_same_spot_make_one_boundary():
    document = docx.Document()
    document.add_paragraph("Page one text.")
    document.add_page_break()
    paragraph = document.add_paragraph()
    paragraph.add_run()._r.append(OxmlElement("w:lastRenderedPageBreak"))
    paragraph.add_run("Page two text.")
    pages = extract_pages(docx_bytes(document), "a.docx")
    assert [p.page for p in pages] == [1, 2]


def test_docx_includes_table_text():
    document = docx.Document()
    document.add_paragraph("Before the table.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text = "Rent"
    table.cell(0, 1).text = "₹25,000"
    pages = extract_pages(docx_bytes(document), "a.docx")
    assert "Rent" in pages[0].text and "₹25,000" in pages[0].text


def test_corrupt_docx_gives_friendly_error():
    with pytest.raises(UnreadableFileError):
        extract_pages(b"PK not really a zip", "broken.docx")
