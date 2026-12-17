# Chunking: headings kept before and after cutting at every heading (2026-12-17)

A heading is *kept* when it heads a chunk of its own. A heading that sits inside another
heading's chunk is invisible to the Overview's section ranking (a section = a run of
chunks under one heading). Headings found = `chunk.document_headings` (the current
detection) on the same extracted pages; before = the chunker of `deb4491^`
(`app/services/chunk.py`, splitting the whole text with `RecursiveCharacterTextSplitter`);
after = the current chunker (cut at every heading first, then split each block).
Offline: no LLM and no embedding model.

| Document | Headings found | Kept before | Kept after |
| --- | --- | --- | --- |
| arxiv_2309.15217v2_ragas.pdf | 18 | 17 | 17 |
| arxiv_2310.11511v1_self_rag.pdf | 31 | 24 | 31 |
| board_minutes_suryoday_textiles.pdf | 9 | 4 | 9 |
| business_plan_chaiwala_cloud_kitchen.pdf | 31 | 24 | 31 |
| employment_agreement_tarangini.pdf | 14 | 7 | 14 |
| it_support_agreement_v1.pdf | 12 | 5 | 12 |
| it_support_agreement_v2.pdf | 13 | 6 | 13 |
| kirayanama_bhopal_hi.pdf | 13 | 4 | 13 |
| leave_and_licence_kothrud.pdf | 19 | 7 | 19 |
| literature_review_groundwater.pdf | 9 | 5 | 9 |
| loan_sanction_letter_shree_ganesh.pdf | 10 | 4 | 10 |
| market_research_ev_two_wheelers.pdf | 25 | 20 | 25 |
| mutual_nda_kestrel_orbitline.pdf | 15 | 7 | 15 |
| office_relocation_notice.docx | 4 | 2 | 4 |
| office_relocation_notice.txt | 1 | 1 | 1 |
| paper_crop_disease_two_column.pdf | 9 | 5 | 9 |
| paraspar_sammati_ghatasphot_karar.pdf | 4 | 3 | 4 |
| vendor_proposal_solar_rooftop.pdf | 8 | 4 | 8 |
| vindhya_agro_annual_report_fy26.pdf | 196 | 130 | 196 |
| vindhya_agro_q1_fy26_results.pdf | 6 | 4 | 6 |
| vindhya_agro_q2_fy26_results.pdf | 6 | 4 | 6 |
| vindhya_agro_q3_fy26_results.pdf | 6 | 4 | 6 |
| vindhya_agro_q4_fy26_results.pdf | 6 | 4 | 6 |
| **all** | **465** | **295 (63%)** | **464 (99%)** |

The one heading still not kept is in the RAGAS paper (17/18).
