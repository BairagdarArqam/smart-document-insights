"""Pydantic models. These match the "Data schema" section of docs/PLAN.md."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, computed_field, model_validator

Section = Literal["legal", "research", "financial", "business", "general"]


def page_label(page_start: int, page_end: int) -> str:
    """What the user sees: "p. 3" for one page, "pp. 3–4" for a range."""
    if page_start == page_end:
        return f"p. {page_start}"
    return f"pp. {page_start}–{page_end}"


class PageRange(BaseModel):
    """The pages a chunk covers. Chunks may cross a page break, so this is a range."""

    page_start: int
    page_end: int  # same as page_start when the chunk sits on one page

    @model_validator(mode="after")
    def _end_not_before_start(self):
        # A broken range must fail loudly: we never drop or guess a page number.
        if self.page_end < self.page_start:
            raise ValueError("page_end cannot be before page_start")
        return self


class Workspace(BaseModel):
    id: str  # random UUID made by the browser
    created_at: datetime
    last_active_at: datetime  # cleanup deletes after 7 days idle


class Document(BaseModel):
    id: str
    workspace_id: str
    filename: str
    section: Section  # detected, user can override
    section_source: Literal["auto", "user"]
    language: str  # "en", "hi", "mr", ...
    pages: int
    ocr_pages: list[int]  # pages that were scans
    chunk_count: int
    status: Literal["processing", "ready", "failed"]
    error: str | None = None
    uploaded_at: datetime
    times_opened: int = 0


class Chunk(PageRange):  # one vector-store record
    id: str  # f"{doc_id}:{chunk_index}"
    workspace_id: str
    doc_id: str
    chunk_index: int
    heading: str | None  # nearest heading above it
    section_key: str  # groups chunks for ranking
    text: str
    question_hits: int = 0  # signal Q
    # the 384-dim embedding is stored by the vector DB itself


class ExtractedPage(BaseModel):  # output of services/extract.py
    page: int  # 1-based, as shown in a PDF viewer
    text: str
    is_scan: bool = False  # too little text: probably an image, needs OCR
    # Heading lines on this page, found from font size and bold (PDF) or Word heading
    # styles (DOCX). A heading wrapped over two lines keeps its "\n". None means the
    # file has no formatting to go by (TXT), so chunking falls back to text rules.
    headings: list[str] | None = None


class Evidence(BaseModel):
    chunk_id: str
    quote: str  # short exact text, shown on hover


class Fact(BaseModel):  # a party, date, amount, metric...
    kind: str  # from the section's schema
    value: str
    evidence: list[Evidence]


class RankedSection(BaseModel):
    section_key: str
    title: str
    score: float  # from the formula, never the LLM
    signals: dict[str, float]  # {"C": .., "D": .., "K": .., "Q": ..}
    summary: str  # LLM, plain language


class Warning(BaseModel):  # noqa: A001 - name comes from the plan
    title: str
    explanation: str
    level: Literal["Low", "Medium", "High"]
    evidence: list[Evidence]


class Overview(BaseModel):
    doc_id: str
    key_takeaway: str
    key_takeaway_evidence: list[Evidence]
    biggest_risk: Warning | None
    facts: list[Fact]
    sections: list[RankedSection]  # sorted by score
    warnings: list[Warning]
    extras: dict  # section-specific, e.g. legal: related_laws
    model: str
    generated_at: datetime


class Citation(PageRange):
    label: str  # "S3"
    chunk_id: str
    doc_id: str
    filename: str

    @computed_field
    @property
    def page_label(self) -> str:
        return page_label(self.page_start, self.page_end)


class Answer(BaseModel):
    answer: str  # contains [S1]-style markers
    citations: list[Citation]  # only labels we actually sent
    verified: bool  # False = no valid citation survived
    not_found: bool  # True = similarity below threshold


class Passage(PageRange):  # GET /chunks/{chunk_id}: what a citation click shows
    chunk_id: str
    doc_id: str
    filename: str
    text: str
    # The text just before and after, so the passage can be read in context.
    previous_text: str | None = None
    next_text: str | None = None

    @computed_field
    @property
    def page_label(self) -> str:
        return page_label(self.page_start, self.page_end)


class AskRequest(BaseModel):  # body of POST /ask
    question: str
    doc_ids: list[str] | None = None  # None or empty = the whole workspace
    # "auto" (the question's language), "en", "hi" or "mr". A plain str, not a Literal,
    # so a wrong value gets our friendly message instead of a generic 422.
    answer_language: str = "auto"


class UploadError(BaseModel):
    filename: str
    message: str  # friendly, shown to the user as it is


class UploadResult(BaseModel):  # POST /documents
    # One bad file never fails the others: good ones are stored, bad ones listed here.
    documents: list[Document]
    errors: list[UploadError]


class Report(BaseModel):
    id: str
    doc_ids: list[str]
    template: str  # e.g. "legal.contract_review"
    markdown: str
    citations: list[Citation]
    generated_at: datetime


# Bookmark: browser localStorage only
# {"id", "kind": "answer|passage|report_section", "doc_id", "chunk_id"?, "text", "saved_at"}
