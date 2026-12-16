"""Split a document into chunks small enough to embed and cite.

The pages are joined into one text before splitting, so a clause that runs onto the
next page stays in one chunk. We remember where each page starts in that text, which
tells us the range of pages (page_start to page_end) every chunk covers.

The text is first cut at every heading, and each heading's block is split on its own,
so a chunk never runs across a heading. (Before, a 1,200-character chunk could hold two
or three short clauses or agenda items, and only the heading above its start counted:
the others never became sections.) Every chunk gets its block's heading and a
`section_key` that groups chunks under the same heading. Phase 2 ranks those groups.
Headings come from extract.py, which reads font size and bold; plain text files fall
back to simple text rules.

Tables arrive from extract.py as rows under a header row ("| Month | Revenue |"). When a
chunk starts in the middle of a table, we put the header row in front of it, so its
numbers still say which column they belong to.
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
    """Guess whether a line is a heading from its text alone.

    Only used when the file has no formatting to go by (plain text). Simple rules: some
    headings will be missed.
    """
    line = line.strip()
    if not line or len(line) > MAX_HEADING_CHARS:
        return False
    if line.startswith("|"):  # a table row, not a heading
        return False
    # Headings don't end like sentences.
    if line[-1] in ".,;।":
        return False
    # (An ALL CAPS rule caught too many abbreviations such as "RAG" and "FY 2024-25".)
    return bool(_NUMBERED.match(line) or _KEYWORD.match(line))


def _headings_with_offsets(text: str) -> list[tuple[int, str]]:
    """Return (character offset, heading text) for each heading line in the text."""
    found = []
    offset = 0
    for line in text.split("\n"):
        if is_heading(line):
            found.append((offset, line.strip()))
        offset += len(line) + 1  # +1 for the "\n" removed by split
    return found


def _line_start_find(text: str, heading: str, start: int) -> int:
    """Where the heading begins a line, or -1. A heading is a line of its own, so a
    contents line such as "Contents: 1. Key Findings; 2. Method" must not count as the
    place of "1. Key Findings"."""
    at = text.find(heading, start)
    while at > 0 and text[at - 1] != "\n":
        at = text.find(heading, at + 1)
    return at


def _found_headings(pages: list[ExtractedPage], starts: list[int], numbers: list[int]) -> list[tuple[int, str]]:
    """(character offset, heading) for the headings extract.py found on each page."""
    page_offset = dict(zip(numbers, starts))
    found = []
    for page in pages:
        if page.page not in page_offset:
            continue  # a scanned or empty page, left out of the text
        search_from = 0
        for heading in page.headings or []:
            at = _line_start_find(page.text, heading, search_from)
            if at == -1:
                continue  # the line changed during clean-up; skip rather than guess
            search_from = at + len(heading)
            found.append((page_offset[page.page] + at, " ".join(heading.split())))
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


def heading_blocks(text: str, headings: list[tuple[int, str]]) -> list[tuple[int, int, str | None]]:
    """Cut the text at every heading: (start, end, heading) for each block.

    Text before the first heading is a block with no heading. A heading with nothing
    under it (say "PART A" right above "1. Definitions") joins the block after it and
    gives way to that block's heading, the more specific one. A short block that does
    have text, like a two-line clause, stays a block of its own: merging it would hide
    the next heading again.
    """
    at = {offset: heading for offset, heading in headings if 0 <= offset < len(text)}
    edges = sorted(at.keys() | {0}) + [len(text)]
    blocks: list[tuple[int, int, str | None]] = []
    start = 0
    for begin, end in zip(edges, edges[1:]):
        # Headings are stored with their spaces normalised (a heading wrapped over two
        # lines is one heading), so compare the block's text the same way.
        heading_only = begin in at and " ".join(text[begin:end].split()) == at[begin]
        if heading_only and end < len(text):
            continue  # nothing under it: the block starting at `end` takes this text
        blocks.append((start, end, at.get(begin)))
        start = end
    return blocks


def document_headings(pages: list[ExtractedPage], text: str, starts: list[int],
                      numbers: list[int]) -> list[tuple[int, str]]:
    """(offset in the joined text, heading) for every heading of the document: from
    extract.py's font reading, or from text rules for files without formatting."""
    if all(page.headings is None for page in pages):
        return _headings_with_offsets(text)
    return _found_headings(pages, starts, numbers)


def chunk_pages(pages: list[ExtractedPage], workspace_id: str, doc_id: str) -> list[Chunk]:
    """Split the document into chunks, each with the range of pages it covers."""
    text, starts, numbers = join_pages(pages)
    if not text.strip():
        return []
    headings = document_headings(pages, text, starts, numbers)
    tables = _table_bodies(text)

    pieces: list[tuple[int, int, str, str | None]] = []  # (page_start, page_end, text, heading)
    search_from = 0
    blocks = heading_blocks(text, headings)
    split = ((piece, heading) for start, end, heading in blocks
             for piece in _splitter.split_text(text[start:end]))
    for piece, heading in split:
        # Find where the chunk sits in the joined text, to know its pages and heading.
        start = text.find(piece, search_from)
        if start == -1:
            start = search_from
        search_from = start + 1
        end = start + len(piece) - 1  # offset of the chunk's last character
        # The header is a label added in front, so it doesn't change the page range.
        header = next((h for body_start, body_end, h in tables if body_start <= start < body_end), None)
        if header and not piece.startswith(header):
            piece = header + "\n" + piece
        pieces.append(
            (
                page_at(start, starts, numbers),
                page_at(end, starts, numbers),
                piece,
                heading,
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


_TABLE_RULE = re.compile(r"^\|( --- \|)+$")  # the "| --- | --- |" line under a header


def _table_bodies(text: str) -> list[tuple[int, int, str]]:
    """Find each table's data rows in the text: (start offset, end offset, header).

    The header is the header row plus its "| --- |" line, ready to put in front of a
    chunk that starts somewhere among the data rows.
    """
    lines = text.split("\n")
    offsets = []
    offset = 0
    for line in lines:
        offsets.append(offset)
        offset += len(line) + 1
    bodies = []
    i = 0
    while i < len(lines) - 1:
        if lines[i].startswith("|") and _TABLE_RULE.match(lines[i + 1]):
            header = lines[i] + "\n" + lines[i + 1]
            j = i + 2
            while j < len(lines) and lines[j].startswith("|") and not _TABLE_RULE.match(lines[j]):
                j += 1
            if j < len(lines) and _TABLE_RULE.match(lines[j]):
                j -= 1  # that line belongs to the next table's header
            end = offsets[j] if j < len(lines) else len(text)
            bodies.append((offsets[i + 2] if i + 2 < len(lines) else len(text), end, header))
            i = max(j, i + 2)
        else:
            i += 1
    return bodies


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
