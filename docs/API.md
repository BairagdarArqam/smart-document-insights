# API reference

What the server does today (FastAPI, `app/routes/`): every endpoint is built, Reports
and Compare included. FastAPI also serves interactive docs at `/docs` while the server
runs.

Base URL locally: `http://127.0.0.1:8000`

**Without Groq**: `python scripts/dev_frontend.py` runs the same API on
`http://127.0.0.1:8001` with a stand-in AI (real embedding model, empty temporary data).
Every endpoint works, with placeholder text whose citations pass the server's checks:
- Ask: a question containing `unverified` gets an uncited reply, one containing
  `notfound` gets `not_found`.
- Overview: facts and warnings quoted word for word from the document.
- Reports: each heading quotes its first source; the last heading is always `not_found`.
- Compare: one difference per changed part, citing its `A` and `B` labels.
- `--fail` makes every AI call fail (503), `--delay 5` makes each one take 5 seconds.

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
| 413 | Upload over 30 MB in total (the whole request is refused) | `One upload can be at most 30 MB in total. Please upload fewer files at a time.` |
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
| report | `POST /reports` | 10 **new** reports / hour (cached ones and `cached_only` peeks are free) | `RATE_LIMIT_REPORT` |
| compare | `POST /compare` | 10 **new** comparisons / hour (cached ones and `cached_only` peeks are free) | `RATE_LIMIT_COMPARE` |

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
- `times_opened`: how often the document's Overview was opened (`GET
  /documents/{id}/overview`, cached or new; a `cached_only` peek does not count). Used by
  the Library's `sort=opened`.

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
| 413 | `One upload can be at most 30 MB in total. Please upload fewer files at a time.` (`MAX_UPLOAD_MB`; nothing is stored). On Cloud Run, a request over 32 MiB is refused by Cloud Run itself before it reaches the app, with its own error page, so the page should check sizes before sending: one file per request is safest |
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

Delete a document, its chunks, its cached Overviews, and every report and comparison
made from it.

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
  "not_found": false,
  "searched_doc_ids": ["9b1f0c4e…"]
}
```

- `verified: false`: no valid citation survived, even after the retry. Show the answer
  with a warning.
- `not_found: true`: nothing relevant was found (below the threshold, or the LLM said so).
  `answer` then holds a short "not found" message in the answer language, `citations`
  is empty and `verified` is `false`. Check `not_found` first.
- `searched_doc_ids`: the documents actually searched: the `doc_ids` sent that exist in
  this workspace, or every document of the workspace when none were sent. Ids that are
  unknown, deleted or from another workspace are left out, so the page can show the true
  scope ("Searched 2 documents"). Present on `not_found` answers too.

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
- Query:
  - `language` = `auto` (default: the document's own language, English if it is not
    en/hi/mr), `en`, `hi` or `mr`. Each language is cached on its own; the facts and
    quotes are extracted once and reused for every language.
  - `cached_only` = `false` (default) or `true`. With `true` the server never builds an
    Overview: it returns the cached one, or **204 No Content** if there is none yet in
    that language. No LLM call, no rate limit used, and `times_opened` is not counted. Use
    it to show an existing Overview without spending a Groq call (e.g. in the Library).

```
GET /documents/9b1f0c4e…/overview?language=en
GET /documents/9b1f0c4e…/overview?language=en&cached_only=true
```

**Response 204** (only with `cached_only=true`): no Overview in this language yet. Empty
body.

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
| 429 | overview rate limit (only when a new Overview would be built; never with `cached_only=true`) |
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
map results, question counts, reports and comparisons. The same as the 7-day cleanup,
but at once.
Other workspaces are not touched.

**Request**: header `X-Workspace-Id`. No body.

**Response 204**: empty body. Deleting an empty or unknown workspace also gives 204: the
result is the same, nothing is left. The page can keep using the same workspace id; it
starts empty.

**Errors**: 400 missing or invalid `X-Workspace-Id`.

---

## `POST /reports`

Write a report from a section's template over one or more documents. The first request
writes it (one LLM call, two if no part had a valid citation); the same request again
returns the cached copy for free.

How it works: each heading's question (see `GET /sections`) is searched in the chosen
documents, top `REPORT_CHUNKS_PER_HEADING` (3) chunks. A heading whose best chunk is
below the similarity threshold is "not found" without asking the LLM. The other
headings' chunks go to one LLM call as `S1`..`Sn` (up to `REPORT_MAX_SOURCE_TOKENS`,
5000, shared out heading by heading). Citations are checked per heading like `/ask`.
The Markdown is built by the server, not the LLM.

**Request**

- Header: `X-Workspace-Id`
- Query: `cached_only` = `false` (default) or `true`. With `true` the server never makes
  a new report: it returns the cached one, or **204 No Content** if there is none for this
  request yet. No LLM call and no rate limit used; the body is still checked, so a bad
  request still gets its 400 or 404. Use it to show an existing report without spending a
  Groq call (same as the Overview's `cached_only`).
- Body (JSON):

```json
{
  "doc_ids": ["9b1f0c4e…"],
  "template": "legal.contract_review",
  "language": "auto"
}
```

| Field | Required | Meaning |
| --- | --- | --- |
| `doc_ids` | yes | 1 to `REPORT_MAX_DOCS` (5) documents of this workspace; repeats are ignored |
| `template` | yes | a template id from `GET /sections`, e.g. `legal.contract_review`. Any template works with any document |
| `language` | no, default `auto` | `auto` (the documents' language if they all share one, else English), `en`, `hi` or `mr` |

**Response 204** (only with `cached_only=true`): no report for this request yet. Empty
body.

**Response 200**: a `Report`

```json
{
  "id": "5f0c2a9e1b7d4c3a8e6f0b12",
  "doc_ids": ["9b1f0c4e…"],
  "template": "legal.contract_review",
  "template_name": "Contract review",
  "language": "en",
  "sections": [
    {
      "title": "Termination",
      "text": "Either party may end the agreement with 30 days' written notice [S2].",
      "citations": [
        { "label": "S2", "chunk_id": "9b1f0c4e…:4", "doc_id": "9b1f0c4e…",
          "filename": "it_support_agreement_v1.pdf", "page_start": 3, "page_end": 3,
          "page_label": "p. 3" }
      ],
      "verified": true,
      "not_found": false
    },
    {
      "title": "Disputes and governing law",
      "text": "I couldn't find this in your documents.",
      "citations": [],
      "verified": false,
      "not_found": true
    }
  ],
  "markdown": "# Contract review\n\nDocuments: it_support_agreement_v1.pdf\n\n## Termination\n\n…\n\n## Sources\n\n- [S2] it_support_agreement_v1.pdf, p. 3\n",
  "citations": [ { "label": "S2", "...": "every citation used, in order" } ],
  "model": "openai/gpt-oss-120b",
  "generated_at": "2026-12-16T11:02:13.401Z"
}
```

- `id` is a hash of (template, documents, language): the same request always gets the
  same id.
- Per section: `not_found: true` = the documents don't cover this heading (check it
  first); `verified: false` with `not_found: false` = written, but no valid citation
  survived. The Markdown marks such a part with "_(No source could be checked for this
  part.)_".
- `model` is `"none"` when nothing passed the threshold and no LLM call was made.

**Errors**

| Status | Body |
| --- | --- |
| 400 | `Please choose at least one document for the report.` |
| 400 | `Please choose at most 5 documents for one report.` |
| 400 | `That report template doesn't exist. The list is in GET /sections.` |
| 400 | `The report language must be one of: auto, en, hi, mr.` |
| 400 | missing or invalid `X-Workspace-Id` |
| 404 | `That document no longer exists.` (also for another workspace's document) |
| 422 | body has no `doc_ids` or `template` |
| 429 | report rate limit (only when a new report would be written; never with `cached_only=true`) |
| 503 | `We couldn't write the report right now. Please try again in a minute.` or the Groq busy / no-key messages |

---

## `GET /reports/{report_id}`

A report made earlier, by its id. No LLM call.

**Request**: header `X-Workspace-Id`.

**Response 200**: the `Report`.

**Errors**: 404 `That report no longer exists. Please make it again.` (also after one of
its documents was deleted, or for another workspace's report).

---

## `GET /reports/{report_id}/markdown`

The report as a Markdown file download (PDF export is future work).

**Request**: header `X-Workspace-Id`.

**Response 200**: `Content-Type: text/markdown; charset=utf-8`,
`Content-Disposition: attachment; filename="legal_contract_review.md"`, the body is the
report's `markdown`.

**Errors**: 404 as above.

---

## `POST /compare`

Compare two documents, e.g. two versions of a contract: what changed, cited to both. The
first request makes it (at most one LLM call, two if no difference had a valid label);
the same request again returns the cached copy for free.

How it works:

1. **Align (code)**: each chunk of A is paired with its most similar chunk of B. A pair
   counts only when each is the other's best match and the similarity is at least
   `COMPARE_MATCH_MIN` (0.93). Every other chunk is "only in A" or "only in B".
2. **Same text (code)**: a pair with the same text, ignoring spacing and line-end
   hyphens, is `same`. Identical documents need no LLM call at all.
3. **Differences (one LLM call)**: changed pairs and one-sided chunks are sent labelled
   `A1`.. and `B1`.. (up to `COMPARE_MAX_SOURCE_TOKENS`, 5000; `coverage` says how many
   fitted). Each difference must cite a label that was sent; the others are dropped.

**Request**

- Header: `X-Workspace-Id`
- Query: `cached_only` = `false` (default) or `true`. With `true` the server never makes
  a new comparison: it returns the cached one, or **204 No Content** if there is none for this
  request yet. No LLM call and no rate limit used; the body is still checked, so a bad
  request still gets its 400 or 404. Use it to show an existing comparison without spending a
  Groq call (same as the Overview's `cached_only`).
- Body (JSON):

```json
{ "doc_ids": ["<A: e.g. the old version>", "<B: the new version>"], "language": "auto" }
```

| Field | Required | Meaning |
| --- | --- | --- |
| `doc_ids` | yes | exactly two different documents of this workspace. The order matters: A first, B second |
| `language` | no, default `auto` | `auto` (the documents' language if both share one, else English), `en`, `hi` or `mr` |

**Response 204** (only with `cached_only=true`): no comparison for this request yet.
Empty body.

**Response 200**: a `Comparison`

```json
{
  "id": "c41e9a07b2d85f3e6a1d0c94",
  "doc_a": "9b1f0c4e…",
  "doc_b": "0d7e3f2a…",
  "filename_a": "it_support_agreement_v1.pdf",
  "filename_b": "it_support_agreement_v2.pdf",
  "language": "en",
  "parts": [
    {
      "status": "same",
      "a": { "label": "A1", "chunk_id": "9b1f0c4e…:0", "doc_id": "9b1f0c4e…",
             "filename": "it_support_agreement_v1.pdf", "page_start": 1, "page_end": 1,
             "page_label": "p. 1" },
      "b": { "label": "B1", "chunk_id": "0d7e3f2a…:0", "...": "same shape" },
      "similarity": 0.999,
      "a_text": "IT SUPPORT AND MAINTENANCE SERVICES AGREEMENT …",
      "b_text": "IT SUPPORT AND MAINTENANCE SERVICES AGREEMENT …"
    },
    { "status": "changed", "a": { "label": "A4", "...": "…" }, "b": { "label": "B4", "...": "…" },
      "similarity": 0.951, "a_text": "… a fixed fee of ₹1,85,000 per month …",
      "b_text": "… a fixed fee of ₹1,98,000 per month …" },
    { "status": "only_b", "a": null, "b": { "label": "B6", "...": "…" }, "similarity": null,
      "a_text": null, "b_text": "9. Data Protection. …" }
  ],
  "differences": [
    {
      "title": "Termination notice",
      "detail": "Notice for termination goes from 30 days [A4] to 60 days [B4].",
      "citations": [ { "label": "A4", "...": "…" }, { "label": "B4", "...": "…" } ],
      "cites_both": true
    }
  ],
  "coverage": { "parts_sent": 3, "parts_total": 3, "label": "All 3 changed parts compared" },
  "verified": true,
  "model": "openai/gpt-oss-120b",
  "generated_at": "2026-12-16T11:05:40.022Z"
}
```

- `parts` (code, not LLM): A's order, then the parts found only in B. `status` is
  `same`, `changed`, `only_a` or `only_b`. Each side is a `Citation` (label, file, pages),
  and `a_text` / `b_text` hold that side's passage, the original text untranslated
  (`null` for a missing side), so the page can show both sides with no `GET /chunks`
  call. `GET /chunks/{chunk_id}` still works for the passage's neighbours.
- `differences` (LLM, checked): `cites_both` is `true` when the difference cites a passage
  from each document. A difference about an added or removed part may cite one side only.
- `coverage.label`: `No differences in the text`, `All 3 changed parts compared` or
  `5 of 9 changed parts compared`.
- `verified: false`: the LLM listed differences, but none had a valid label, even after
  the retry. An empty `differences` with `verified: true` means the changes don't alter the
  meaning (or there were none).
- `id` is a hash of (A, B, language): `[a, b]` and `[b, a]` are two comparisons.

**Errors**

| Status | Body |
| --- | --- |
| 400 | `Please choose two different documents to compare.` |
| 400 | `The comparison language must be one of: auto, en, hi, mr.` |
| 400 | missing or invalid `X-Workspace-Id` |
| 404 | `That document no longer exists.` (also for another workspace's document) |
| 422 | body has no `doc_ids` |
| 429 | compare rate limit (only when a new comparison would be made; never with `cached_only=true`) |
| 503 | `We couldn't compare the documents right now. Please try again in a minute.` or the Groq busy / no-key messages |

---

## `GET /compare/{comparison_id}`

A comparison made earlier, by its id. No LLM call.

**Request**: header `X-Workspace-Id`.

**Response 200**: the `Comparison`.

**Errors**: 404 `That comparison no longer exists. Please run it again.` (also after one
of its documents was deleted, or for another workspace's comparison).
