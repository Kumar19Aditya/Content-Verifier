# Contradiction report

Generated 2026-12-18 16:58 UTC. 63 verified facts extracted. 22 conflicts detected (11 by code comparison, 11 judged by `openai/gpt-oss-120b`). 51 LLM calls.

- **Planted contradictions found: 9/9** (recall 1.00)
- Missed: 0 
- Falsely flagged: 2 of 22 detected (precision 0.91)

## Planted contradictions

| ID | Metric | Planted values | Found | Detected as |
|---|---|---|---|---|
| C-DOC-1 | orr | 42.0% vs 44.0% | yes | Answer to EMA (2025-09-02) vs Answer to FDA (2025-08-14) (code, major); Answer to FDA (2025-08-14) vs Module 2.5 Clinical Overview v2, p. 1 (code, major); Draft v1 for FDA question vs Answer to EMA (2025-09-02) (code, major) |
| C-DOC-2 | dose_regimen | once daily vs twice daily | yes | Draft v1 for FDA question vs Module 2.5 Clinical Overview v2, p. 2 (llm, critical); Draft v1 for PMDA question vs Module 2.5 Clinical Overview v2, p. 2 (llm, critical) |
| C-DOC-3 | grade3_hepatotoxicity_rate | 6.1% vs 4.8% | yes | Answer to Health Canada (2025-11-05) vs Answer to FDA (2025-08-14) (code, major); Answer to Health Canada (2025-11-05) vs Summary of Clinical Safety v1, p. 1 (code, major); Answer to FDA (2025-08-14) vs Risk Management Plan v2, p. 1 (code, major) |
| C-DOC-4 | shelf_life | 24 months vs 36 months | yes | Answer to TGA (2026-01-12) vs Answer to EMA (2025-09-02) (llm, major); Answer to TGA (2026-01-12) vs Drug Substance Specification and Stability v1, p. 2 (llm, major); Answer to EMA (2025-09-02) vs Examplinib Prescribing Information v2, p. 1 (llm, major) |
| C-DOC-5 | batch_size | 100 kg vs 120 kg | yes | Draft v1 for EMA question vs Drug Substance Specification and Stability v1, p. 1 (llm, major) |
| C-CTRY-1 | orr | 42.0% vs 44.0% | yes | Answer to EMA (2025-09-02) vs Answer to FDA (2025-08-14) (code, major); Answer to FDA (2025-08-14) vs Module 2.5 Clinical Overview v2, p. 1 (code, major); Draft v1 for FDA question vs Answer to EMA (2025-09-02) (code, major) |
| C-CTRY-2 | grade3_hepatotoxicity_rate | 6.1% vs 4.8% | yes | Answer to Health Canada (2025-11-05) vs Answer to FDA (2025-08-14) (code, major); Answer to Health Canada (2025-11-05) vs Summary of Clinical Safety v1, p. 1 (code, major); Answer to FDA (2025-08-14) vs Risk Management Plan v2, p. 1 (code, major) |
| C-CTRY-3 | shelf_life | 24 months vs 36 months | yes | Answer to TGA (2026-01-12) vs Answer to EMA (2025-09-02) (llm, major); Answer to TGA (2026-01-12) vs Drug Substance Specification and Stability v1, p. 2 (llm, major); Answer to EMA (2025-09-02) vs Examplinib Prescribing Information v2, p. 1 (llm, major) |
| C-CTRY-4 | median_pfs | 9.2 months vs 9.6 months | yes | Answer to PMDA (2025-10-21) vs Module 2.5 Clinical Overview v2, p. 1 (code, major) |

## False alarms

- median_dor: Answer to FDA (2025-08-14) `11.1 months` vs Module 2.5 Clinical Overview v2, p. 1 `10.4 months` (llm): Statement A reports a median DoR of 11.1 months for examplinib, while Statement B reports 10.4 months for the same drug (EXM‑201) with no differing population or cutoff, indicating a contradictory efficacy result.
- pfs_hr: Draft v1 for PMDA question `0.45` vs Answer to FDA (2025-08-14) `0.48` (llm): Statement A reports a PFS hazard ratio of 0.45, while Statement B reports 0.48 for the same metric, indicating inconsistent efficacy results.

The planted non-conflict (MHRA 43.1% at a later data cutoff) was correctly not flagged.

