"""Tests for services/extract.py. Every test file is built here, in memory."""

import io

import docx
import pymupdf
import pytest
from docx.oxml import OxmlElement

from app.errors import UnreadableFileError, UnsupportedFileError
from app.services.extract import extract_pages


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
