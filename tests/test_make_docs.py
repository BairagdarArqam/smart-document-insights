"""Tests for the evaluation document generator in eval/make_docs.py.

These build a few documents into memory (no files written) and read them back with
our own extractor. They need the optional "eval" packages; without them they are skipped.
"""

import re

import pytest

pytest.importorskip("fpdf")
pytest.importorskip("uharfbuzz")
pytest.importorskip("yaml")

from app.errors import UnreadableFileError  # noqa: E402
from app.services.extract import extract_pages  # noqa: E402
from eval import financials, make_docs  # noqa: E402


@pytest.fixture(scope="module")
def sheets() -> dict:
    return make_docs.load_sheets()


def test_marathi_reads_back_exactly(sheets):
    sheet = sheets["legal_divorce_mr"]
    data = make_docs.build(sheet, sheets)
    full_text = make_docs.normalise(" ".join(text for _, text in make_docs.page_texts(data, sheet["filename"])))
    for block in sheet["blocks"]:
        for paragraph in block.get("paragraphs", []):
            assert make_docs.normalise(paragraph) in full_text


def test_hindi_document_passes_its_check(sheets):
    sheet = sheets["legal_rent_agreement_hi"]
    entry = make_docs.check(sheet, make_docs.build(sheet, sheets))
    assert entry["facts"]["rent"]["page_start"] == 1


def test_clause_runs_over_a_page_break(sheets):
    sheet = sheets["legal_leave_licence_pune"]
    entry = make_docs.check(sheet, make_docs.build(sheet, sheets))
    clauses = entry["cross_page_clauses"]
    assert clauses
    for clause in clauses:
        assert clause["page_end"] == clause["page_start"] + 1


CROSS_PAGE_SHEETS = [
    "legal_leave_licence_pune", "legal_rent_agreement_hi", "legal_divorce_mr", "legal_nda_mutual",
    "legal_service_agreement_v1", "legal_employment_agreement", "biz_business_plan", "biz_market_research",
]


@pytest.mark.parametrize("sheet_id", CROSS_PAGE_SHEETS)
def test_cross_page_clause_has_no_blank_space_above_it(sheets, sheet_id):
    # The page is filled with lead-in text, not left half empty, so it looks like a real
    # document that happens to break in the middle of a clause.
    sheet = sheets[sheet_id]
    data = make_docs.build(sheet, sheets)
    entry = make_docs.check(sheet, data)
    for clause in entry["cross_page_clauses"]:
        assert clause["page_end"] == clause["page_start"] + 1
        assert make_docs.largest_gap(data, clause["page_start"]) <= make_docs.MAX_GAP


def test_only_the_chosen_documents_have_a_cross_page_clause(sheets):
    marked = {sid for sid, sheet in sheets.items()
              if any(block.get("cross_page_break") for block in sheet.get("blocks", []))}
    assert marked == set(CROSS_PAGE_SHEETS)


@pytest.mark.parametrize("sheet_id", ["biz_business_plan", "biz_market_research"])
def test_business_reports_are_10_to_15_pages(sheets, sheet_id):
    sheet = sheets[sheet_id]
    entry = make_docs.check(sheet, make_docs.build(sheet, sheets))
    assert 10 <= entry["pages"] <= 15


def test_lead_in_that_is_too_short_is_an_error(sheets):
    sheet = dict(sheets["legal_nda_mutual"])
    sheet["blocks"] = [{key: value for key, value in block.items() if key != "lead_in"}
                       for block in sheet["blocks"]]
    with pytest.raises(ValueError, match="lead_in"):
        make_docs.build(sheet, sheets)


def test_table_row_with_the_wrong_column_count_is_an_error():
    table = {"header": ["Month", "Revenue", "Cost"], "rows": [["Month 1", "4.6", "2.3"],
                                                              ["Month 2", "6.2"]]}
    with pytest.raises(ValueError, match="2 cells but the header has 3"):
        make_docs.check_table(table)


def test_every_table_in_the_fact_sheets_matches_its_header(sheets):
    # Fact-sheet tables only; the financial reports' tables are built in code and are
    # checked when the documents are rendered.
    for sheet_id, sheet in sheets.items():
        for block in sheet.get("blocks", []):
            if "table" in block:
                make_docs.check_table(block["table"])


@pytest.mark.parametrize("sheet_id", ["legal_leave_licence_pune", "legal_divorce_mr", "edge_docx_notice"])
def test_rebuild_gives_identical_bytes(sheets, sheet_id):
    sheet = sheets[sheet_id]
    assert make_docs.build(sheet, sheets) == make_docs.build(sheet, sheets)


def test_password_pdf_cannot_be_read(sheets):
    sheet = sheets["edge_password_pdf"]
    with pytest.raises(UnreadableFileError):
        extract_pages(make_docs.build(sheet, sheets), sheet["filename"])


def test_blank_pdf_has_no_text(sheets):
    sheet = sheets["edge_blank_pdf"]
    pages = extract_pages(make_docs.build(sheet, sheets), sheet["filename"])
    assert all(not page.text for page in pages)


def test_quarters_add_up_to_the_year(sheets):
    company = sheets["fin_company_vindhya"]
    quarters = [financials.results(company, f"FY26Q{i}") for i in range(1, 5)]
    year = financials.add_up(quarters)
    assert year["revenue"] == pytest.approx(sum(q["revenue"] for q in quarters))
    assert year["revenue"] == pytest.approx(3195.25)
    # Segments always add up to revenue, in every quarter.
    for quarter in quarters:
        assert sum(quarter["segments"].values()) == pytest.approx(quarter["revenue"])


def test_split_keeps_the_exact_total():
    parts = financials.split(246.30, [24, 21, 14, 11, 8, 6, 5, 4, 3, 2, 1.5, 0.5])
    assert round(sum(parts), 2) == 246.30


def test_marathi_headings_are_found_from_bold_and_size(sheets):
    # The Marathi agreement's headings have no numbers or keywords: only their bold,
    # larger font marks them as headings.
    sheet = sheets["legal_divorce_mr"]
    pages = extract_pages(make_docs.build(sheet, sheets), sheet["filename"])
    found = [h for p in pages for h in (p.headings or [])]
    for heading in ["पक्षकार", "पार्श्वभूमी", "अटी व शर्ती"]:
        assert heading in found


# --- The annual report agrees with the quarterly reports ---

DOCS = make_docs.DOCS
QUARTERLY = [f"vindhya_agro_q{i}_fy26_results.pdf" for i in range(1, 5)]
ANNUAL = "vindhya_agro_annual_report_fy26.pdf"
AMOUNT = re.compile(r"-?[\d,]+\.\d\d")


@pytest.fixture(scope="module")
def committed_text() -> dict[str, str]:
    """The committed documents, read back with our own extractor, as the app would."""
    return {name: "\n".join(p.text for p in extract_pages((DOCS / name).read_bytes(), name))
            for name in QUARTERLY + [ANNUAL]}


def row(text: str, label: str) -> list[float]:
    """The amounts on the first table row "| label | ... |", in order."""
    lines = [line for line in text.splitlines() if line.startswith(f"| {label} |")]
    assert lines, f"no row {label!r}"
    cells = [cell.strip() for cell in lines[0].strip("|").split("|")[1:]]
    return [float(cell.replace(",", "")) for cell in cells if AMOUNT.fullmatch(cell)]


def statement(text: str, heading: str) -> str:
    """One statement of the annual report, from its heading to the next statement."""
    start = text.index(heading)
    ends = [text.find(h, start + 1) for h in ("Statement of", "Cash Flow Statement", "For Joshi Bhandari")]
    return text[start:min(e for e in ends if e != -1)]


@pytest.mark.parametrize("quarterly_label, annual_label", [
    ("Revenue from operations", "Revenue from operations"),
    ("Profit before tax", "Profit before tax"),
    ("Net profit for the period", "Profit for the year"),
])
def test_annual_figures_are_the_sum_of_the_four_quarterly_reports(committed_text, quarterly_label, annual_label):
    profit_and_loss = statement(committed_text[ANNUAL], "Statement of Profit and Loss")
    this_year, last_year = row(profit_and_loss, annual_label)
    quarters = [row(committed_text[name], quarterly_label) for name in QUARTERLY]
    # Column 1 is the quarter itself; column 3 is the same quarter last year.
    assert this_year == pytest.approx(sum(q[0] for q in quarters), abs=0.011)
    assert last_year == pytest.approx(sum(q[2] for q in quarters), abs=0.011)


def test_annual_balance_sheet_balances_and_matches_the_cash_flow(committed_text):
    balance_sheet = statement(committed_text[ANNUAL], "Balance Sheet as at")
    cash_flow = statement(committed_text[ANNUAL], "Cash Flow Statement")
    assert row(balance_sheet, "Total assets") == row(balance_sheet, "Total equity and liabilities")
    assert row(balance_sheet, "Cash and cash equivalents") == row(cash_flow, "Cash and cash equivalents at the end of the year")


def test_annual_report_is_mostly_text(committed_text):
    pages = extract_pages((DOCS / ANNUAL).read_bytes(), ANNUAL)
    with_tables = [p.page for p in pages if "\n| --- |" in p.text]
    assert len(pages) >= 100
    assert len(with_tables) <= 6, with_tables

