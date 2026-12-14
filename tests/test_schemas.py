"""Tests for the page-range rules in schemas.py."""

import pytest
from pydantic import ValidationError

from app.schemas import Citation


def make_citation(page_start: int, page_end: int) -> Citation:
    return Citation(
        label="S1",
        chunk_id="doc:0",
        doc_id="doc",
        filename="lease.pdf",
        page_start=page_start,
        page_end=page_end,
    )


def test_one_page_citation_label():
    assert make_citation(3, 3).page_label == "p. 3"


def test_page_range_citation_label():
    assert make_citation(3, 4).page_label == "pp. 3–4"


def test_label_is_sent_to_the_browser():
    assert make_citation(3, 4).model_dump()["page_label"] == "pp. 3–4"


def test_range_that_ends_before_it_starts_is_rejected():
    with pytest.raises(ValidationError):
        make_citation(4, 3)
