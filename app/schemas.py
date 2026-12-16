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


class RankedSection(PageRange):  # the pages the section covers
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


def pages_label(ranges: list[PageRange]) -> str:
    """ "p. 3", "pp. 1–18, 40–52": several ranges in one short label."""
    labels = [page_label(r.page_start, r.page_end) for r in ranges]
    if len(labels) <= 1:
        return labels[0] if labels else ""
    return "pp. " + ", ".join(label.split(" ", 1)[1] for label in labels)


class Coverage(BaseModel):
    """How much of the document the Overview read. Long documents are read in part
    (OVERVIEW_MAX_MAP_CALLS), and the user must be able to see that."""

    parts_read: int
    parts_total: int
    pages: list[PageRange]  # the pages of the parts read, merged into ranges

    @computed_field
    @property
    def label(self) -> str:
        if self.parts_read == self.parts_total:
            amount = "the whole document" if self.parts_total == 1 else f"all {self.parts_total} parts"
        else:
            amount = f"{self.parts_read} of {self.parts_total} parts"
        return f"Based on {amount} ({pages_label(self.pages)})"


class RelatedLaw(BaseModel):  # legal extras: an Act from our checked list
    act_id: str  # chosen by the LLM, kept only if it is in sections/legal/reference.py
    name: str  # always from our list, never from the LLM
    url: str  # official India Code page, from our list
    evidence: list[Evidence]


class Extraction(BaseModel):
    """The map-reduce "map" results for one document, merged and checked.

    Written in no particular language (facts keep the document's own wording), so it is
    built once per document and reused for the Overview in every language.
    """

    doc_id: str
    section: Section
    facts: list[Fact]
    warnings: list[Warning]
    laws: list[RelatedLaw]
    coverage: Coverage
    kept_evidence: int  # quotes that passed the check
    relabelled_evidence: int = 0  # of those, found in another chunk than the one named
    dropped_evidence: int  # quotes found in none of the chunks we sent: thrown away
    model: str
    generated_at: datetime


class Overview(BaseModel):
    doc_id: str
    language: str  # "en", "hi" or "mr": the language the cards are written in
    section: Section
    coverage: Coverage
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
    # The documents actually searched: the ticked ones that still exist, or the whole
    # workspace when none were ticked. Lets the page show the real scope of an answer.
    searched_doc_ids: list[str] = []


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


class DocumentUpdate(BaseModel):  # body of PATCH /documents/{id}
    section: str  # checked against the fixed list in the route, for a friendly message


class ReportHeading(BaseModel):
    title: str  # "Termination"
    question: str  # searched to find the passages this part of the report is written from


class ReportTemplate(BaseModel):  # one per section, from sections/<key>/prompts.py
    id: str  # "legal.contract_review"
    name: str  # "Contract review"
    headings: list[ReportHeading]


class SectionInfo(BaseModel):  # GET /sections
    key: Section
    name: str
    starter_questions: list[str]
    report_templates: list[ReportTemplate]


class UploadError(BaseModel):
    filename: str
    message: str  # friendly, shown to the user as it is


class UploadResult(BaseModel):  # POST /documents
    # One bad file never fails the others: good ones are stored, bad ones listed here.
    documents: list[Document]
    errors: list[UploadError]


class ReportSection(BaseModel):  # one heading of a report
    title: str
    text: str  # with [S1]-style markers, or a short "not found" line
    citations: list[Citation]  # only labels we sent
    verified: bool  # False = written, but no valid citation survived
    not_found: bool  # True = the documents don't cover this heading


class Report(BaseModel):
    id: str  # a hash of (template, documents, language): the same request = the same id
    doc_ids: list[str]
    template: str  # e.g. "legal.contract_review"
    template_name: str
    language: str
    sections: list[ReportSection]
    markdown: str  # the whole report, built in code, with a Sources list
    citations: list[Citation]  # every citation used, in order
    model: str
    generated_at: datetime


class ReportRequest(BaseModel):  # body of POST /reports
    doc_ids: list[str]
    template: str
    language: str = "auto"  # "auto" = the documents' language (English if they differ)


class ComparePart(BaseModel):  # one row of the alignment, computed in code
    status: Literal["same", "changed", "only_a", "only_b"]
    a: Citation | None  # the chunk in document A (label "A3"), None for only_b
    b: Citation | None
    similarity: float | None  # cosine of the two chunks; None if only in one document
    # The passages themselves (original text, untranslated), so the page can show both
    # sides without one GET /chunks call per passage. None for a side that is missing.
    a_text: str | None = None
    b_text: str | None = None


class Difference(BaseModel):  # one difference, written by the LLM and checked
    title: str
    detail: str  # with [A1] / [B2] markers
    citations: list[Citation]
    cites_both: bool  # True if it cites a passage from each document


class CompareCoverage(BaseModel):
    parts_sent: int  # changed or one-sided parts sent to the LLM
    parts_total: int  # all changed or one-sided parts

    @computed_field
    @property
    def label(self) -> str:
        if self.parts_total == 0:
            return "No differences in the text"
        if self.parts_sent == self.parts_total:
            return f"All {self.parts_total} changed parts compared"
        return f"{self.parts_sent} of {self.parts_total} changed parts compared"


class Comparison(BaseModel):
    id: str  # a hash of (A, B, language)
    doc_a: str
    doc_b: str
    filename_a: str
    filename_b: str
    language: str
    parts: list[ComparePart]  # A's order, then parts found only in B
    differences: list[Difference]
    coverage: CompareCoverage
    verified: bool  # False = differences were sent but no cited one survived
    model: str
    generated_at: datetime


class CompareRequest(BaseModel):  # body of POST /compare
    doc_ids: list[str]  # exactly two: [A, B], e.g. [old version, new version]
    language: str = "auto"


# Bookmark: browser localStorage only
# {"id", "kind": "answer|passage|overview|report|report_section", "doc_id", "chunk_id"?, "text", "saved_at"}
