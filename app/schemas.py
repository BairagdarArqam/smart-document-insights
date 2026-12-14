"""Pydantic models. These match the "Data schema" section of docs/PLAN.md."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

Section = Literal["legal", "research", "financial", "business", "general"]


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


class Chunk(BaseModel):  # one vector-store record
    id: str  # f"{doc_id}:{chunk_index}"
    workspace_id: str
    doc_id: str
    chunk_index: int
    page: int
    heading: str | None  # nearest heading above it
    section_key: str  # groups chunks for ranking
    text: str
    question_hits: int = 0  # signal Q
    # the 384-dim embedding is stored by the vector DB itself


class ExtractedPage(BaseModel):  # output of services/extract.py
    page: int  # 1-based, as shown in a PDF viewer
    text: str
    is_scan: bool = False  # too little text: probably an image, needs OCR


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


class Citation(BaseModel):
    label: str  # "S3"
    chunk_id: str
    doc_id: str
    filename: str
    page: int


class Answer(BaseModel):
    answer: str  # contains [S1]-style markers
    citations: list[Citation]  # only labels we actually sent
    verified: bool  # False = no valid citation survived
    not_found: bool  # True = similarity below threshold


class Report(BaseModel):
    id: str
    doc_ids: list[str]
    template: str  # e.g. "legal.contract_review"
    markdown: str
    citations: list[Citation]
    generated_at: datetime


# Bookmark: browser localStorage only
# {"id", "kind": "answer|passage|report_section", "doc_id", "chunk_id"?, "text", "saved_at"}
