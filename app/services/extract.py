"""Turn an uploaded file into a list of pages with their text.

Page numbers matter: every citation points at one, so they must match what the user
sees in their PDF viewer (page 1 is the first page).

- PDF: PyMuPDF gives the text of each real page. Running headers and footers that
  repeat on most pages (e.g. "Page 3 of 100") are removed, and words split by a hyphen
  at the end of a line are joined again. Tables are written as rows with their header
  ("| Month | Revenue |"), so every value stays next to the name of its column.
  Headings are found from font size and bold, which works the same in any language.
- TXT: no pages, unless the file contains form-feed characters (\\f), which mark them.
- DOCX: Word only works out page numbers when it displays the document. We split
  on manual page breaks and on the page-break markers Word saves from its last display.
  Files with neither come back as a single page. Headings come from Word's heading
  styles, or from short paragraphs that are entirely bold.
"""

import io
import logging
import re
from collections import Counter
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


def check_file_type(data: bytes, filename: str) -> None:
    """Make sure the file really is what its name says, from its first bytes.

    A file name is easy to change, so "report.pdf" could be anything. Every PDF starts
    with "%PDF-", and a DOCX is a zip archive, which starts with "PK". A text file has
    no zero bytes. (PyMuPDF and python-docx would fail on a wrong file too, but with a
    less helpful message.)
    """
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED:
        raise UnsupportedFileError("Please upload a PDF, DOCX or TXT file.")
    if extension == ".pdf":
        # The PDF standard allows a little junk before the marker, so look at 1 KB.
        looks_right = b"%PDF-" in data[:1024]
    elif extension == ".docx":
        looks_right = data.startswith(b"PK")
    else:
        looks_right = b"\x00" not in data[:4096]
    if not looks_right:
        raise UnsupportedFileError(
            f"This file's content doesn't match its {extension} name. Please check the file."
        )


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


def _numbered(texts: list[str], headings: list[list[str]] | None = None) -> list[ExtractedPage]:
    pages = []
    for i, raw in enumerate(texts, start=1):
        text = _clean(raw)
        found = None if headings is None else [h for h in headings[i - 1] if h in text]
        pages.append(ExtractedPage(page=i, text=text, headings=found))
    return pages


def _pdf_pages(data: bytes) -> list[ExtractedPage]:
    try:
        pdf = pymupdf.open(stream=data, filetype="pdf")
    except Exception:
        logger.warning("PyMuPDF could not open the file", exc_info=True)
        raise UnreadableFileError(UNREADABLE) from None
    with pdf:
        if pdf.needs_pass:
            raise UnreadableFileError(UNREADABLE)
        page_lines = [_page_lines(page) for page in pdf]
    raw_texts = ["\n".join(text for text, _, _, _ in lines) for lines in page_lines]
    body_size, bold_is_rare = _body_style(page_lines)
    raw_headings = [_headings(lines, body_size, bold_is_rare) for lines in page_lines]
    # No larger or bold lines anywhere: nothing to go by, so chunking uses text rules.
    has_formatting = any(raw_headings)

    pages = []
    for number, (raw, found) in enumerate(zip(_remove_repeated_edges(raw_texts), raw_headings), start=1):
        text = _clean(_join_hyphenated_lines(raw))
        # Almost no text usually means the page is a scanned image. This is decided after
        # removing headers and footers, so a scan with a printed footer is still a scan.
        is_scan = len(text) < config.MIN_PAGE_CHARS
        # Keep only headings still in the text (a removed footer is not a heading).
        headings = [h for h in found if h in text] if not is_scan else []
        pages.append(
            ExtractedPage(
                page=number,
                text="" if is_scan else text,
                is_scan=is_scan,
                headings=headings if has_formatting else None,
            )
        )
    return pages


# --- Lines, fonts and headings --------------------------------------------------------------

# One line of a PDF page: (text, font size, whole line bold, block number). A table is
# one entry holding all its rows, with font size 0 so it is never taken for a heading.
# Sideways text has size -1.
Line = tuple[str, float, bool, int]

MAX_HEADING_CHARS = 120


def _page_lines(page: pymupdf.Page) -> list[Line]:
    """The page's lines in reading order, with each table written as rows."""
    tables = _find_tables(page)
    # Each table's area, including a header that sits just above the table's grid.
    areas = [pymupdf.Rect(t.bbox) | pymupdf.Rect(t.header.bbox) for t in tables]
    written: set[int] = set()
    lines: list[Line] = []
    for number, block in enumerate(page.get_text("dict")["blocks"]):
        for line in block.get("lines", []):
            box = pymupdf.Rect(line["bbox"])
            centre = pymupdf.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
            inside = next((i for i, area in enumerate(areas) if centre in area), None)
            if inside is None:
                lines.append(_line(line, number))
            elif inside not in written:
                # A line inside a table is replaced by the whole table, written once,
                # where the table begins.
                written.add(inside)
                lines.append((_table_rows(tables[inside]), 0.0, False, number))
    return lines


def _line(line: dict, block: int) -> Line:
    text = "".join(span["text"] for span in line["spans"])
    spans = [span for span in line["spans"] if span["text"].strip()]
    if not spans:
        return text, 0.0, False, block
    if abs(line["dir"][1]) > 0.1:
        # Sideways text, e.g. the arXiv stamp in a paper's margin, is never a heading.
        # Size -1 tells the heading search to step over it.
        return text, -1.0, False, block
    # The size of the span with the most letters, so a small footnote mark doesn't count.
    size = max(spans, key=lambda span: len(span["text"]))["size"]
    bold = all(_is_bold(span) for span in spans)
    return text, round(size, 1), bold, block


def _is_bold(span: dict) -> bool:
    # PyMuPDF sets flag 16 for bold; some fonts only say so in their name.
    return bool(span["flags"] & 16) or "bold" in span["font"].lower()


def _body_style(page_lines: list[list[Line]]) -> tuple[float, bool]:
    """The font size of normal text (the size most letters are in), and whether bold
    is rare enough to mark headings (in a document printed all in bold, it isn't)."""
    sizes: Counter = Counter()
    bold_chars = all_chars = 0
    for lines in page_lines:
        for text, size, bold, _ in lines:
            if size > 0:
                letters = len(text.strip())
                sizes[size] += letters
                all_chars += letters
                bold_chars += letters if bold else 0
    if not sizes:
        return 0.0, False
    return sizes.most_common(1)[0][0], bold_chars < all_chars / 2


def _is_heading_line(text: str, size: float, bold: bool, body_size: float, bold_is_rare: bool) -> bool:
    """A heading is short, has letters, and is either larger than the body text or bold."""
    text = text.strip()
    if not text or len(text) > MAX_HEADING_CHARS or size <= 0:
        return False
    if not any(ch.isalpha() for ch in text):
        return False
    larger = size >= body_size * 1.15
    return larger or (bold and bold_is_rare and size >= body_size * 0.95)


def _headings(lines: list[Line], body_size: float, bold_is_rare: bool) -> list[str]:
    """The heading lines on a page.

    A heading wrapped over several lines is kept as one heading, with line breaks inside:
    a line right after a heading line, in the same font size and boldness, continues it.
    The continuation may be just a number, e.g. the "2025" of "...Ended 30 September 2025".
    """
    headings: list[str] = []
    previous_style = None  # (size, bold) of the line before, if it was part of a heading
    for text, size, bold, _ in lines:
        if size < 0:
            continue  # sideways text in the margin can sit between two heading lines
        line = text.replace("\u200b", "").rstrip()  # cleaned like the page text
        # Sizes within half a point count as the same: small capitals and rounding
        # make the lines of one title differ slightly (13.7 and 13.8).
        same_style = previous_style is not None and abs(previous_style[0] - size) <= 0.5 and previous_style[1] == bold
        if same_style and line.strip():
            headings[-1] += "\n" + line
        elif _is_heading_line(text, size, bold, body_size, bold_is_rare):
            headings.append(line)
            previous_style = (size, bold)
        else:
            previous_style = None
    return headings


# --- Tables -------------------------------------------------------------------------------


def _find_tables(page: pymupdf.Page) -> list:
    """The page's tables with at least two columns (one column is just a box)."""
    if not config.DETECT_TABLES or not _has_drawn_lines(page):
        return []
    return [t for t in page.find_tables().tables if t.col_count >= 2]


def _has_drawn_lines(page: pymupdf.Page) -> bool:
    """Tables have borders or rules. A page with no drawn lines has no table to find,
    and this check is far cheaper than looking for one."""
    return any(item[0] in ("l", "re") for path in page.get_drawings() for item in path["items"])


def _cell(value: str | None) -> str:
    # One line per row: line breaks inside a cell become spaces, and a "|" in the
    # text would look like a column border, so it becomes "/".
    return " ".join((value or "").split()).replace("|", "/")


def _table_rows(table) -> str:
    """Write a table as Markdown-style rows: the header, a "---" line, then the data."""
    rows = table.extract()
    if not table.header.external:
        rows = rows[1:]  # the first row is the header itself
    header = [_cell(name) for name in table.header.names]
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    out += ["| " + " | ".join(_cell(value) for value in row) + " |" for row in rows]
    return "\n".join(out)


# --- Repeated headers and footers ---------------------------------------------------------

EDGE_LINES = 2  # how many lines at the top and at the bottom of a page we look at
_DIGITS = re.compile(r"[0-9०-९]+")
_DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def _edge_key(line: str, page_number: int) -> str:
    """A key that is the same for a repeated header or footer on every page.

    Digits become "#", so "Page 3 of 100" and "Page 4 of 100" share a key. A line that
    is only a number is treated as a page number only if it moves with the page
    (1, 2, 3 on pages 1, 2, 3), so a table cell like "6" at the foot of many pages is
    never mistaken for one.
    """
    line = " ".join(line.split())
    if _DIGITS.fullmatch(line):
        offset = int(line.translate(_DEVANAGARI_DIGITS)) - page_number
        return f"page number {offset:+d}"
    return _DIGITS.sub("#", line)


def _edge_lines(text: str) -> list[int]:
    """Indexes of the top and bottom non-empty lines of a page.

    Table rows are skipped: a table that runs over several pages repeats its header row
    at the top of each one, and that header must stay with the rows below it.
    """
    filled = [i for i, line in enumerate(text.splitlines()) if line.strip()]
    edges = sorted(set(filled[:EDGE_LINES] + filled[-EDGE_LINES:]))
    lines = text.splitlines()
    return [i for i in edges if not lines[i].lstrip().startswith("|")]


def _remove_repeated_edges(texts: list[str]) -> list[str]:
    """Remove running headers and footers, e.g. a company name or "Page 3 of 100".

    They repeat on every page, so they add noise to every chunk. We only look at the top
    and bottom lines of each page, and only remove a line that repeats on at least half
    of the pages (and on two pages at the very least). Pages are never removed, so page
    numbers stay correct even if a page is left empty.
    """
    pages_with_key: dict[str, set[int]] = {}
    for number, text in enumerate(texts, start=1):
        lines = text.splitlines()
        for index in _edge_lines(text):
            pages_with_key.setdefault(_edge_key(lines[index], number), set()).add(number)

    needed = max(2, -(-len(texts) // 2))  # at least half the pages, rounded up
    repeated = {key for key, pages in pages_with_key.items() if len(pages) >= needed}
    if not repeated:
        return texts

    cleaned = []
    for number, text in enumerate(texts, start=1):
        lines = text.splitlines()
        drop = {i for i in _edge_lines(text) if _edge_key(lines[i], number) in repeated}
        cleaned.append("\n".join(line for i, line in enumerate(lines) if i not in drop))
    return cleaned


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
    headings: list[list[str]] = [[]]

    def new_page() -> None:
        # Word often puts a manual break and a "last rendered" marker at the same
        # spot. Ignoring a break while the current page is still empty stops that
        # one boundary from creating an extra, empty page.
        if pages[-1].strip():
            pages.append("")
            headings.append([])

    # Walking every paragraph in the body, in order, also picks up text in tables.
    for paragraph in document.element.body.iter(qn("w:p")):
        if paragraph.find(f"{qn('w:pPr')}/{qn('w:pageBreakBefore')}") is not None:
            new_page()
        if _is_docx_heading(paragraph):
            text = "".join(t.text or "" for t in paragraph.iter(qn("w:t"))).strip()
            if text:
                headings[-1].append(text)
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

    # No heading styles or bold lines at all: let chunking use its text rules instead.
    return _numbered(pages, headings if any(headings) else None)


def _is_docx_heading(paragraph) -> bool:
    """A Word heading: styled Title or Heading 1, 2..., or short and entirely bold."""
    style = paragraph.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
    if style is not None and re.match(r"^(Title|Heading\d)$", style.get(qn("w:val")) or ""):
        return True
    runs = [r for r in paragraph.iter(qn("w:r")) if "".join(t.text or "" for t in r.iter(qn("w:t"))).strip()]
    if not runs:
        return False
    text = "".join(t.text or "" for t in paragraph.iter(qn("w:t"))).strip()
    if len(text) > MAX_HEADING_CHARS:
        return False
    for run in runs:
        bold = run.find(f"{qn('w:rPr')}/{qn('w:b')}")
        if bold is None or bold.get(qn("w:val")) in ("0", "false"):
            return False
    return True


# --- Words split at the end of a line -------------------------------------------------------

# A Latin letter, a hyphen (ordinary, soft U+00AD or Unicode U+2010), the line break,
# then the first character of the next line. Devanagari is left alone: the letter
# before the hyphen must be Latin.
_SPLIT_WORD = re.compile(r"([A-Za-z])[-\u00ad\u2010][ \t]*\n[ \t]*([a-z])")
_SPLIT_COMPOUND = re.compile(r"([A-Za-z])([-\u2010])[ \t]*\n[ \t]*([A-Z0-9])")


def _join_hyphenated_lines(text: str) -> str:
    """Join words a PDF split at a line end, so search finds the whole word.

    "halluci-" + "nation" becomes "hallucination". When the next line starts with a
    capital or a digit, the hyphen is part of the name, so "Self-" + "RAG" becomes
    "Self-RAG" and only the line break goes. This works within one page only: joining
    across a page break would move text to another page and spoil its page number.
    """
    text = _SPLIT_WORD.sub(r"\1\2", text)
    return _SPLIT_COMPOUND.sub(r"\1\2\3", text)
