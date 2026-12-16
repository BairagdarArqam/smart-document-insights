"""Check that a quote the LLM gives as evidence really is in the chunk it names.

Rule 1 for the Overview: every fact and warning must quote its source, and a quote we
cannot find in that chunk is thrown away. The LLM often changes small things while
copying, so both sides are normalised the same way extraction cleans text:
- Unicode form (NFC) and zero-width spaces
- words split by a hyphen at a line end ("halluci-\\nnation" -> "hallucination")
- whitespace and line breaks (any run becomes one space)
- Devanagari digits ("१२") become Western digits ("12")
- curly quotes and long dashes become plain ones, and case is ignored
A quote may skip words with "..." if each piece appears, in order, and a quote from a
table row ("Nashik | 31") may skip cells, if its cells appear in order in one row.
Two more things the LLM does while copying, both harmless:
- it ends a quote with a full stop where the sentence goes on ("…vehicle." for
  "…vehicle, followed by…"), so punctuation at the end of a quote is ignored;
- it copies a table row without the bars ("Running cost 91" for "| Running cost | 91 |"),
  so a quote without bars is also looked for in each table row read without its bars.
  Only inside one row: words from two rows never join up into one quote.
"""

import re
import unicodedata

from app.services.extract import join_hyphenated_lines

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
PLAIN_PUNCTUATION = str.maketrans({
    "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
    "\u2010": "-", "\u2011": "-", "\u2013": "-", "\u2014": "-", "\u00ad": "",
})
MIN_QUOTE_CHARS = 6  # shorter "quotes" (a single number, say) prove nothing
ELLIPSIS = re.compile(r"\.\.\.|…")
END_PUNCTUATION = ".,;:!?"


def normalise_for_match(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\u200b", "")
    text = join_hyphenated_lines(text)
    text = text.translate(DEVANAGARI_DIGITS).translate(PLAIN_PUNCTUATION)
    return " ".join(text.split()).casefold()


def _in_order(pieces: list[str], target: str) -> bool:
    start = 0
    for piece in pieces:
        found = target.find(piece, start)
        if found == -1:
            return False
        start = found + len(piece)
    return True


def _in_one_table_row(quote: str, text: str) -> bool:
    cells = [normalise_for_match(cell).strip(" \"'") for cell in quote.split("|")]
    cells = [cell for cell in cells if cell]
    if len(cells) < 2:
        return False
    return any(_in_order(cells, normalise_for_match(line))
               for line in text.splitlines() if "|" in line)


def _in_one_row_without_bars(pieces: list[str], text: str) -> bool:
    """The quote's pieces, in order, inside one table row read as plain words."""
    for line in text.splitlines():
        if "|" not in line:
            continue
        cells = [cell.strip() for cell in line.split("|")]
        row = normalise_for_match(" ".join(cell for cell in cells if cell))
        if _in_order(pieces, row):
            return True
    return False


def quote_in_text(quote: str, text: str) -> bool:
    """True if the quote (pieces split by "...", in order) appears in the text."""
    # The LLM often wraps a quote in quotation marks and ends it with a full stop:
    # neither is part of what it copied.
    pieces = [normalise_for_match(piece).strip(" \"'") for piece in ELLIPSIS.split(quote)]
    pieces = [piece for piece in pieces if piece]
    if pieces:
        pieces[-1] = pieces[-1].rstrip(END_PUNCTUATION + " \"'")
        pieces = [piece for piece in pieces if piece]
    if sum(len(piece) for piece in pieces) < MIN_QUOTE_CHARS:
        return False
    if _in_order(pieces, normalise_for_match(text)):
        return True
    if "|" in quote:
        return _in_one_table_row(quote, text)
    return _in_one_row_without_bars(pieces, text)
