# Retrieval evaluation (2026-12-15)

Model `intfloat/multilingual-e5-small`, top 8, threshold 0.76. hit@8 = the evidence is in the top 8 chunks. Translation off (ENABLE_TRANSLATION=false): every question is searched as typed.

| Questions | n | alone before | library before |
| --- | --- | --- | --- |
| cross-language (en question, hi/mr doc) | 6 | 6/6 (100%) | 3/6 (50%) |
| same language, en | 63 | 60/63 (95%) | 45/63 (71%) |
| same language, hi/mr | 7 | 7/7 (100%) | 7/7 (100%) |
| all answerable | 76 | 73/76 (96%) | 55/76 (72%) |

## Threshold (best similarity of the top 8, before numbers)

| threshold | answerable kept (alone) | unanswerable stopped (alone) | answerable kept (library) | unanswerable stopped (library) |
| --- | --- | --- | --- | --- |
| 0.74 | 76/76 | 0/25 | 76/76 | 0/25 |
| 0.75 | 76/76 | 0/25 | 76/76 | 0/25 |
| 0.76 (current) | 76/76 | 1/25 | 76/76 | 0/25 |
| 0.77 | 76/76 | 1/25 | 76/76 | 0/25 |
| 0.78 | 72/76 | 2/25 | 76/76 | 1/25 |
| 0.79 | 70/76 | 3/25 | 75/76 | 1/25 |
| 0.80 | 64/76 | 5/25 | 74/76 | 1/25 |
| 0.81 | 58/76 | 6/25 | 70/76 | 4/25 |
| 0.82 | 55/76 | 7/25 | 65/76 | 5/25 |
| 0.83 | 45/76 | 11/25 | 57/76 | 9/25 |
| 0.84 | 37/76 | 15/25 | 47/76 | 12/25 |
| 0.85 | 26/76 | 21/25 | 31/76 | 17/25 |
| 0.86 | 19/76 | 24/25 | 21/76 | 20/25 |

## Answerable questions that miss the top 8

- `biz_board_minutes#3` (library): plain-search rank 48
- `biz_business_plan#1` (alone): plain-search rank 26
- `biz_business_plan#1` (library): plain-search rank None
- `biz_vendor_proposal#1` (library): plain-search rank 163
- `biz_vendor_proposal#2` (library): plain-search rank 185
- `biz_vendor_proposal#3` (library): plain-search rank 34
- `edge_txt_notice#1` (library): plain-search rank 22
- `fin_q1_fy26#1` (library): plain-search rank 14
- `fin_q2_fy26#1` (library): plain-search rank 67
- `fin_q2_fy26#3` (library): plain-search rank 16
- `fin_q3_fy26#1` (library): plain-search rank 46
- `fin_q4_fy26#2` (library): plain-search rank 10
- `legal_divorce_mr#6` (library): plain-search rank 175
- `legal_rent_agreement_hi#5` (library): plain-search rank 25
- `legal_rent_agreement_hi#7` (library): plain-search rank 20
- `legal_service_agreement_v1#3` (library): plain-search rank 46
- `legal_service_agreement_v2#3` (library): plain-search rank 78
- `research_literature_review#2` (library): plain-search rank 114
- `research_literature_review#3` (library): plain-search rank 78
- `research_paper_two_column#3` (library): plain-search rank 9
- `arxiv_2309.15217v2_ragas#1` (alone): plain-search rank 26
- `arxiv_2309.15217v2_ragas#1` (library): plain-search rank 101
- `arxiv_2310.11511v1_self_rag#3` (alone): plain-search rank 39
- `arxiv_2310.11511v1_self_rag#3` (library): plain-search rank 44
