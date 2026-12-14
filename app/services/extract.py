"""Turn an uploaded file into a list of pages with their text.

Page numbers matter: every citation points at one, so they must match what the user
sees in their PDF viewer (page 1 is the first page).

- PDF: PyMuPDF gives the text of each real page.
- TXT: no pages, unless the file contains form-feed characters (\\f), which mark them.
- DOCX: Word only works out page numbers when it displays the document. We split
  on manual page breaks and on the page-break markers Word saves from its last display.
  Files with neither come back as a single page.
"""

import io
import logging
import re
from pathlib import Path

import docx
import pymupdf
from docx.oxml.ns import qn

from app import config
from app.errors import UnreadableFileError, UnsupportedFileError
from app.schemas import ExtractedPage

logger = logging.getLogger(__name__)

SUPPORTED = (".pdf", ".txt", ".docx")

UNREADABLE = "We couldn't read this file. It may be damaged or password-protected."


def extract_pages(data: bytes, filename: str) -> list[ExtractedPage]:
    """Return the file's pages in order, numbered from 1."""
    extension = Path(filename).suffix.lower()
    if extension == ".pdf":
        return _pdf_pages(data)
    if extension == ".txt":
        return _txt_pages(data)
    if extension == ".docx":
        return _docx_pages(data)
    raise UnsupportedFileError("Please upload a PDF, DOCX or TXT file.")


def _clean(text: str) -> str:
    """Tidy whitespace but keep line breaks, which chunking uses to find headings."""
    # Zero-width spaces are invisible but split words, so a search for the word fails.
    # Some PDF writers put them inside Hindi and Marathi words. (Zero-width *joiners*
    # are kept: they change how Devanagari letters join.)
    text = text.replace("\u200b", "")
    lines = [line.rstrip() for line in text.splitlines()]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)  # at most one blank line in a row
    return text.strip()


def _numbered(texts: list[str]) -> list[ExtractedPage]:
    return [ExtractedPage(page=i, text=_clean(t)) for i, t in enumerate(texts, start=1)]


def _pdf_pages(data: bytes) -> list[ExtractedPage]:
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        logger.warning("PyMuPDF could not open the file", exc_info=True)
        raise UnreadableFileError(UNREADABLE) from None
    with pdf:
        if pdf.needs_pass:
            raise UnreadableFileError(UNREADABLE)
        pages = []
        for number, page in enumerate(pdf, start=1):
            text = _clean(page.get_text())
            # Almost no text usually means the page is a scanned image.
            is_scan = len(text) < config.MIN_PAGE_CHARS
            pages.append(
                ExtractedPage(page=number, text="" if is_scan else text, is_scan=is_scan)
            )
    return pages


def _txt_pages(data: bytes) -> list[ExtractedPage]:
    try:
        # "utf-8-sig" also removes the invisible marker (BOM) some Windows editors add.
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise UnreadableFileError(
            "This text file isn't saved as UTF-8. Please save it as UTF-8 and upload again."
        ) from None
    return _numbered(text.split("\f"))


def _docx_pages(data: bytes) -> list[ExtractedPage]:
    try:
        document = docx.Document(io.BytesIO(data))
    except Exception:
        logger.warning("python-docx could not open the file", exc_info=True)
        raise UnreadableFileError(UNREADABLE) from None

    pages: list[str] = [""]

    def new_page() -> None:
        # Word often puts a manual break and a "last rendered" marker at the same
        # spot. Ignoring a break while the current page is still empty stops that
        # one boundary from creating an extra, empty page.
        if pages[-1].strip():
            pages.append("")

    # Walking every paragraph in the body, in order, also picks up text in tables.
    for paragraph in document.element.body.iter(qn("w:p")):
        if paragraph.find(f"{qn('w:pPr')}/{qn('w:pageBreakBefore')}") is not None:
            new_page()
        for element in paragraph.iter():
            if element.tag == qn("w:t"):
                pages[-1] += element.text or ""
            elif element.tag == qn("w:tab"):
                pages[-1] += "\t"
            elif element.tag == qn("w:br"):
                if element.get(qn("w:type")) == "page":
                    new_page()
                else:
                    pages[-1] += "\n"  # an ordinary line break inside a paragraph
            elif element.tag == qn("w:lastRenderedPageBreak"):
                new_page()
        pages[-1] += "\n"  # end of paragraph

    return _numbered(pages)
