# Search evaluation

Generated 2026-12-17 17:46 UTC. 59 labelled questions (15 answerable letter questions, 30 past questions, 14 extra). A hit is a passage from the labelled current document that contains the labelled phrase. Models: dense `BAAI/bge-small-en-v1.5`, sparse `Qdrant/bm25`, reranker `Xenova/ms-marco-MiniLM-L-12-v2`. 30 candidates per retriever, RRF k=60.

| Method | Recall@10 | MRR@10 | Median latency |
|---|---|---|---|
| Dense only | 0.949 | 0.657 | 17 ms |
| BM25 only | 1.000 | 0.742 | 16 ms |
| Hybrid (RRF) | 1.000 | 0.726 | 24 ms |
| Hybrid + rerank | 0.966 | 0.823 | 1750 ms |

Sample size is small (n = 59) and the dossier has only 45 current passages, so recall@10 is close to its ceiling for every method and differences of one or two questions (about 0.02-0.03) are within noise. MRR shows the clearer effect: reranking puts the right passage first more often.

**Misses, Dense only** (3):

- past:PA-004: Explain the progression-free survival result of the pivotal study.
- past:PA-006: Summarise the hepatic safety of examplinib.
- past:PA-023: Describe the duration of response.

**Misses, Hybrid + rerank** (2):

- past:PA-004: Explain the progression-free survival result of the pivotal study.
- past:PA-023: Describe the duration of response.

## Weak-evidence threshold

Best reranker score of the top passage for the 15 answerable and 10 unanswerable letter questions:

- answerable: min 0.36, median 5.61, max 7.85
- unanswerable: min -10.96, median -6.00, max 7.38

Configured threshold `EVIDENCE_MIN_SCORE` = **0.00**: 7/10 unanswerable and 0/15 answerable questions in code. It is set below the lowest answerable score (a margin against wrongly refusing). For comparison, the threshold with the best balanced accuracy on these 25 questions is **0.44**(balanced accuracy 0.87). It is a first filter only: the drafting model must also return `insufficient_evidence` when passages do not answer the question, and Phase 11 measures the combined refusal rate.

| Regulator | # | Answerable | Best score | Question |
|---|---|---|---|---|
| EMA | 2 | no | -10.96 | The applicant should provide results of the carcinogenicity studies or a justifi |
| PMDA | 5 | no | -10.16 | Describe the plan for a post-marketing all-case surveillance in Japan. |
| EMA | 8 | no | -7.56 | Please provide the photostability study of the drug product according to ICH Q1B |
| FDA | 8 | no | -6.31 | Provide the extractables and leachables study for the bottle and closure system. |
| EMA | 5 | no | -6.30 | Please present the results of the drug interaction study with warfarin. |
| FDA | 7 | no | -5.69 | Provide the elemental impurities risk assessment according to ICH Q3D for the dr |
| FDA | 3 | no | -5.02 | Submit the final report of the thorough QT study, including the concentration-QT |
| EMA | 1 | yes | 0.36 | The applicant should justify the clinical relevance of the progression-free surv |
| FDA | 4 | no | 0.44 | Provide the human abuse potential assessment for examplinib. |
| EMA | 9 | yes | 1.41 | Please justify the specification limit for impurity EXM-IMP-A. |
| PMDA | 2 | no | 1.58 | Present the pharmacokinetics of examplinib in Japanese healthy volunteers. |
| FDA | 6 | yes | 3.58 | Provide the long-term stability data supporting the proposed tablet shelf life,  |
| PMDA | 7 | yes | 3.75 | Provide the polymorphic form of the drug substance and how it is controlled. |
| EMA | 3 | yes | 3.95 | Please discuss the risk of interstitial lung disease, including its incidence, f |
| PMDA | 3 | yes | 4.84 | Explain whether food affects the exposure of examplinib and how it should be tak |
| PMDA | 1 | yes | 5.20 | Explain the efficacy of examplinib in Asian patients in Study EXM-301, including |
| FDA | 5 | yes | 5.61 | Describe the effect of strong CYP3A4 inhibitors and inducers on examplinib expos |
| PMDA | 6 | yes | 5.78 | Explain the median duration of response in EXM-301. |
| FDA | 9 | yes | 6.02 | Confirm the recommended dosage and the dose reduction levels for adverse reactio |
| EMA | 7 | yes | 6.29 | Please state the commercial batch size of the drug substance and provide the pro |
| PMDA | 4 | yes | 6.56 | Provide the incidence of adverse events leading to permanent discontinuation and |
| FDA | 1 | yes | 7.28 | Provide the confirmed objective response rate by blinded independent central rev |
| FDA | 2 | yes | 7.31 | Clarify the incidence of Grade 3 or higher hepatotoxicity in the EXM-301 safety  |
| EMA | 4 | no | 7.38 | Please provide data on the use of examplinib in patients with moderate or severe |
| EMA | 6 | yes | 7.85 | Please describe the additional pharmacovigilance activities planned in the Risk  |
