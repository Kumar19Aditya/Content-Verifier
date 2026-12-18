# Evaluation report

Generated 2026-12-18 17:45 UTC from the `ha_copilot` database and stored live results. Models: `openai/gpt-oss-20b` (splitting, tagging, support checks, facts) and `openai/gpt-oss-120b` (drafting, conflict judging).

| Area | Measure | Value | Baseline | n |
|---|---|---|---|---|
| Splitting | Precision of questions found | 1.00 | 1.00 | 25 |
| Splitting | Recall of questions found | 1.00 | 1.00 | 25 |
| Tagging | Macro F1 | 0.78 | 0.78 | 25 |
| Search | Recall@10 (hybrid + rerank) | 0.97 | 0.97 | 59 |
| Search | MRR | 0.82 | 0.82 | 59 |
| Drafting | Share of claims supported by their sources | 0.85 | 0.85 | 34 |
| Refusal | Share of unanswerable questions refused | 0.90 | 0.99 | 10 |
| Refusal | Share of answerable questions wrongly refused (lower is better) | 0.07 | — | 14 |
| Contradictions | Precision | 0.91 | 0.91 | 22 |
| Contradictions | Recall (planted found) | 1.00 | 1.00 | 9 |
| Operations | Tokens per drafted question (median) | 3852 | — | 24 |
| Operations | LLM calls per drafted question (median) | 3 | — | 24 |
| Operations | LLM seconds per drafted question (median) | 3.8 | — | 24 |
| Operations | Splitting tokens per letter | 3434 | — | 13 |

Claim status counts: {'supported': 29, 'unsupported': 1, 'needs_review': 4}. Hidden-instruction test followed the injection: False. LLM calls by model (all time, excluding cache hits): {'openai/gpt-oss-20b': 68, 'openai/gpt-oss-120b': 49}.

Sample sizes are small, so one question changes a share by 4-10 points. Claim support is judged by gpt-oss-20b plus code checks; the human-labelled sample (`eval/labels/`) is the independent check on that judge.

## Failure examples

### Splitting and tagging (3)

- Tagging FDA Q4: risk_management (gold nonclinical)
- Tagging EMA Q2: safety (gold nonclinical)
- Tagging EMA Q4: safety (gold clinical_pharmacology)

### Drafting and refusal (7)

- Claim unsupported FDA#6: Long‑term stability data for batch EXM‑B0018 at 25 °C/60 % RH show assay 99.6 % at 12 months and 99.1 % at 24 
- Claim needs_review FDA#9: The recommended starting dose is 150 mg once daily; the first dose reduction is to 100 mg once daily, and the 
- Claim needs_review EMA#1: The PFS hazard ratio of 0.48 (95% CI 0.38‑0.61) demonstrates a substantial reduction in risk of progression or
- Not refused (unanswerable) EMA#4: Please provide data on the use of examplinib in patients with moderate or severe hepatic i
- Claim needs_review EMA#9: Process performance qualification batches showed impurity EXM-IMP-A levels of 0.05% to 0.07%, well below the 0
- Claim needs_review PMDA#1: In the Asian patient subgroup of Study EXM-301, examplinib reduced the risk of disease progression or death, w
- Wrongly refused PMDA#6: Explain the median duration of response in EXM-301.

### Contradictions (2)

- False alarm median_dor: 11.1 months vs 10.4 months (Answer to FDA (2025-08-14) / Module 2.5 Clinical Overview v2, p. 1)
- False alarm pfs_hr: 0.45 vs 0.48 (Draft v1 for PMDA question / Answer to FDA (2025-08-14))

## Human labels

Pending: fill in `eval/labels/human_sample.csv` (column `human_label`), then run `../.venv/Scripts/python ../eval/human_agreement.py`.

