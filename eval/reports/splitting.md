# Letter splitting report

Generated 2026-12-17 17:22 UTC from the `ha_copilot` database. Model: `openai/gpt-oss-20b` (reasoning low).

## Synthetic letters (answer key)

| Letter | Key | Found | Matched | Missed | Extra | Topic correct | Exact text |
|---|---|---|---|---|---|---|---|
| FDA | 9 | 9 | 9 | 0 | 0 | 8/9 | 9/9 |
| EMA | 9 | 9 | 9 | 0 | 0 | 7/9 | 9/9 |
| PMDA | 7 | 7 | 7 | 0 | 0 | 7/7 | 7/7 |

**Question precision 1.00, recall 1.00** (n = 25 key questions). **Topic macro F1 0.78** over 25 matched questions. Topic accuracy 22/25.

### Mistakes on the synthetic letters

- **Topic** (FDA Q4): expected `nonclinical`, got `risk_management`
- **Topic** (EMA Q2): expected `nonclinical`, got `safety`
- **Topic** (EMA Q4): expected `clinical_pharmacology`, got `safety`

## Real FDA complete response letters (no answer key)

| Letter | Pages | Sections | Questions | Exact | Corrected | Not found | Duplicates merged | Topics |
|---|---|---|---|---|---|---|---|---|
| BLA 761308 | 4 | 2 | 19 | 19 | 0 | 0 | 1 | safety 13, labeling 3, administrative 3 |
| BLA 761494 | 5 | 1 | 21 | 21 | 0 | 0 | 0 | labeling 8, safety 8, administrative 3 |
| NDA 210168 | 3 | 1 | 8 | 8 | 0 | 0 | 0 | administrative 8 |
| NDA 216195 | 6 | 1 | 15 | 15 | 0 | 0 | 0 | labeling 6, administrative 6, facilities_gmp 2 |
| NDA 216586 | 4 | 2 | 17 | 17 | 0 | 0 | 4 | safety 9, administrative 4, facilities_gmp 3 |
| NDA 218705 | 5 | 2 | 17 | 12 | 4 | 1 | 2 | safety 11, labeling 3, facilities_gmp 2 |
| NDA 219107 | 8 | 2 | 11 | 11 | 0 | 0 | 5 | safety 9, administrative 1, labeling 1 |
| NDA 220045 | 6 | 2 | 22 | 22 | 0 | 0 | 3 | labeling 9, safety 8, administrative 3 |
| NDA 220381/Original 2 | 4 | 2 | 16 | 16 | 0 | 0 | 0 | safety 8, administrative 6, labeling 2 |
| NDA 220668 | 4 | 1 | 9 | 9 | 0 | 0 | 0 | administrative 3, facilities_gmp 2, labeling 2 |

### Questions whose text was not found verbatim

- FDA Complete Response Letter NDA 218705 p.3 [not_found, similarity 0.875]: Please resubmit the proposed proprietary name when you respond to all of the application deficiencies that have been identified in this letter.
- FDA Complete Response Letter NDA 218705 p.3 [corrected, similarity 0.994]: Describe in deta il any significant changes or findings in the safety profile.
- FDA Complete Response Letter NDA 218705 p.3 [corrected, similarity 0.997]: When assembling the sections describing discontinuations due to adverse events, serious adverse events, and common adverse events, incorporate new safety data as follows: « Present new indication usi safety data from the
- FDA Complete Response Letter NDA 218705 p.3 [corrected, similarity 0.997]: Include tables that compare frequencies of adverse events in the original application wi ith the retabulated frequencies described in the bullet above.
- FDA Complete Response Letter NDA 218705 p.3 [corrected, similarity 0.997]: Present a retabu' lation of the reasons for premature trial discontinuation by incorporating the drop-outs from the newly completed trials. Describe any new trends or pattern: is identified.

### Examples of extracted questions

- FDA Complete Response Letter BLA 761308 p.1 `safety`: Because the safety and effectiveness of SHR-1210 has only been established in combination with rivoceranib, we will not approve SHR-1210 until a regulatory approval action is issued for rivoceranib.
- FDA Complete Response Letter BLA 761494 p.1 `facilities_gmp`: The facility should provide satisfactory responses to these deficiencies to the FDA office indicated on FDA 483 prior to your complete response to your application.
- FDA Complete Response Letter NDA 210168 p.2 `administrative`: Within one year after the date of this letter, you are required to resubmit or take other actions available under 21 CFR 314.110.
- FDA Complete Response Letter NDA 216195 p.2 `facilities_gmp`: The facility should provide satisfactory responses to these deficiencies to the FDA office indicated on the FDA 483 prior to your complete response to your application.
- FDA Complete Response Letter NDA 216586 p.1 `facilities_gmp`: The facility should provide satisfactory responses to these deficiencies to the FDA office indicated on the FDA 483 prior to your complete response.
- FDA Complete Response Letter NDA 218705 p.2 `facilities_gmp`: The facility should provide satisfactory responses to these deficiencies to the FDA office indicated on FDA Form 483 prior to your complete response to your application.

## Cost

19 successful splitting calls, 29,957 prompt tokens, 14,686 completion tokens (5,074 reasoning), median latency 2070 ms. Other outcomes: {'rate_limited_429': 1}.


## Manual review of the FDA letters (17 December 2026)

Read by hand. There is no answer key, so these are qualitative observations.

**Successes**
- **The real requests were found in every letter.** These include facility responses to Form 483, safety-update contents, case report forms and narratives, translations of foreign labeling, and resubmitting the proprietary name.
- **Text fidelity was high:** 150 of 155 questions were found verbatim.
- **OCR noise was kept, not cleaned.** In NDA 218705 the model tidied OCR errors ("deta il", "retabu' lation"), and the code replaced its text with the letter's real wording (4 corrected).
- **A broken sentence was flagged, not accepted.** One question was not found because OCR inserted two footnote URLs mid-sentence. It is flagged for a person to check, which is the intended behavior.

**Mistakes**
- **Over-extraction of procedural boilerplate.** Standard closing paragraphs were listed as questions. Examples: "Within one year after the date of this letter, you are required to resubmit…", "You may request a meeting…", "The drug product may not be legally marketed until…". NDA 210168's 8 questions are all of this kind (its substantive content appears to be redacted in the public text). Precision on the FDA letters is therefore noticeably below the synthetic result. A coordinator would merge or delete these during review.
- **Topic choices are weak on administrative versus labeling**, for example the proprietary name and the resubmission instructions.
- **Synthetic topic errors:** abuse potential was tagged `risk_management` and carcinogenicity `safety` (both should be `nonclinical`); hepatic impairment PK was tagged `safety` (should be `clinical_pharmacology`).

**Possible improvement (not done, to save quota):** a `split_letter@v2` prompt that tells the model to skip standard procedural paragraphs. It would need re-running on all 13 letters (about 20 calls).
