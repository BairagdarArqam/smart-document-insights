# Smart Document Insights

Upload PDFs, Word files and text files, then ask questions, read an Overview, generate
reports and compare two versions of a document. Every answer is cited back to the passage
it came from, with its document and page, and the server checks every citation and quote
against what it actually sent to the model. Built with retrieval-augmented generation
(RAG): chunk → embed → search → LLM, with each step written as a short, readable function
instead of a RAG framework.

Final-year B.E. (AI & DS) project.

- **Upload** PDF, DOCX and TXT, several files at once. The real file type is checked, and
  bad files are listed with a friendly reason instead of being stored.
- **Ask with citations.** Answers cite `[S1]`-style sources that open the original passage,
  with page ranges ("pp. 3–4"). If the documents don't cover the question, the app says so
  without asking the LLM.
- **Overview.** Key takeaway, important facts, warnings with their risk level and the
  quoted evidence, sections ranked by importance, and the Indian Acts a legal document
  relies on (from a fixed, checked list with India Code links).
- **Reports.** A report template per document type (e.g. "Financial review"), one cited
  paragraph per heading, exported as Markdown.
- **Compare.** Two versions of a document side by side: what changed, cited to both files,
  with word-level highlights.
- **Saved.** Bookmark answers, passages, Overview cards and reports in the browser. No login.
- **Sections.** Legal, financial, research, business and general documents each get their
  own section pack: what to extract, what counts as a risk, keywords and report headings.
- **Hindi and Marathi.** Documents and questions in English, Hindi or Marathi; answers in
  the question's language by default, or in a language you pick.

## Screenshots

<!-- Add the images to docs/images/ and replace the placeholders below. -->

| Library | Ask |
| --- | --- |
| ![Library](docs/images/library.png) | ![Ask with citations](docs/images/ask.png) |

| Overview | Compare |
| --- | --- |
| ![Overview](docs/images/overview.png) | ![Compare](docs/images/compare.png) |

## Architecture

One FastAPI service does two jobs. **Ingest** turns an upload into page-tagged chunks.
**Answer** retrieves chunks and asks the LLM, which may only cite the labels it was given.

```mermaid
flowchart LR
    subgraph Ingest["Ingest (once per upload)"]
        U[Upload PDF / DOCX / TXT] --> V[Check file type and size]
        V --> X[Extract text per page<br/>PyMuPDF, python-docx]
        X --> C[Chunk at headings,<br/>keep page_start / page_end]
        C --> E[Embed<br/>multilingual-e5-small]
    end
    E --> VS[(Chroma<br/>vectors + chunk text)]
    C --> BM[(BM25 index<br/>same chunks)]
    X --> MS[(SQLite<br/>documents, cache)]

    subgraph Answer["Answer (per question)"]
        Q[Question] --> QE[Embed question]
        QE --> R[Vector search + BM25<br/>merged by RRF, top 8]
        R --> T{Best vector score<br/>≥ 0.76?}
        T -- no --> NF[Not found<br/>no LLM call]
        T -- yes --> L[LLM on Groq<br/>sources labelled S1..S8]
        L --> CC[Check citations:<br/>drop labels we didn't send]
        CC --> A[Answer with document<br/>and page for each citation]
    end
    VS --> R
    BM --> R
```

| Layer | Choice | Why |
| --- | --- | --- |
| API | FastAPI, Pydantic v2 | Typed requests and responses, OpenAPI docs for free |
| LLM | Groq: `openai/gpt-oss-120b` (main), `openai/gpt-oss-20b` (Overview map step) | Fast, with a free tier; two models give two daily quotas |
| Embeddings | `intfloat/multilingual-e5-small` (384 dims) | Runs on CPU, no API cost, covers Hindi and Marathi |
| Vector store | ChromaDB | Local and simple; sits behind a small interface |
| Keyword search | `rank_bm25` | Exact strings like "clause 7.2" or "EBITDA" |
| Metadata | SQLite | Documents, cached Overviews, Reports and Comparisons |
| Text | PyMuPDF, python-docx, `langchain-text-splitters` | Per-page text, tables and headings; only the splitter, no framework |
| Frontend | Plain HTML/JS + Tailwind (standalone CLI) | No build chain to explain; FastAPI serves the files |
| Tests and CI | pytest, FastAPI TestClient, GitHub Actions | Fakes for the LLM and the embedder: no API key needed |
| Deploy | Docker on Google Cloud Run | One container, scales to zero |

The full design (ranking formula, data schema, API, roadmap) is in
[docs/PLAN.md](docs/PLAN.md); every endpoint is described in [docs/API.md](docs/API.md).

## Design decisions

**Grounding by ID.** The retrieved chunks go to the LLM labelled `S1`..`S8`. The server
reads the labels in the reply, drops any it didn't send, and fills in document and page
itself. Overview facts and warnings must quote their source, and each quote is checked
against that chunk's text. An answer without a valid citation is retried once, then shown
as unverified.

**The LLM never produces scores.** The Overview ranks sections with four signals computed
in code: how central the section is to the document (embeddings), how dense it is in
amounts and dates (regex), section keywords, and how often users' questions hit it:
`score = 0.35 C + 0.25 D + 0.25 K + 0.15 Q`. The LLM only writes summaries of what the
formula puts on top. Its Low/Medium/High risk labels are always shown with their quote.

**Hybrid search, merged by reciprocal rank fusion.** Vector search finds meaning; BM25
finds exact strings such as clause numbers, amounts and "EBITDA". Reciprocal rank fusion
(RRF) merges the two ranked lists by adding `1 / (60 + rank)` from each, so no scores need
to be put on one scale. Only the vector score counts for the "not found" threshold.

**Heading-aware chunking with page ranges.** The text is cut at every detected heading
first, then split into chunks of about 1,200 characters. Chunks may cross a page break so a
clause stays whole, and every chunk stores `page_start` and `page_end`, so a citation shows
"pp. 3–4" instead of guessing a page.

**Section packs.** Each document type is a folder in `app/sections/` with its fact kinds,
what to look for, warning focus, keywords, starter questions and report headings. The LLM
picks the section from a fixed list when the Overview is first built; anything else
becomes "general".

**A smaller model for the Overview's map step.** Groq's free tier limits each model
separately (100 requests and 200,000 tokens a day). The Overview reads a long document in
up to 4 parts ("map") and then writes the summary ("reduce"). The map step runs on
`gpt-oss-20b`, which found as many facts as `gpt-oss-120b` (see below), so an Overview
costs the main model one request and its quota stays for Ask.

**Overview coverage vs Ask.** An Overview reads only the top-ranked parts that fit the
quota, and says so: "Based on 4 of 21 parts (pp. 1–5, 29–39, 43–49)". Ask, Reports and
Compare search the whole document, so a fact outside the Overview's parts is still found by
asking.

## Evaluation

The test set is 26 documents in [eval/docs/](eval/docs/): 24 generated by
`eval/make_docs.py` with fictional names and figures (so every answer and its page are
known), including edge cases (a scanned Marathi page, a password-protected PDF, a blank
PDF, the same notice as DOCX and TXT), and 2 openly licensed arXiv papers (CC BY). [eval/questions.jsonl](eval/questions.jsonl)
holds 105 questions with their answer and page range, 26 of them unanswerable from the
document on purpose. All numbers below come from the files in
[eval/results/](eval/results/), where each table is explained in full.

### Retrieval

hit@8 = the evidence is in the top 8 chunks. *Alone* = the document is the only one in its
workspace; *library* = all test documents in one workspace, nothing ticked.
([retrieval.md](eval/results/retrieval.md))

| Questions | n | alone, vector | alone, hybrid | library, vector | library, hybrid |
| --- | --- | --- | --- | --- | --- |
| English question, English document | 63 | 60/63 (95%) | 59/63 (94%) | 53/63 (84%) | 53/63 (84%) |
| English question, Hindi/Marathi document | 6 | 6/6 (100%) | 6/6 (100%) | 4/6 (67%) | 4/6 (67%) |
| Hindi/Marathi question, Hindi/Marathi document | 7 | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) |
| **All answerable** | 76 | 73/76 (96%) | 72/76 (95%) | 64/76 (84%) | 64/76 (84%) |

The similarity threshold (0.76) keeps every answerable question, alone and in the library.
It stops only off-topic questions: the scores of answerable and unanswerable questions
overlap, so refusing the unanswerable ones is the LLM's job, not the threshold's.

### Overview

Fact recall = known facts from the fact sheets found in the Overview; quotes kept = evidence
quotes that passed the check against their chunk. Map step only, the same 21 documents.
([overview.md](eval/results/overview.md))

| Map model | Fact recall | Quotes kept |
| --- | --- | --- |
| `gpt-oss-120b` | 84/113 (74%) | 511/525 (97%) |
| `gpt-oss-20b` | 83/113 (73%) | 636/679 (94%) |

### Choosing the map model

| Section | Docs | 20b facts | 120b facts | 20b quotes kept | 120b quotes kept |
| --- | --- | --- | --- | --- | --- |
| Business | 4 | 16/24 (67%) | 17/24 (71%) | 96% | 100% |
| Financial | 6 | 22/31 (71%) | 21/31 (68%) | 92% | 92% |
| General | 2 | 8/8 (100%) | 7/8 (88%) | 100% | 100% |
| Legal | 7 | 32/40 (80%) | 32/40 (80%) | 95% | 99% |
| Research | 2 | 5/10 (50%) | 7/10 (70%) | 79% | 100% |
| **All** | 21 | **83/113 (73%)** | **84/113 (74%)** | **94%** | **97%** |

One fact apart out of 113, so quota decided it: with 120b mapping, about 10 Overviews a day
would use up the main model. 20b gets more quotes wrong, but the quote check drops a wrong
quote before it reaches the user. The trade-off is research papers (5/10 vs 7/10).

### Financial pack

Measured with `gpt-oss-20b`, map only, on the 6 financial documents.

| Version of the pack | Fact recall | Quotes kept |
| --- | --- | --- |
| Basic pack (metrics, parties, dates) | 22/31 (71%) | 92% |
| Completed pack (+ dividend, operations, cost, debt, liability) | 23/31 (74%) | 96% |
| + headline figures and loan security named | 26/31 (84%) | 94% |

The last step fixed a real failure: the model had filed every line of a results table
(finance costs, depreciation, tax) as a headline "metric" and left EBITDA out. Naming the
headline figures brought back EBITDA in two quarters, the full-year totals and the loan's
collateral value. One run on 31 facts, so read it as a direction, not a precise size.

### Compare, live check

Version 1 vs version 2 of the test set's IT support agreement, one call to `gpt-oss-120b`
([compare_live.md](eval/results/compare_live.md)): **all 5 changes in the fact sheet were
found** (fee, response times, termination notice 30 → 60 days, liability cap, a new data
protection clause), each cited to both files with pages; the new clause is cited to
version 2 only, as it should be.

### Answer quality

`eval/run.py` asked all 105 questions with their document ticked, using `gpt-oss-120b`
(101 answered; the 4 about the scanned Marathi page are skipped until OCR exists). A fixed
random sample of 40 answers was graded by hand against one standard: *does it answer the
question asked* (correct / partly / wrong), and does the cited passage support it.
`gpt-oss-20b` graded all 101 answers with the same labels and agreed with the hand grades
on 95% of the 40. ([answers.md](eval/results/answers.md))

| Measure | Result |
| --- | --- |
| Correct, hand-graded | 36/40 (90%) |
| Correct or partly correct, hand-graded | 38/40 (95%) |
| Citation supports the answer, hand-graded (answers with citations) | 33/34 (97%) |
| Refused the unanswerable questions | 24/25 (96%) |
| Answerable questions wrongly refused | 2/76 (3%) |
| At least one valid citation, of the answers given | 74/74 (100%) |
| Cited the evidence passage, of the answers given | 72/74 (97%) |
| All key figures in the answer, of the answers with figures | 31/39 (79%) |
| `gpt-oss-20b` grader agrees with the hand grades: correctness | 38/40 (95%) |
| `gpt-oss-20b` grader agrees with the hand grades: citation support | 33/34 (97%) |
| `gpt-oss-20b` grader, all 101 answers: correct | 94/101 (93%) |
| Median time per question (search + Groq call) | 1.1 s (34 questions) |

The as-measured median is 49.6 s because the eval script paces its own calls to stay under
Groq's free-tier limit of 8,000 tokens a minute, so about every other question waited
for a minute; the app does no such pacing.

Most of the errors trace back to retrieval: both wrongly refused questions, and two wrong
answers on the arXiv papers, are questions whose evidence the retrieval eval already
showed outside the top 8. The one unanswerable question that was answered (can the
licensee install a solar water heater on the terrace?) cites a real clause against
"structural change or addition", but the agreement never mentions a terrace: an
over-confident inference, not an invented quote.

## Interesting findings

**The chunker hid a third of the headings.** The first chunker split the whole text into
1,200-character pieces, so a short clause or agenda item often landed in the middle of the
previous heading's chunk. Those headings disappeared from the section ranking. Cutting at
every heading first raised the headings kept from 295/465 (63%) to 464/465 (99%); in the
seven legal documents and the loan letter it was 43 of 100 before
([chunking.md](eval/results/chunking.md)). Board minutes went from 4/9 agenda items to 9/9.

**The bigger model altered numbers while quoting, and the quote check caught it.** On the
loan sanction letter, `gpt-oss-120b` found only 2 of 6 facts because it changed figures in
its "exact" quotes. None of them reached the user, because each quote is compared with the
passage it cites:

| 120b's quote | The document says |
| --- | --- |
| "…which is presently **10.10%** per annum" | **10.40%** per annum |
| "…valued at **₹1,12,00,000** by the Bank's approved valuer" | **₹1,62,00,000** |
| "This sanction is valid for **0** (ninety) days" | **90** (ninety) days |
| "a prepayment charge of **0%** of the amount prepaid" | **2%** |

This is the argument for checking quotes in code instead of trusting the model, whatever
its size.

**Cross-language search fails in a library.** An English question about the Marathi
divorce agreement ("What is the total permanent alimony amount…?") finds its passage at rank
5 when the document is alone. In the full library, vector search ranked it 175th in the
first retrieval run (15 Dec, in the git history of `eval/results/retrieval.md`), and it is
outside the top 8 by both vector and hybrid search now: chunks of other documents score
higher than the right Marathi one. Overall,
English questions about Hindi/Marathi documents drop from 6/6 alone to 4/6 in the library.
Translating the question for search is built (`ENABLE_TRANSLATION`) but off by default,
because it costs an LLM call per question on the free tier.

## Run it locally

Windows, Git Bash, Python 3.11 or newer. You need a free Groq API key from
[console.groq.com](https://console.groq.com/keys) for the real LLM.

```bash
git clone https://github.com/BairagdarArqam/smart-document-insights.git
cd smart-document-insights
python -m venv venv
source venv/Scripts/activate
pip install -e ".[dev,ml]"        # ml = the embedding model (sentence-transformers, torch)
cp .env.example .env              # then put your GROQ_API_KEY in .env
uvicorn app.main:app --reload     # http://127.0.0.1:8000
```

The first start downloads the embedding model (about 470 MB) once.

**No Groq quota?** `python scripts/dev_frontend.py` starts the app on
http://127.0.0.1:8001 with a stand-in LLM that answers Ask, Overview, Reports and Compare
with fixed, correctly cited text, and with temporary data. Good for trying the interface.

**Tests** never call Groq or download the model (they use the fakes in `tests/fakes.py`):

```bash
pytest
```

**Evaluation** (needs `pip install -e ".[eval]"` to rebuild the test documents):

```bash
python eval/make_docs.py --check     # the test documents are reproducible
python eval/chunk_report.py          # chunk stats; evidence sits inside one chunk
python eval/retrieval.py             # hit@8 and the threshold table, no LLM calls
python eval/overview.py --map-only   # Overview fact recall (Groq calls, cached)
python eval/run.py answer            # answer eval (Groq calls, cached; rerun daily until done)
python eval/run.py autograde         # gpt-oss-20b grades every answer
python eval/run.py sheet             # the fixed 40-answer hand-grading sheet (CSV)
python eval/run.py report --grades eval/results/grading_sheet.csv
```

`eval/overview.py` and `eval/run.py` cache every Groq reply in `eval/results/`, so a run
stopped by the daily limit continues where it stopped, and `--offline` rescores from the
cache with no calls.

**Docker:** see [docs/DEPLOY.md](docs/DEPLOY.md).

## Limitations and future work

- **No OCR.** A scanned page adds no text, and a fully scanned document is refused with a
  friendly message. Tesseract (`eng+hin+mar`) is future work; the scanned Marathi page is
  already in the test set.
- **Cross-language search is off by default.** It needs one extra LLM call per question,
  and its end-to-end effect is not measured yet (see the finding above).
- **Overview coverage.** On a long document the Overview reads at most 4 parts, chosen by
  the ranking, and shows which. The annual report's GST demand (pp. 75–85) is outside them;
  Ask finds it.
- **Data lives in the container.** Chroma and SQLite run inside the Cloud Run instance, so
  uploads disappear when it stops, and it runs as a single instance. Pinecone and Firestore
  behind the existing store interfaces would remove both limits.
- **Compare handles two documents.** Comparing a series (e.g. four quarterly reports) is
  future work, as is PDF export of reports (Markdown export works).
- **Small evaluation.** One run per configuration on 26 documents and 105 questions; a
  difference of one or two facts is within noise.
