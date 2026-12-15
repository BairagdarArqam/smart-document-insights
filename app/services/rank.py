"""Section ranking with signals computed in code. The LLM never produces a score.

A section is a run of chunks with the same `section_key` (set by chunking). Each section
gets four signals, each scaled to 0-1 within the document (min-max), then:

    score = 0.35 C + 0.25 D + 0.25 K + 0.15 Q

C centrality:   cosine similarity of the section's mean embedding to the document's
D fact density: amounts, dates, percentages and durations per 1,000 characters
K keywords:     the section pack's keyword hits per 1,000 characters
Q questions:    how often the section was in the top chunks of a question, log-scaled
Until anyone has asked a question, Q is 0 for every section and its weight is shared
equally by C, D and K.
"""

import math
import re
from collections import defaultdict

from app import config
from app.schemas import Chunk, RankedSection
from app.services.retrieve import tokenize

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")
MONTHS = ("january|february|march|april|may|june|july|august|september|october|november|"
          "december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec|जनवरी|फरवरी|मार्च|"
          "अप्रैल|मई|जून|जुलाई|अगस्त|सितंबर|अक्टूबर|नवंबर|दिसंबर|जानेवारी|फेब्रुवारी|एप्रिल|मे|"
          "जुलै|ऑगस्ट|सप्टेंबर|ऑक्टोबर|नोव्हेंबर|डिसेंबर")
FACT_PATTERNS = [
    # money: ₹ 5,00,000 / Rs. 25,000 / INR 3 crore / $ 1.2 million / रु. ५०००
    re.compile(r"(?:₹|rs\.?|inr|usd|\$|रु\.?|रुपये)\s?\d[\d,]*(?:\.\d+)?"),
    # dates: 05/03/2026, 5-3-26, 5 March 2026, March 5, 2026, 18 मे 2016
    re.compile(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b"),
    re.compile(rf"\d{{1,2}}(?:st|nd|rd|th)?\s+(?:{MONTHS}),?\s+\d{{4}}"),
    re.compile(rf"\b(?:{MONTHS})\s+\d{{1,2}},?\s+\d{{4}}"),
    # percentages
    re.compile(r"\d+(?:\.\d+)?\s?(?:%|percent|प्रतिशत|टक्के)"),
    # durations
    re.compile(r"\d+\s?(?:days?|weeks?|months?|years?|दिन|दिवस|सप्ताह|आठवडे|महीने|महिने|वर्ष|साल)"),
]


def fact_density(text: str) -> float:
    """Concrete facts (amounts, dates, %, durations) per 1,000 characters."""
    if not text:
        return 0.0
    normal = text.lower().translate(DEVANAGARI_DIGITS)
    matches = sum(len(pattern.findall(normal)) for pattern in FACT_PATTERNS)
    return 1000 * matches / len(text)


def keyword_density(text: str, keywords: list[str]) -> float:
    """Keyword hits per 1,000 characters. A keyword is a word start ("terminat"), or a
    phrase ("we propose") matched as text."""
    if not text:
        return 0.0
    tokens = tokenize(text)
    lower = " ".join(text.lower().split())
    hits = 0
    for keyword in keywords:
        if " " in keyword:
            hits += lower.count(keyword)
        else:
            hits += sum(token.startswith(keyword) for token in tokens)
    return 1000 * hits / len(text)


def _mean(vectors: list[list[float]]) -> list[float]:
    return [sum(values) / len(vectors) for values in zip(*vectors)]


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def _min_max(values: list[float]) -> list[float]:
    """Scale to 0-1 within the document. If all are equal the signal can't tell
    sections apart, so it is 0 for all of them."""
    low, high = min(values), max(values)
    if high - low < 1e-12:
        return [0.0] * len(values)
    return [(v - low) / (high - low) for v in values]


def group_sections(chunks: list[Chunk]) -> dict[str, list[Chunk]]:
    """Chunks grouped by section key, in document order."""
    sections: dict[str, list[Chunk]] = defaultdict(list)
    for chunk in sorted(chunks, key=lambda c: c.chunk_index):
        sections[chunk.section_key].append(chunk)
    return dict(sections)


def section_title(number: int, chunks: list[Chunk]) -> str:
    heading = next((c.heading for c in chunks if c.heading), None)
    return " ".join(heading.split()) if heading else f"Part {number}"


def weights(any_questions: bool) -> dict[str, float]:
    if any_questions:
        return dict(config.RANK_WEIGHTS)
    share = config.RANK_WEIGHTS["Q"] / 3
    return {"C": config.RANK_WEIGHTS["C"] + share, "D": config.RANK_WEIGHTS["D"] + share,
            "K": config.RANK_WEIGHTS["K"] + share, "Q": 0.0}


def rank_sections(
    chunks: list[Chunk],
    embeddings: dict[str, list[float]],
    keywords: list[str],
    question_hits: dict[str, int],
) -> list[RankedSection]:
    """Every section of one document with its signals and score, best first."""
    sections = group_sections(chunks)
    if not sections:
        return []
    keys = list(sections)
    texts = ["\n".join(c.text for c in sections[key]) for key in keys]
    all_vectors = [embeddings[c.id] for c in chunks if c.id in embeddings]
    doc_vector = _mean(all_vectors) if all_vectors else []
    raw_c = []
    for key in keys:
        vectors = [embeddings[c.id] for c in sections[key] if c.id in embeddings]
        raw_c.append(_cosine(_mean(vectors), doc_vector) if vectors and doc_vector else 0.0)
    raw = {
        "C": raw_c,
        "D": [fact_density(text) for text in texts],
        "K": [keyword_density(text, keywords) for text in texts],
        "Q": [math.log1p(question_hits.get(key, 0)) for key in keys],
    }
    scaled = {name: _min_max(values) for name, values in raw.items()}
    weight = weights(any(question_hits.get(key, 0) for key in keys))
    ranked = []
    for i, key in enumerate(keys):
        signals = {name: round(scaled[name][i], 3) for name in ("C", "D", "K", "Q")}
        score = sum(weight[name] * scaled[name][i] for name in signals)
        members = sections[key]
        ranked.append(RankedSection(
            section_key=key, title=section_title(i + 1, members), score=round(score, 3),
            signals=signals, summary="",
            page_start=min(c.page_start for c in members),
            page_end=max(c.page_end for c in members)))
    # Ties keep document order, so the result is the same every time.
    return sorted(ranked, key=lambda s: -s.score)
