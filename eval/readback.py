"""Read a document back with our own extractor and find text in it, page by page.

Used by make_docs.py (to record which pages each fact is on) and by the tests (to check
those pages). Kept separate so the tests need only the app's own packages.
"""

import re
import unicodedata
from bisect import bisect_right

from app.services.extract import extract_pages

FOOTER = "Fictional test document"
FOOTER_PATTERN = re.compile(rf"{FOOTER} · Page \d+ of \d+")


def normalise(text: str) -> str:
    """Same Unicode form and single spaces, so text from the PDF compares fairly."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def page_texts(data: bytes, filename: str) -> list[tuple[int, str]]:
    """Read the file back with our own extractor, without the fictional footer."""
    pages = extract_pages(data, filename)
    return [(p.page, normalise(FOOTER_PATTERN.sub(" ", p.text))) for p in pages]


def find_pages(phrase: str, pages: list[tuple[int, str]]) -> tuple[int, int] | None:
    """Return (page_start, page_end) of the first place `phrase` appears, or None.

    Pages are joined with a space, so a phrase that runs over a page break is found too.
    """
    joined = ""
    starts: list[int] = []
    numbers: list[int] = []
    for number, text in pages:
        starts.append(len(joined))
        numbers.append(number)
        joined += text + " "
    wanted = normalise(phrase)
    at = joined.find(wanted)
    if at == -1:
        return None
    end = at + len(wanted) - 1
    return numbers[bisect_right(starts, at) - 1], numbers[bisect_right(starts, end) - 1]
