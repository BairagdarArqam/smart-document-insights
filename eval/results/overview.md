# Overview evaluation (2026-12-17)

Map parts of up to 3000 tokens, at most 4 map calls per document. Fact recall = known facts from eval/factsheets found in the Overview's facts, warnings or Acts. Quotes kept = evidence quotes that passed the check against their chunk.

| Run | Documents | Fact recall | Quotes kept | of which relabelled | Parts read | Sections detected | Overviews built | Groq calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `openai_gpt-oss-120b_map_only` | 21 | 84/113 (74%) | 511/525 (97%) | 15 | 28/45 | - | - | 28 |
| `openai_gpt-oss-20b_map_only` | 21 | 83/113 (73%) | 636/679 (94%) | 18 | 28/45 | - | - | 28 |
| `openai_gpt-oss-20b_map_only_financial_focus` | 6 | 26/31 (84%) | 127/135 (94%) | 0 | 9/26 | - | - | 9 |
| `openai_gpt-oss-20b_map_only_financial_pack` | 6 | 23/31 (74%) | 164/171 (96%) | 3 | 9/26 | - | - | 9 |
| `openai_gpt-oss-20b_map_only_old_chunks` | 21 | 84/113 (74%) | 633/661 (96%) | 166 | 28/47 | - | - | 28 |

## `openai_gpt-oss-120b_map_only`: missed facts

- board_minutes_suryoday_textiles.pdf: absent
- business_plan_chaiwala_cloud_kitchen.pdf: survey, kulhad_cost, combo
- market_research_ev_two_wheelers.pdf: sample, solapur_heat
- vendor_proposal_solar_rooftop.pdf: modules
- office_relocation_notice.docx: route2
- vindhya_agro_annual_report_fy26.pdf: gst_demand, ratlam
- loan_sanction_letter_shree_ganesh.pdf: rate, repayment, collateral, validity
- vindhya_agro_q1_fy26_results.pdf: dewas_line
- vindhya_agro_q2_fy26_results.pdf: mustard, depot
- vindhya_agro_q3_fy26_results.pdf: gift_packs
- paraspar_sammati_ghatasphot_karar.pdf: custody, visits
- employment_agreement_tarangini.pdf: ctc, wfh
- leave_and_licence_kothrud.pdf: deposit_refund
- mutual_nda_kestrel_orbitline.pdf: oral
- kirayanama_bhopal_hi.pdf: increase
- it_support_agreement_v2.pdf: p1
- literature_review_groundwater.pdf: joshi, pumping
- paper_crop_disease_two_column.pdf: ablation

## `openai_gpt-oss-20b_map_only`: missed facts

- board_minutes_suryoday_textiles.pdf: absent
- business_plan_chaiwala_cloud_kitchen.pdf: survey, cac, combo
- market_research_ev_two_wheelers.pdf: warranty, sample, nashik, solapur_heat
- vindhya_agro_annual_report_fy26.pdf: gst_demand, ratlam
- loan_sanction_letter_shree_ganesh.pdf: repayment
- vindhya_agro_q1_fy26_results.pdf: dewas_line
- vindhya_agro_q2_fy26_results.pdf: mustard, depot
- vindhya_agro_q3_fy26_results.pdf: gift_packs, akola
- vindhya_agro_q4_fy26_results.pdf: dividend
- paraspar_sammati_ghatasphot_karar.pdf: alimony, custody, visits, child_support, law
- mutual_nda_kestrel_orbitline.pdf: oral
- kirayanama_bhopal_hi.pdf: increase
- it_support_agreement_v2.pdf: p1
- literature_review_groundwater.pdf: time_split, studies, pumping
- paper_crop_disease_two_column.pdf: quantised, ablation

## `openai_gpt-oss-20b_map_only_financial_focus`: missed facts

- vindhya_agro_annual_report_fy26.pdf: gst_demand, ratlam
- vindhya_agro_q1_fy26_results.pdf: dewas_cost
- vindhya_agro_q2_fy26_results.pdf: mustard
- vindhya_agro_q3_fy26_results.pdf: gift_packs

## `openai_gpt-oss-20b_map_only_financial_pack`: missed facts

- vindhya_agro_annual_report_fy26.pdf: gst_demand, ratlam
- loan_sanction_letter_shree_ganesh.pdf: collateral
- vindhya_agro_q2_fy26_results.pdf: ebitda, mustard
- vindhya_agro_q3_fy26_results.pdf: gift_packs
- vindhya_agro_q4_fy26_results.pdf: ebitda, full_year

## `openai_gpt-oss-20b_map_only_old_chunks`: missed facts

- board_minutes_suryoday_textiles.pdf: absent
- business_plan_chaiwala_cloud_kitchen.pdf: survey, kulhad_cost, combo
- vendor_proposal_solar_rooftop.pdf: modules
- office_relocation_notice.txt: last_day, cards
- vindhya_agro_annual_report_fy26.pdf: gst_demand, ratlam
- vindhya_agro_q1_fy26_results.pdf: ebitda, dewas_line
- vindhya_agro_q2_fy26_results.pdf: mustard, depot
- vindhya_agro_q3_fy26_results.pdf: ebitda, gift_packs, akola
- vindhya_agro_q4_fy26_results.pdf: full_year
- paraspar_sammati_ghatasphot_karar.pdf: alimony, custody, visits, marriage
- mutual_nda_kestrel_orbitline.pdf: oral, non_solicit
- kirayanama_bhopal_hi.pdf: increase
- it_support_agreement_v1.pdf: p1
- literature_review_groundwater.pdf: joshi, pumping
- paper_crop_disease_two_column.pdf: quantised, ablation

## Notes

### Choosing the map model (17 Dec 2026)

The Overview reads a document in parts ("map", up to 4 LLM calls) and then writes the
summary from what the parts found ("reduce", 1 call). `MAP_MODEL` is the model for the
map step. Both candidates ran map-only on the same 21 documents, with the same chunks, the
same section packs and the same quote check:

| Section | Docs | gpt-oss-20b facts | gpt-oss-120b facts | 20b quotes kept | 120b quotes kept |
| --- | --- | --- | --- | --- | --- |
| business | 4 | 16/24 (67%) | 17/24 (71%) | 96% | 100% |
| financial | 6 | 22/31 (71%) | 21/31 (68%) | 92% | 92% |
| general | 2 | 8/8 (100%) | 7/8 (88%) | 100% | 100% |
| legal | 7 | 32/40 (80%) | 32/40 (80%) | 95% | 99% |
| research | 2 | 5/10 (50%) | 7/10 (70%) | 79% | 100% |
| **all** | 21 | **83/113 (73%)** | **84/113 (74%)** | **94%** | **97%** |

**Decision: `MAP_MODEL = openai/gpt-oss-20b`; `openai/gpt-oss-120b` stays the main model**
(reduce, Ask, Reports, Compare).

- **Quality is the same.** One fact apart out of 113. The models differ on 11 documents,
  in both directions, by a fact or two each, which is noise at this size. 20b gets more
  quotes wrong (94% kept vs 97%), but a wrong quote never reaches the user: the quote
  check drops it.
- **Quota decides it.** Groq's free tier limits each model separately: 100 requests and
  200,000 tokens a day. With 120b mapping, one new Overview costs 120b up to 5 requests
  and 15–25k tokens, so about 10 Overviews a day would use up the main model, with
  nothing left for Ask. With 20b mapping, an Overview costs 120b one request (the reduce),
  and the map calls come out of 20b's own quota.
- **Trade-off:** 20b found fewer facts in the two research documents (5/10 vs 7/10).

**The bigger model is not safer at copying numbers.** On the loan sanction letter, 120b
found only 2 of 6 facts because it changed numbers while quoting. The quote check compares
every quote with the passage it cites, found each one missing, and dropped it, so none of
these wrong figures reached the Overview:

| 120b's quote | The document says |
| --- | --- |
| "…MCLR plus 1.75%, which is presently **10.10%** per annum" | presently **10.40%** per annum |
| "…valued at **₹1,12,00,000** by the Bank's approved valuer" | valued at **₹1,62,00,000** |
| "This sanction is valid for **0** (ninety) days" | valid for **90** (ninety) days |
| "a prepayment charge of **0%** of the amount prepaid" | a prepayment charge of **2%** |
| "Overdue amounts will attract penal charges of **0%** per annum" | penal charges of **2%** per annum |
| "\| Term loan \| **85.5** \| Purchase of a 5-ply corrugation line…" | Term loan **85.00** |

This is why every fact and warning in the Overview must quote its source, and why the
server checks the quote instead of trusting the model (the map step's "check" in
docs/PLAN.md; `app/services/quotes.py`).

### The completed financial pack (17 Dec 2026)

The financial pack gained the fact kinds dividend, operations, cost, debt and liability,
a wider list of red flags and more red-flag keywords. Measured with gpt-oss-20b, map only,
on the 6 financial documents (`openai_gpt-oss-20b_map_only_financial_pack` above), against
the same model with the old pack (`openai_gpt-oss-20b_map_only`):

| Document | Facts, old pack | Facts, new pack | Gained | Lost |
| --- | --- | --- | --- | --- |
| Annual report FY26 | 2/4 | 2/4 | - | - |
| Loan sanction letter | 5/6 | 5/6 | repayment | collateral |
| Q1 FY26 results | 4/5 | 5/5 | dewas_line | - |
| Q2 FY26 results | 4/6 | 4/6 | depot | ebitda |
| Q3 FY26 results | 3/5 | 4/5 | akola | - |
| Q4 FY26 results | 4/5 | 3/5 | dividend | ebitda, full_year |
| **all** | **22/31 (71%)** | **23/31 (74%)** | 5 | 4 |

Quotes kept rose from 92% to 96%.

- **What the pack was for worked.** The 5 facts it gained are exactly the kinds it added:
  a production line, a depot closure, a site purchase, a dividend and a repayment
  schedule.
- **The net gain is 1 fact, not 5.** Some headline figures were lost (EBITDA in Q2 and
  Q4, the full-year totals in Q4). It was not the 15-facts-per-part limit: the replies
  listed "metric" facts first and often had more than 15. The model filed every line of
  the results table (finance costs, depreciation, tax) as a "metric" and left EBITDA out.
  The next note fixes this.
- **The annual report is a coverage limit, not a pack problem.** Its GST demand is on
  pp. 75–85 on purpose, and the Overview reads 4 of its 21 parts (pp. 1–5, 29–39, 43–49),
  the same parts with either pack. The demand stays findable through Ask (retrieval
  finds p. 76).
- **The size is small.** 31 facts, one run: a 1-fact change is within noise.

### Naming the headline figures (17 Dec 2026)

The financial focus now names the headline figures (revenue, EBITDA and its margin, net
profit, EPS, "not every line of a results table") and, for a loan, the security with its
value. Same model and documents (`openai_gpt-oss-20b_map_only_financial_focus` above),
against the completed pack:

| Document | Facts, pack | Facts, named figures | Gained | Lost |
| --- | --- | --- | --- | --- |
| Annual report FY26 | 2/4 | 2/4 | - | - |
| Loan sanction letter | 5/6 | 6/6 | collateral | - |
| Q1 FY26 results | 5/5 | 4/5 | - | dewas_cost |
| Q2 FY26 results | 4/6 | 5/6 | ebitda | - |
| Q3 FY26 results | 4/5 | 4/5 | - | - |
| Q4 FY26 results | 3/5 | 5/5 | ebitda, full_year | - |
| **all** | **23/31 (74%)** | **26/31 (84%)** | 4 | 1 |

Quotes kept: 94% (127/135) vs 96% (164/171). The replies are shorter (16 facts kept per
quarterly report instead of 14 to 22), because the cost lines no longer count as headline
figures.

- **The fix hit what it aimed at.** The 4 facts gained are exactly the 3 headline figures
  and the collateral value that were missing.
- **One loss:** Q1's line cost (₹38.60 crore, capitalised on 14 April 2025) was dropped,
  while the line's utilisation is still found.
- **Still one run on 31 facts**, so treat +3 as a direction, not a precise size. The
  annual report's GST demand is still the coverage limit described above.
