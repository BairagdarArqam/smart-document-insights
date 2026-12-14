"""Split a document into chunks small enough to embed and cite.

The pages are joined into one text before splitting, so a clause that runs onto the
next page stays in one chunk. We remember where each page starts in that text, which
tells us the range of pages (page_start to page_end) every chunk covers.

Every chunk also gets the nearest heading above it (from simple text rules) and a
`section_key` that groups chunks under the same heading. Phase 2 ranks those groups.
"""

import re
from bisect import bisect_right

from langchain_text_splitters import RecursiveCharacterTextSplitter

from app import config
from app.schemas import Chunk, ExtractedPage

# The splitter tries these in order: paragraphs, then lines, then sentences, then
# words. "।" is the Devanagari full stop; without it, Hindi and Marathi text would
# only be split at spaces, often in the middle of a sentence.
SEPARATORS = ["\n\n", "\n", "। ", "।", ". ", "? ", "! ", " ", ""]

_splitter = RecursiveCharacterTextSplitter(
    chunk_size=config.CHUNK_SIZE,
    chunk_overlap=config.CHUNK_OVERLAP,
    separators=SEPARATORS,
    keep_separator="end",  # a sentence keeps its own full stop
)

MAX_HEADING_CHARS = 80

# "1. Definitions", "7.2 Termination", "१. व्याख्या", "IV. Payment", "(a) Scope"
_NUMBERED = re.compile(r"^([0-9०-९]+(\.[0-9०-९]+)*\.?|[IVXLC]+\.|\([a-z0-9]+\))\s+\S")
# "Clause 7", "SCHEDULE A", "कलम ५". A lookahead instead of \b, because \b does not
# work after Devanagari vowel signs.
_KEYWORD = re.compile(
    r"^(clause|section|article|chapter|schedule|annexure|धारा|कलम|अनुच्छेद|प्रकरण)(?=[\s:.\-–]|$)",
    re.IGNORECASE,
)


def is_heading(line: str) -> bool:
    """Guess whether a line is a heading. Simple rules: some will be missed."""
    line = line.strip()
    if not line or len(line) > MAX_HEADING_CHARS:
        return False
    # Headings don't end like sentences.
    if line[-1] in ".,;।":
        return False
    if _NUMBERED.match(line) or _KEYWORD.match(line):
        return True
    # ALL CAPS, e.g. "PAYMENT TERMS". English only: Devanagari has no capitals.
    return bool(re.search(r"[A-Z]{2}", line)) and line == line.upper()


def _headings_with_offsets(text: str) -> list[tuple[int, str]]:
    """Return (character offset, heading text) for each heading line in the text."""
    found = []
    offset = 0
    for line in text.split("\n"):
        if is_heading(line):
            found.append((offset, line.strip()))
        offset += len(line) + 1  # +1 for the "\n" removed by split
    return found


# Pages are joined with a single line break, not a blank line, so the splitter treats a
# page break like a wrapped line rather than the end of a paragraph.
PAGE_JOIN = "\n"


def join_pages(pages: list[ExtractedPage]) -> tuple[str, list[int], list[int]]:
    """Join the pages that have text into one string.

    Returns the text, the character offset where each page starts, and the page
    numbers in the same order. Scanned and empty pages are left out.
    """
    parts: list[str] = []
    starts: list[int] = []
    numbers: list[int] = []
    offset = 0
    for page in pages:
        if page.is_scan or not page.text.strip():
            continue
        starts.append(offset)
        numbers.append(page.page)
        parts.append(page.text)
        offset += len(page.text) + len(PAGE_JOIN)
    return PAGE_JOIN.join(parts), starts, numbers


def page_at(offset: int, starts: list[int], numbers: list[int]) -> int:
    """Return the page number that the character at `offset` is on.

    `starts` is sorted, so bisect (a binary search) finds the last page that starts
    at or before `offset` in one step instead of checking every page.
    """
    return numbers[bisect_right(starts, offset) - 1]


def chunk_pages(pages: list[ExtractedPage], workspace_id: str, doc_id: str) -> list[Chunk]:
    """Split the document into chunks, each with the range of pages it covers."""
    text, starts, numbers = join_pages(pages)
    if not text.strip():
        return []
    headings = _headings_with_offsets(text)

    pieces: list[tuple[int, int, str, str | None]] = []  # (page_start, page_end, text, heading)
    search_from = 0
    for piece in _splitter.split_text(text):
        # Find where the chunk sits in the joined text, to know its pages and heading.
        start = text.find(piece, search_from)
        if start == -1:
            start = search_from
        search_from = start + 1
        end = start + len(piece) - 1  # offset of the chunk's last character
        above = [h for offset, h in headings if offset <= start]
        pieces.append(
            (
                page_at(start, starts, numbers),
                page_at(end, starts, numbers),
                piece,
                above[-1] if above else None,
            )
        )

    section_keys = _section_keys([heading for _, _, _, heading in pieces])
    return [
        Chunk(
            id=f"{doc_id}:{index}",
            workspace_id=workspace_id,
            doc_id=doc_id,
            chunk_index=index,
            page_start=page_start,
            page_end=page_end,
            heading=heading,
            section_key=section_keys[index],
            text=piece,
        )
        for index, (page_start, page_end, piece, heading) in enumerate(pieces)
    ]


def _section_keys(headings: list[str | None]) -> list[str]:
    """Group consecutive chunks into sections for ranking.

    A new section starts whenever the heading changes: h0, h1, h2...
    A document with no headings at all is cut into fixed groups instead: g0, g1...
    """
    if all(h is None for h in headings):
        return [f"g{i // config.CHUNKS_PER_SECTION}" for i in range(len(headings))]
    keys = []
    number = 0
    for i, heading in enumerate(headings):
        if i > 0 and heading != headings[i - 1]:
            number += 1
        keys.append(f"h{number}")
    return keys
