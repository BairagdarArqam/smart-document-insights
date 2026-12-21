# Answer evaluation (2026-12-21)

Every question in eval/questions.jsonl, asked with its document ticked; answers by `openai/gpt-oss-120b`, top 8, threshold 0.76.

| Metric | Result |
| --- | --- |
| Questions answered | 101 of 105 (4 skipped: unreadable document) |
| Refusal on unanswerable (`not_found`) | 24/25 (96%) |
| False refusals on answerable | 2/76 (3%) |
| Verified (at least one valid citation), of the answers given | 74/74 (100%) |
| Cites the evidence passage, of the answers given | 72/74 (97%) |
| All key figures in the answer, of the answers with figures | 31/39 (79%) |
| Median seconds per question, as measured (live calls only, locally) | 49.6 s (79 questions) |
| Median seconds without the eval's pacing waits (search + Groq) | 1.1 s (34 questions) |
| Median seconds in the Groq call | 1.0 s (34 questions) |
| Median seconds waiting for the eval's token pacing | 55.7 s (34 questions) |

| Automatic grader (gpt-oss-20b, refusals by rule) | Result |
| --- | --- |
| Correct | 94/101 (93%) |
| Partly | 1/101 (1%) |
| Wrong | 6/101 (6%) |
| Citations support the answer | 72/75 (96%) |

| Your grades | Result |
| --- | --- |
| Graded | 40 of 40 on the sheet |
| Correct | 36/40 (90%) |
| Correct or partly | 38/40 (95%) |
| Citation validity (supports the answer), answers with citations | 33/34 (97%) |
| Automatic grader agrees on correctness | 38/40 (95%) |
| Automatic grader agrees on citation support, answers with citations | 33/34 (97%) |
| Automatic grader agrees there is no citation to judge (refusals) | 6/6 (100%) |
