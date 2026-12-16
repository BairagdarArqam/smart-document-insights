# API reference

What the server does today (FastAPI, `app/routes/`). The planned endpoints that are not
built yet are listed at the end. FastAPI also serves interactive docs at `/docs` while
the server runs.

Base URL locally: `http://127.0.0.1:8000`

## Common rules

### The `X-Workspace-Id` header

Every endpoint except `GET /health` and `GET /sections` needs this header:

```
X-Workspace-Id: 3f2b8c1e-6d4a-4b7e-9a51-0c2d8e7f1a23
```

- The browser makes a random UUID once and sends it with every request. There are no
  accounts: the workspace id is the only thing that separates one user's documents from
  another's.
- Every read, write and search is filtered by this id. A document or chunk from another
  workspace is answered with 404, exactly as if it did not exist.
- Missing header: `400 Missing workspace. Please reload the page.`
- Not a UUID: `400 Invalid workspace. Please reload the page.`
- Each request updates the workspace's `last_active_at`. Workspaces idle for
  `WORKSPACE_TTL_DAYS` (7) days are meant to be deleted by a cleanup job.

### Errors

Errors are **plain text, not JSON**: a short message that the page can show as it is.
Details go to the server log only.

| Status | When | Example body |
| --- | --- | --- |
| 400 | Bad input that we check ourselves (empty question, wrong language, bad header) | `Please type a question.` |
| 404 | Document or passage not in this workspace | `That document no longer exists.` |
| 413 | Upload file too large (shown per file, see `POST /documents`) | `This file is larger than 20 MB.` |
| 415 | Not a PDF, DOCX or TXT (shown per file) | `Please upload a PDF, DOCX or TXT file.` |
| 422 | Body or query does not match the schema (missing field, wrong type) | `The request was not in the expected format.` |
| 429 | Rate limit reached | `Too many requests. Please wait a while and try again.` |
| 503 | Groq is down, over its limit or has no key | `The answer service is busy right now. Please try again in a minute.` |
| 500 | A bug (logged in full) | `Something went wrong. Please try again.` |

### Rate limits

Counted per IP address and per group, over a sliding window of one hour. The counts are
kept in memory, so they reset when the server restarts, and each Cloud Run instance
counts on its own. Over the limit: `429`.

| Group | Endpoint | Limit per IP | Setting in `config.py` |
| --- | --- | --- | --- |
| upload | `POST /documents` | 10 requests / hour | `RATE_LIMIT_UPLOAD` |
| ask | `POST /ask` | 60 requests / hour | `RATE_LIMIT_ASK` |
| overview | `GET /documents/{id}/overview` | 20 **new** Overviews / hour (cached opens are free) | `RATE_LIMIT_OVERVIEW` |

All other endpoints have no limit.

### Shared JSON shapes

**Document**

```json
{
  "id": "9b1f0c4e2a7d4d6f8e3a5b7c9d1e2f30",
  "workspace_id": "3f2b8c1e-6d4a-4b7e-9a51-0c2d8e7f1a23",
  "filename": "leave_and_licence_kothrud.pdf",
  "section": "legal",
  "section_source": "auto",
  "language": "en",
  "pages": 4,
  "ocr_pages": [],
  "chunk_count": 9,
  "status": "ready",
  "error": null,
  "uploaded_at": "2026-12-16T10:15:02.114Z",
  "times_opened": 0
}
```

- `section`: one of `legal`, `research`, `financial`, `business`, `general`.
- `section_source`: `auto` (detected at the first Overview) or `user` (set by PATCH).
- `language`: `en`, `hi`, `mr` (or another code if detected).
- `status`: `processing`, `ready` or `failed`.

**Evidence**: a short exact quote and the chunk it comes from. The server checks every
quote against its chunk and drops the ones it cannot find.

```json
{ "chunk_id": "9b1f0c4e…:3", "quote": "The first 6 (six) months … shall be a lock-in period" }
```

Chunk ids are `"{doc_id}:{chunk_index}"`.

---

## `GET /health`

Is the server up? No header needed.

**Response 200**

```json
{ "status": "ok" }
```

---

## `POST /documents`

Upload 1 to 5 files. Each file is checked, its text extracted, chunked, embedded and
stored. The original file is **not** kept, only its chunk text and metadata.

**Request**

- Header: `X-Workspace-Id`
- Body: `multipart/form-data` with one or more parts named `files`

```
curl -X POST http://127.0.0.1:8000/documents \
  -H "X-Workspace-Id: 3f2b8c1e-6d4a-4b7e-9a51-0c2d8e7f1a23" \
  -F "files=@contract.pdf" -F "files=@notice.txt"
```

**Response 200**: one bad file never fails the others. Good files are stored and listed
in `documents`; bad ones are listed in `errors` with a friendly message and nothing of
them is stored.

```json
{
  "documents": [ { "...": "Document, see above" } ],
  "errors": [
    { "filename": "scan.pdf",
      "message": "We found no text in this file. If it is a scanned document, scanned pages aren't supported yet." }
  ]
}
```

Messages that can appear in `errors`:

| Problem | Message |
| --- | --- |
| Not .pdf, .docx or .txt | `Please upload a PDF, DOCX or TXT file.` |
| Content does not match the extension | `This file's content doesn't match its .pdf name. Please check the file.` |
| Over `MAX_FILE_MB` (20) | `This file is larger than 20 MB.` |
| Damaged or password-protected | `We couldn't read this file. It may be damaged or password-protected.` |
| No text (a scan; OCR is future work) | `We found no text in this file. If it is a scanned document, scanned pages aren't supported yet.` |
| Anything unexpected (logged) | `Something went wrong while reading this file. Please try again.` |

**Errors for the whole request**

| Status | Body |
| --- | --- |
| 400 | `Please upload at most 5 files at a time.` (`MAX_FILES_PER_UPLOAD`) |
| 400 | missing or invalid `X-Workspace-Id` |
| 422 | no `files` part in the form |
| 429 | upload rate limit |

---

## `GET /documents`

The Library: the workspace's documents, filtered and sorted. Everything is plain code on
stored values; nothing is scored by the LLM.

**Request**

- Header: `X-Workspace-Id`
- Query (all optional, combine freely):

| Parameter | Values | Meaning |
| --- | --- | --- |
| `section` | `legal`, `research`, `financial`, `business`, `general` | only documents in this section |
| `language` | `en`, `hi`, `mr`, … | only documents in this language (an unknown code just gives `[]`) |
| `q` | any text | documents whose file name **or** text contains it, ignoring case. A simple "contains" search over the stored chunk text, not Ask's meaning-based search. Blank = no filter |
| `sort` | `uploaded` (default), `pages`, `opened`, `name` | newest first, most pages first, most opened first, or file name A–Z |

```
GET /documents?section=legal&language=en&q=lock-in&sort=pages
```

**Response 200**: a JSON array of `Document` (possibly empty).

**Errors**

| Status | Body |
| --- | --- |
| 400 | `The section must be one of: legal, research, financial, business, general.` |
| 400 | `Sort must be one of: uploaded, pages, opened, name.` |
| 400 | missing or invalid `X-Workspace-Id` |

---

## `PATCH /documents/{doc_id}`

Change a document's section. The user's choice wins over detection
(`section_source` becomes `user`), and the cached Overview is cleared because it was
built for the old section.

**Request**

- Header: `X-Workspace-Id`
- Body (JSON):

```json
{ "section": "business" }
```

**Response 200**: the updated `Document`.

**Errors**

| Status | Body |
| --- | --- |
| 400 | `The section must be one of: legal, research, financial, business, general.` |
| 404 | `That document no longer exists.` |
| 422 | body has no `section` |

---

## `DELETE /documents/{doc_id}`

Delete a document, its chunks and its cached Overviews.

**Request**: header `X-Workspace-Id`.

**Response 204**: empty body.

**Errors**: 404 `That document no longer exists.` (also for another workspace's document).

---

## `GET /chunks/{chunk_id}`

One passage and the text just before and after it: what the page shows when a user
clicks a citation. The text is the original passage, never translated.

**Request**: header `X-Workspace-Id`. `chunk_id` is `"{doc_id}:{chunk_index}"`.

**Response 200**

```json
{
  "chunk_id": "9b1f0c4e…:3",
  "doc_id": "9b1f0c4e…",
  "filename": "leave_and_licence_kothrud.pdf",
  "page_start": 2,
  "page_end": 3,
  "page_label": "pp. 2–3",
  "text": "5. LOCK-IN PERIOD. The first 6 (six) months …",
  "previous_text": "4. SECURITY DEPOSIT …",
  "next_text": "6. MAINTENANCE …"
}
```

`previous_text` / `next_text` are `null` at the start or end of the document.
`page_label` is `"p. 3"` for one page and `"pp. 3–4"` for a range.

**Errors**: 404 `That passage no longer exists.` or `That document no longer exists.`

---

## `POST /ask`

Ask a question; get an answer with checked citations.

**Request**

- Header: `X-Workspace-Id`
- Body (JSON):

```json
{
  "question": "What is the lock-in period?",
  "doc_ids": ["9b1f0c4e…"],
  "answer_language": "auto"
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `question` | yes | at most `MAX_QUESTION_CHARS` (1000) characters |
| `doc_ids` | no | search only these documents; `null` or `[]` = the whole workspace |
| `answer_language` | no, default `auto` | `auto` (the question's language), `en`, `hi` or `mr` |

How it works: the question is searched with vector + BM25 hybrid search (top 8 chunks).
If the best vector similarity is below `SIMILARITY_THRESHOLD` (0.76) the LLM is not
called and `not_found` is `true`. Otherwise the chunks go to the LLM labelled `S1`..`S8`.
Only labels that we sent are kept as citations. A reply with no valid citation is retried
once, then returned with `verified: false`. With `ENABLE_TRANSLATION` on (default off), a
question in another language than the documents is also translated for search.

**Response 200**

```json
{
  "answer": "The first six months are a lock-in period [S1]. Leaving early means paying the fee for the remaining lock-in months [S2].",
  "citations": [
    {
      "label": "S1",
      "chunk_id": "9b1f0c4e…:3",
      "doc_id": "9b1f0c4e…",
      "filename": "leave_and_licence_kothrud.pdf",
      "page_start": 2,
      "page_end": 3,
      "page_label": "pp. 2–3"
    }
  ],
  "verified": true,
  "not_found": false
}
```

- `verified: false`: no valid citation survived, even after the retry. Show the answer
  with a warning.
- `not_found: true`: nothing relevant was found (below the threshold, or the LLM said so).
  `answer` then holds a short "not found" message in the answer language, `citations`
  is empty and `verified` is `false`. Check `not_found` first.

**Errors**

| Status | Body |
| --- | --- |
| 400 | `Please type a question.` |
| 400 | `Please keep the question under 1000 characters.` |
| 400 | `The answer language must be one of: auto, en, hi, mr.` |
| 400 | missing or invalid `X-Workspace-Id` |
| 422 | body has no `question` |
| 429 | ask rate limit |
| 503 | `The answer service is busy right now. Please try again in a minute.` or `The answer service isn't set up yet: the server has no GROQ_API_KEY.` |

---

## `GET /documents/{doc_id}/overview`

The document's Overview: key takeaway, biggest risk, facts, ranked sections, warnings and
(for legal documents) related Acts. The first call builds it (section detection, map-reduce
over the document, LLM calls); later calls return the cached copy.

**Request**

- Header: `X-Workspace-Id`
- Query: `language` = `auto` (default: the document's own language, English if it is not
  en/hi/mr), `en`, `hi` or `mr`. Each language is cached on its own; the facts and quotes
  are extracted once and reused for every language.

```
GET /documents/9b1f0c4e…/overview?language=en
```

**Response 200**

```json
{
  "doc_id": "9b1f0c4e…",
  "language": "en",
  "section": "legal",
  "coverage": {
    "parts_read": 4,
    "parts_total": 6,
    "pages": [ { "page_start": 1, "page_end": 18 }, { "page_start": 40, "page_end": 52 } ],
    "label": "Based on 4 of 6 parts (pp. 1–18, 40–52)"
  },
  "key_takeaway": "An 11-month leave and licence of a Kothrud flat with a 6-month lock-in.",
  "key_takeaway_evidence": [ { "chunk_id": "9b1f0c4e…:0", "quote": "…" } ],
  "biggest_risk": {
    "title": "Lock-in penalty",
    "explanation": "Leaving in the first six months costs the remaining months' fee.",
    "level": "High",
    "evidence": [ { "chunk_id": "9b1f0c4e…:3", "quote": "…" } ]
  },
  "facts": [
    { "kind": "amount", "value": "₹28,000 per month", "evidence": [ { "chunk_id": "…", "quote": "…" } ] }
  ],
  "sections": [
    {
      "section_key": "lock-in-period",
      "title": "5. Lock-in period",
      "page_start": 2,
      "page_end": 3,
      "score": 0.81,
      "signals": { "C": 0.9, "D": 0.7, "K": 0.8, "Q": 0.0 },
      "summary": "The first six months cannot be ended without paying the rest."
    }
  ],
  "warnings": [ { "title": "…", "explanation": "…", "level": "Medium", "evidence": [] } ],
  "extras": {
    "related_laws": [
      {
        "act_id": "maharashtra_rent_control_act_1999",
        "name": "Maharashtra Rent Control Act, 1999",
        "url": "https://www.indiacode.nic.in/handle/123456789/15817",
        "evidence": [ { "chunk_id": "…", "quote": "registered under Section 55 …" } ]
      }
    ]
  },
  "model": "map: openai/gpt-oss-120b; reduce: openai/gpt-oss-120b",
  "generated_at": "2026-12-16T10:20:44.512Z"
}
```

- `coverage`: long documents are read in parts of up to `MAP_PART_TOKENS` (3000) tokens, at most
  `OVERVIEW_MAX_MAP_CALLS` (4) parts, chosen by section rank. `label` says how much was
  read, e.g. `Based on the whole document (pp. 1–2)`, `Based on all 3 parts (pp. 1–11)`
  or `Based on 4 of 6 parts (pp. 1–18, 40–52)`. The page should always show it.
- `sections[].score` and `signals` come from code (`rank.py`), never from the LLM.
  `sections` is sorted by score.
- `level` (Low / Medium / High) is an LLM label shown next to its quoted evidence, not a
  score.
- `extras.related_laws` is present only for the legal section (`{}` otherwise). Ids come
  from the fixed list in `app/sections/legal/reference.py`; `name` and `url` always come
  from that list, never from the LLM.

**Errors**

| Status | Body |
| --- | --- |
| 400 | `The overview language must be one of: auto, en, hi, mr.` |
| 400 | missing or invalid `X-Workspace-Id` |
| 404 | `That document no longer exists.` |
| 429 | overview rate limit (only when a new Overview would be built) |
| 503 | `We couldn't write the overview right now. Please try again in a minute.` or the Groq busy / no-key messages |

---

## `GET /sections`

The fixed list of sections, their starter questions (shown in Ask) and their report
templates (shown in Reports). One template per section for now. No header needed.

**Response 200**

```json
[
  {
    "key": "legal",
    "name": "Legal",
    "starter_questions": [
      "Who are the parties and what does each have to do?",
      "How can this agreement be terminated, and with how much notice?"
    ],
    "report_templates": [
      {
        "id": "legal.contract_review",
        "name": "Contract review",
        "headings": [
          { "title": "Parties and obligations",
            "question": "Who are the parties, and what must each of them do and pay?" },
          { "title": "Termination",
            "question": "How can the agreement be ended, with how much notice, and what happens then?" }
        ]
      }
    ]
  }
]
```

Template ids: `legal.contract_review`, `research.paper_review`,
`financial.financial_review`, `business.business_review`, `general.summary`. Each
heading's `question` is what the server searches to find the passages for that part of
the report.

---

## `DELETE /workspace`

Delete everything in the caller's workspace now: documents, chunks, cached Overviews,
map results and question counts. The same as the 7-day cleanup, but at once.
Other workspaces are not touched.

**Request**: header `X-Workspace-Id`. No body.

**Response 204**: empty body. Deleting an empty or unknown workspace also gives 204: the
result is the same, nothing is left. The page can keep using the same workspace id; it
starts empty.

**Errors**: 400 missing or invalid `X-Workspace-Id`.

---

## Planned, not built yet

From `docs/PLAN.md` "API endpoints":

| Endpoint | Status |
| --- | --- |
| `POST /reports` `{doc_ids, template}` → `Report` (10 / hour) | not built (`RATE_LIMIT_REPORT` is already in config) |
| `POST /compare` `{doc_ids: [a, b]}` (10 / hour) | not built (`RATE_LIMIT_COMPARE` is already in config) |
