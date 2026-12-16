# Compare: live check (Phase 4 done-when)

16 Dec 2026. `it_support_agreement_v1.pdf` (A) vs `it_support_agreement_v2.pdf` (B), model `openai/gpt-oss-120b`, **1 Groq call**, language en.

Alignment (code, no LLM): 13 parts: 4 same, 8 changed, 1 only in B, 0 only in A. All 9 changed parts compared; verified: true.

The fact sheet (eval/factsheets/legal_service_agreement_v2.yaml) lists 5 changes: fee, P1/P2 response times, termination notice 30 -> 60 days, liability cap, new data protection clause (clause 9). All 5 were found:

| Difference | Cites | Detail |
| --- | --- | --- |
| Draft version date | A1 (it_support_agreement_v1.pdf, p. 1), B1 (it_support_agreement_v2.pdf, p. 1) | A lists Draft version 1 dated 10th February, 2026 [A1]; B lists Draft version 2 dated 6th March, 2026 [B1]. |
| Monthly service fee | A4 (it_support_agreement_v1.pdf, p. 1), B4 (it_support_agreement_v2.pdf, p. 1) | A sets a fixed fee of ₹1,85,000 per month [A4]; B sets a fixed fee of ₹1,98,000 per month [B4]. |
| Service level response and resolution times | A5 (it_support_agreement_v1.pdf, p. 1), B5 (it_support_agreement_v2.pdf, p. 1) | A requires a P1 response within 1 hour and resolution within 6 hours, and P2 response within 4 hours [A5]; B requires a P1 response within 30 minutes and resolution within 4 hours, and P2 response within 2 hours [B5]. |
| Termination notice period | A8 (it_support_agreement_v1.pdf, p. 2), B8 (it_support_agreement_v2.pdf, p. 2) | A allows termination for convenience with 30 days' notice [A8]; B requires 60 days' notice [B8]. |
| Limitation of liability period | A10 (it_support_agreement_v1.pdf, p. 2), B11 (it_support_agreement_v2.pdf, p. 2) | A limits liability to fees paid in the preceding 6 months [A10]; B extends the limit to fees paid in the preceding 12 months and adds reference to breach of clause 9 [B11]. |
| Added Data Protection clause | B10 (it_support_agreement_v2.pdf, p. 2) | B includes a new clause on data protection obligations and breach notification [B10]; no comparable clause in A. |

The draft date difference is real (version 2 is a later draft) but not in the fact sheet. The data protection clause cites B only, as it should: A has no such clause.
