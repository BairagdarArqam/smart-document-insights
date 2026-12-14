"""Tests for the evaluation document generator in eval/make_docs.py.

These build a few documents into memory (no files written) and read them back with
our own extractor. They need the optional "eval" packages; without them they are skipped.
"""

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
