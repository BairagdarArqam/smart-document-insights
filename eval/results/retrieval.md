# Retrieval evaluation (2026-12-16)

Model `intfloat/multilingual-e5-small`, top 8, threshold 0.76, RRF k = 60. hit@8 = the evidence is in the top 8 chunks. Alone = the document is the only one in its workspace; library = all test documents in one workspace, nothing ticked. Vector = plain vector search; hybrid = vector + BM25 keyword search, merged with reciprocal rank fusion. Translation off (ENABLE_TRANSLATION=false): every question is searched as typed.

| Questions | n | alone vector | alone hybrid | library vector | library hybrid |
| --- | --- | --- | --- | --- | --- |
| en question, en document | 63 | 60/63 (95%) | 60/63 (95%) | 53/63 (84%) | 54/63 (86%) |
| en question, hi/mr document | 6 | 6/6 (100%) | 6/6 (100%) | 4/6 (67%) | 4/6 (67%) |
| hi/mr question, hi/mr document | 7 | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) | 7/7 (100%) |
| all answerable | 76 | 73/76 (96%) | 73/76 (96%) | 64/76 (84%) | 65/76 (86%) |

## What hybrid changed compared with vector

- alone: gained 2 (`biz_business_plan#1`, `arxiv_2309.15217v2_ragas#1`), lost 2 (`biz_business_plan#2`, `arxiv_2310.11511v1_self_rag#2`)
- library: gained 3 (`fin_q2_fy26#3`, `research_literature_review#2`, `arxiv_2309.15217v2_ragas#1`), lost 2 (`biz_business_plan#2`, `arxiv_2310.11511v1_self_rag#2`)

## Threshold (best vector similarity in the hybrid top 8)

| threshold | answerable kept (alone) | unanswerable stopped (alone) | answerable kept (library) | unanswerable stopped (library) |
| --- | --- | --- | --- | --- |
| 0.74 | 76/76 | 0/25 | 76/76 | 0/25 |
| 0.75 | 76/76 | 0/25 | 76/76 | 0/25 |
| 0.76 (current) | 76/76 | 0/25 | 76/76 | 0/25 |
| 0.77 | 76/76 | 0/25 | 76/76 | 0/25 |
| 0.78 | 76/76 | 1/25 | 76/76 | 1/25 |
| 0.79 | 74/76 | 1/25 | 76/76 | 1/25 |
| 0.80 | 71/76 | 4/25 | 76/76 | 1/25 |
| 0.81 | 70/76 | 6/25 | 75/76 | 2/25 |
| 0.82 | 64/76 | 11/25 | 72/76 | 3/25 |
| 0.83 | 55/76 | 13/25 | 66/76 | 6/25 |
| 0.84 | 46/76 | 16/25 | 54/76 | 10/25 |
| 0.85 | 37/76 | 21/25 | 43/76 | 14/25 |
| 0.86 | 24/76 | 23/25 | 29/76 | 17/25 |

## Answerable questions that miss the top 8 (hybrid)

- `biz_business_plan#1` (library): vector-search rank 248
- `biz_business_plan#2` (alone): vector-search rank 6
- `biz_business_plan#2` (library): vector-search rank 6
- `biz_vendor_proposal#2` (library): vector-search rank 246
- `fin_q2_fy26#1` (library): vector-search rank 49
- `fin_q3_fy26#1` (library): vector-search rank 19
- `fin_q3_fy26#2` (library): vector-search rank 10
- `legal_divorce_mr#6` (library): vector-search rank 224
- `legal_nda_mutual#2` (library): vector-search rank 27
- `legal_rent_agreement_hi#5` (library): vector-search rank 11
- `arxiv_2310.11511v1_self_rag#2` (alone): vector-search rank 7
- `arxiv_2310.11511v1_self_rag#2` (library): vector-search rank 7
- `arxiv_2310.11511v1_self_rag#3` (alone): vector-search rank 26
- `arxiv_2310.11511v1_self_rag#3` (library): vector-search rank 28
