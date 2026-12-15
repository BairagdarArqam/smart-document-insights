# Overview evaluation (2026-12-15)

Map parts of up to 3000 tokens, at most 4 map calls per document. Fact recall = known facts from eval/factsheets found in the Overview's facts, warnings or Acts. Quotes kept = evidence quotes that passed the check against their chunk.

| Run | Documents | Fact recall | Quotes kept | of which relabelled | Parts read | Sections detected | Overviews built | Groq calls |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `openai_gpt-oss-20b_map_only` (incomplete) | 17 | 67/91 (74%) | 523/564 (93%) | 136 | 24/43 | - | - | 24 |

## `openai_gpt-oss-20b_map_only`: missed facts

- board_minutes_suryoday_textiles.pdf: absent
- business_plan_chaiwala_cloud_kitchen.pdf: survey, kulhad_cost, combo
- market_research_ev_two_wheelers.pdf: warranty
- vendor_proposal_solar_rooftop.pdf: modules, payback
- office_relocation_notice.txt: last_day, cards
- vindhya_agro_annual_report_fy26.pdf: gst_demand, ratlam
- vindhya_agro_q1_fy26_results.pdf: ebitda, dewas_line
- vindhya_agro_q2_fy26_results.pdf: mustard, depot
- vindhya_agro_q3_fy26_results.pdf: ebitda, gift_packs, akola
- vindhya_agro_q4_fy26_results.pdf: full_year
- paraspar_sammati_ghatasphot_karar.pdf: court, alimony, custody, visits
- mutual_nda_kestrel_orbitline.pdf: oral
