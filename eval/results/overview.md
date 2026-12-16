# Overview evaluation (2026-12-16)

Map parts of up to 3000 tokens, at most 4 map calls per document. Fact recall = known facts from eval/factsheets found in the Overview's facts, warnings or Acts. Quotes kept = evidence quotes that passed the check against their chunk.

| Run | Documents | Fact recall | Quotes kept | of which relabelled | Parts read | Sections detected | Overviews built | Groq calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `openai_gpt-oss-120b_map_only` | 21 | 84/113 (74%) | 511/525 (97%) | 15 | 28/45 | - | - | 28 |
| `openai_gpt-oss-20b_map_only` | 21 | 83/113 (73%) | 636/679 (94%) | 18 | 28/45 | - | - | 28 |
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
