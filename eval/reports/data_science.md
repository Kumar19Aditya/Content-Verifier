# Data science report

Generated 2026-12-18 17:32 UTC. Random seed 7. Topics: efficacy, safety, clinical_pharmacology, quality, nonclinical, labeling, risk_management, facilities_gmp, administrative.

## 1. Common themes in real FDA complete response letters

**Data:** 155 questions extracted from 10 public FDA letters (Phase 5). **Method:** TF-IDF (1-2 grams, English stop words, min_df 2) and k-means; k chosen from 3-8 by silhouette score (cosine).

Silhouette by k: 3: 0.119, 4: 0.152, 5: 0.195, 6: 0.228, 7: 0.257, 8: 0.305. Chosen k = 8. The score was still rising at k = 8, the top of the range tried; scores this low mean the clusters overlap, so treat themes as rough groupings rather than a fixed taxonomy.

| Theme (top terms) | Questions | Letters | Most common topic tag | Example |
|---|---|---|---|---|
| letter, deficiencies, resubmission, proprietary, proposed proprietary, deficiencies identified | 25 | 10 | labeling | Please resubmit labeling when you respond to this Complete Response letter.... |
| safety, 21, 21 cfr, cfr, cfr 314, 314 | 44 | 10 | safety | Prior to resubmitting the labeling, use the SRPI checklist to correct any formatting errors to ensure conforma... |
| data, new, adverse, adverse events, events, original | 28 | 7 | safety | When assembling the sections describing discontinuations due to adverse events, serious adverse events, and co... |
| meeting, request, request meeting, teleconference discuss, teleconference, discuss | 12 | 8 | administrative | You may request a meeting or teleconference with us to discuss what steps you need to take before the applicat... |
| narrative summaries, summaries, narrative, trial, adverse, did complete | 8 | 8 | safety | Provide case report forms and narrative summaries for each subject who died during a Clinical trial or who did... |
| labeling, submitted, foreign labeling, approved foreign, labeling previously, translations current | 15 | 9 | labeling | When you respond to this Complete Response letter, please resubmit carton and container labeling that is ident... |
| response, fda, 483, facility, complete response, complete | 12 | 6 | facilities_gmp | The facility should provide satisfactory responses to these deficiencies to our office indicated on the FDA Fo... |
| time, exposure information, information clinical, exposure, updated exposure, subjects | 11 | 9 | safety | Provide updated exposure information for the clinical studies/trials (e.g., number of subjects, person time).... |

Topic tags across all 155 FDA questions: safety 69, administrative 38, labeling 35, facilities_gmp 13.

## 2. Topic classifier: TF-IDF + logistic regression vs gpt-oss-20b

**Data:** 55 labelled questions: 25 from the 3 synthetic letters and 30 synthetic past questions. Label counts: efficacy 14, quality 12, safety 11, clinical_pharmacology 10, labeling 3, risk_management 3, nonclinical 2.

**Method:** the classical model is evaluated with leave-one-out cross-validation (each question predicted by a model trained on the other 54). The LLM is zero-shot with a fixed prompt (`classify_topics@v1`, reasoning low) on all 55. Macro F1 is averaged over the 7 topics present.

| Model | Accuracy | Macro F1 |
|---|---|---|
| TF-IDF + logistic regression (leave-one-out) | 0.85 | 0.76 |
| gpt-oss-20b (zero-shot, same 55 questions) | 0.98 | 0.97 |
| Baseline: always the most common topic | 0.25 | 0.06 |

Per-topic F1:

| Topic | n | LR F1 | LLM F1 |
|---|---|---|---|
| clinical_pharmacology | 10 | 0.82 | 1.00 |
| efficacy | 14 | 0.92 | 1.00 |
| labeling | 3 | 1.00 | 0.86 |
| nonclinical | 2 | 0.00 | 1.00 |
| quality | 12 | 0.85 | 1.00 |
| risk_management | 3 | 0.86 | 1.00 |
| safety | 11 | 0.86 | 0.95 |

LLM errors: PA-026 (gold safety, predicted labeling).

**Observation.** The dedicated classification prompt did better than the topic tags the model produced while splitting letters (22/25 correct on the letter questions, Phase 5), where tagging is a side task of extraction.

**Limitations.** 55 questions is very small; several topics have 1-4 examples (nonclinical, risk management), so per-topic F1 swings with a single error. All labels were written by the same person who wrote the questions, and the synthetic questions share vocabulary with their labels, which flatters the TF-IDF model. No FDA questions have gold labels, so neither model is measured on real letters. Leave-one-out gives an almost unbiased but high-variance estimate. The classical model costs nothing per question; the LLM uses the Groq quota.

## 3. Why there is no delay-prediction model

Predicting whether a response will be late needs real history, and the app has none: every letter, deadline, and timestamp here is synthetic or was produced minutes apart by test runs. A model trained on it would learn the test script, not how teams work, and any accuracy figure would be meaningless.

It would need, for a few hundred past letters at least: the received and due dates, when each question was assigned, drafted, reviewed, and approved (the audit trail collects exactly this going forward), the expert and their workload at the time, question topic and length, the number of review rounds and rejections, whether new data had to be generated, and the actual submission date. Until then, the dashboard shows the observed time in each stage and upcoming deadlines, which are facts rather than predictions.

