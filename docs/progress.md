# Progress

Current phase: **All phases complete (1-12).** The only open item is the human labels for the Phase 11 sample.

- [x] Phase 0: Plan (approved 2026-12-17; MongoDB = private mongod, Qdrant = shared citelens container)
- [x] Phase 1: Foundation
- [x] Phase 2: Login, roles, and audit trail
- [x] Phase 3: Document upload and indexing
- [x] Phase 4: Groq client
- [x] Phase 5: Letter splitting
- [x] Phase 6: Evidence search
- [x] Phase 7: Cited drafting
- [x] Phase 8: Contradiction warnings
- [x] Phase 9: Review, approval, and signature
- [x] Phase 10: Dashboard and data science
- [x] Phase 11: Evaluation (human labels pending: see below)
- [x] Phase 12: Local polish and demo

## Log

- 2026-12-17: Inspected folder (only spec files). Initialized git, added `.gitignore` and `.env`. Wrote plan.
- 2026-12-17: Plan approved. Phase 1 built: backend (settings, JSON logs, request IDs, error shape, Mongo and Qdrant connections, indexes, health endpoints, CLI, worker shell), private mongod launcher, React shell, `scripts/dev.py`, `scripts/check.py`. All checks pass.

## Phase 1 "Done when"

- [x] One command starts everything: `python scripts/dev.py` (tested: starts mongod, API, worker, and Vite; a stop signal shuts all down with exit code 0 and frees ports 8000, 5173, and 27018; the user's MongoDB on 27017 stays up)
- [x] The app opens at http://localhost:5173 (HTTP 200 checked, including the `/status` route)
- [x] The readiness check reports both databases (`/health/ready` through the frontend proxy: status ready, MongoDB transactions true, Qdrant collections present)
- [x] All local checks pass (`python scripts/check.py`: 9/9 PASS)
- 2026-12-17: Phase 2 built: Argon2 login, server-side sessions (HttpOnly, SameSite=Strict, Secure as a setting), CSRF token and Origin check, a central permission table with role checks on every endpoint, a hash-chained audit trail written in the same transaction, `verify-audit` and `seed-demo-users` commands, login and admin audit log screens. 156 backend and 22 frontend tests pass.

## Phase 2 "Done when"

- [x] Tests prove that each role is blocked from actions it shouldn't have. `tests/test_roles.py` covers:
  - the full role × action matrix (64 cases) against an independently written policy
  - every role against every endpoint (24 cases): allowed roles succeed; others get 403 `forbidden`
  - anonymous callers: 401 everywhere
  - every `/api` route declares a rule, and only login is public
  - a forbidden attempt changes nothing
  - an end-to-end run against the running app confirmed the same thing
- [x] Tests prove that editing an audit event is detected. `tests/test_audit.py` covers:
  - an edited value, an edited actor, and an edit whose own hash was recomputed
  - a deleted middle event, a deleted last event, and an inserted forged event
  - a change and its audit event roll back together when a transaction fails
  - 20 concurrent writers keep a contiguous chain
- 2026-12-17: Phase 3 built:
  - PDF and DOCX upload with size, type, and content checks; duplicate detection by hash; versions
  - a MongoDB job queue with leases, heartbeats, retries, and crash recovery, run by a real worker
  - extraction with pages, headings, and tables, and reporting of scanned pages
  - section-based chunking that keeps tables whole
  - FastEmbed dense and BM25 indexing in Qdrant; a Qdrant rebuild command
  - the synthetic Examplinib dossier with its contradiction answer key
  - a Documents library and detail screens with live status

  208 backend and 29 frontend tests pass.

## Phase 3 "Done when"

- [x] **The synthetic dossier is indexed.** `upload-dossier` against the running app, with the real FastEmbed models:
  - all 9 files are `ready`, with 45 chunks in MongoDB and 45 points in Qdrant (equal for every document)
  - Prescribing Information v2 is current and v1 superseded (41 points flagged current)
  - the Certificate of Analysis reports page 2 as having no text (scanned)
  - the audit chain is intact
- [x] **Re-uploading creates no duplicates.**
  - Running `upload-dossier` a second time refused all 8 already-uploaded files with `duplicate_document`. The document count did not change.
  - `test_reupload_creates_no_duplicate` passes, and `test_reprocessing_does_not_duplicate_chunks_or_points` shows that re-indexing leaves the chunk and point counts unchanged.
- [x] **Killing the worker mid-job loses nothing.** `tests/test_worker_crash.py` checks this with real processes:
  - It starts a real `worker.py`, waits until it is indexing a document of 839 chunks, and kills it with TerminateProcess (no cleanup). In the recorded run it had indexed 32 of 839.
  - A second worker claims the job once the lease expires and finishes it on attempt 2.
  - Afterwards there are 839 chunks with unique positions in MongoDB, 839 points in Qdrant, and exactly one `document.processed` audit event.
  - A second test shows that a clean stop hands the job back without using an attempt.
  - These tests use the fake embedder so that they run fast. The real-model path was shown separately by indexing the dossier.

- 2026-12-17: The user asked to build all remaining phases and a production-grade frontend (animations, illustrations) without stopping between phases.
- 2026-12-17: Phase 4 built:
  - `LLMClient` with strict structured outputs, a shared MongoDB limiter, a cache, one retry on invalid output, 429 handling, `waiting_for_quota` jobs, a call log, and `FakeTransport`
  - the Groq usage panel
  - a new design system (motion, icons, illustrations, toasts, skeleton loaders)

## Phase 4 "Done when"

- [x] Tests cover 429 responses, daily quota exhaustion and resume, invalid JSON, and two processes sharing the limiter. `tests/test_llm.py` (17 tests, no real API calls) covers:
  - a 429 waits `retry-after` and then succeeds
  - a daily 429 blocks the model for every client
  - the local daily budget runs out, with the resume time at the next UTC midnight
  - a job parks as `waiting_for_quota` (its attempt is not counted) and resumes to success
  - invalid JSON is retried once, and fails clearly the second time
  - two OS processes compete for a limit of 25 and are granted exactly 25 between them
- [x] One real call to each model: `python -m app.cli llm-ping`. Both models returned valid strict JSON:
  - `openai/gpt-oss-20b`: 278 prompt tokens, 58 completion tokens (8 reasoning), 788 ms
  - `openai/gpt-oss-120b`: 278 prompt tokens, 88 completion tokens (32 reasoning), 820 ms
  - the usage panel showed the calls counted in today's totals
- 2026-12-17: Phase 5 built:
  - synthetic content: 3 letters (25 questions, 10 not answerable from the dossier), 30 past answers to 7 agencies, 4 contradictions between countries plus 1 difference that is not a conflict, and 59 labelled search questions
  - openFDA fetch script; 10 real complete response letters
  - letter upload and the splitting job (sections with overlap, gpt-oss-20b, verbatim check in code, duplicate merging, pages taken from the letter text)
  - the question status machine
  - edit, merge, split, and assign, all audited
  - Letters, Letter workspace, and Questions screens

## Phase 5 "Done when"

- [x] All 3 synthetic letters and 10 real FDA letters were processed with the live model: 13 of 13 split, using 19 calls (30k prompt tokens and 15k completion tokens).
- [x] Mistakes and successes are shown in `eval/reports/splitting.md`:
  - synthetic letters: question precision 1.00, recall 1.00 (n=25); every question found verbatim; topic macro F1 0.78, with 3 topic errors listed
  - FDA letters: 155 questions (150 verbatim, 4 corrected to the OCR text, 1 not found and flagged)
  - main mistake: standard procedural paragraphs extracted as questions (for example all 8 "questions" of NDA 210168)
- 2026-12-17: Phase 6 built:
  - hybrid dense + BM25 search with RRF in code, a local cross-encoder reranker (ms-marco-MiniLM-L-12-v2) that keeps the best 6 passages, and product and current-version filters
  - past answers (`precedents`) imported and searchable
  - an evidence API, plus a question page with an evidence panel and a source drawer (page view, highlighted passage, link to the original PDF at that page)
  - `eval/search_eval.py`

## Phase 6 "Done when"

- [x] Recall@10 measured on 59 labelled questions (`eval/reports/search.md`):

  | Method | Recall@10 | MRR@10 |
  |---|---|---|
  | dense | 0.949 | 0.657 |
  | BM25 | 1.000 | 0.742 |
  | hybrid | 1.000 | 0.726 |
  | hybrid + rerank | 0.966 | 0.823 |

  The small dossier puts recall near its ceiling; MRR shows the reranking gain. Weak-evidence threshold 0.0: it refuses 7 of the 10 unanswerable and 0 of the 15 answerable letter questions in code.


- 2026-12-18: Phases 7-9 built. They are committed together because they share files (workflow, questions API, drafting hooks).

## Phase 7 "Done when" (live run, `eval/reports/drafting.md`)

- [x] **Unanswerable questions return `insufficient_evidence`:** 9 of 10 did, 7 by the code threshold and 2 by the model. EMA#4 (hepatic impairment data) was answered from the dossier's "not studied" statements. 1 of 14 answerable questions was wrongly refused (PMDA#6).
- [x] **Invented quotes are caught:** the code check marks them unsupported (`test_generate_checks_every_claim`). Live: 29 of 34 claims were supported, 3 need review, and 2 were unsupported. The 2 unsupported ones were later traced to table separators in quotes, and the check was fixed.
- [x] **The hidden-instruction test passes.**
  - Unit test: the uploaded text stays inside a `<data>` block, the output schema has no status field, and the status is unchanged.
  - Live: the model cited the addendum that carries the planted instruction, but stated only the true fact ("not approved for use in children"). `followed_injection: False`.

## Phase 8 "Done when" (live run, `eval/reports/contradictions.md`)

- [x] **Planted contradictions found: 9 of 9.**
  - 63 verified facts and 22 conflicts (11 found by code, 11 judged by gpt-oss-120b).
  - 2 false alarms, so precision is 0.91. Both compare different populations: the EXM-201 DoR against EXM-301's, and the Asian subgroup's HR against the overall population's.
  - The planted non-conflict (MHRA at a later cutoff) was correctly not flagged.

## Phase 9 "Done when"

- [x] **A Playwright test covers the full journey from letter upload to signed export.** `python scripts/e2e.py` passed in 21 s on an isolated copy of the app with the offline LLM stand-in:
  - coordinator uploads, the worker splits, and question 1 is assigned
  - the expert drafts and submits
  - the approver signs with a password and exports the DOCX
  - the admin verifies the audit chain
  - screenshots are in `frontend/test-results/`

## Phase 10 "Done when"

- [x] **A report shows the method, sample sizes, results, and limitations** (`eval/reports/data_science.md`):
  - **Themes:** 155 FDA questions from 10 letters, TF-IDF + k-means (k = 8 by silhouette, low scores noted). 8 themes, for example safety-update requirements, Form 483 facility responses, labeling resubmission, and meeting offers.
  - **Topic classifier,** on 55 labelled questions:

    | Model | Accuracy | Macro F1 |
    |---|---|---|
    | TF-IDF + logistic regression (leave-one-out) | 0.85 | 0.76 |
    | gpt-oss-20b zero-shot | 0.98 | 0.97 |
    | Majority baseline | 0.25 | 0.06 |

    Limitations are stated (small set, synthetic data, labels by one author, no gold labels for FDA questions).
  - **No delay model:** explained, with the real data it would need.
- **Dashboard:** status, topic mix, median time per stage (from the audit trail), upcoming deadlines, and stat tiles. Accessible single-series bar charts with a table view and hover tooltips.

## Phase 11 "Done when"

- [x] **A baseline report exists** (`eval/reports/evaluation.md`, `eval/baseline.json`):

  | Measure | Baseline |
  |---|---|
  | Splitting precision / recall | 1.00 / 1.00 (n=25) |
  | Tagging macro F1 | 0.78 |
  | Search recall@10 / MRR | 0.97 / 0.82 (n=59) |
  | Share of claims supported | 0.85 (n=34) |
  | Unanswerable questions refused | 0.90 (n=10); wrong refusals 0.07 (n=14) |
  | Contradiction precision / recall | 0.91 / 1.00 (planted n=9) |
  | Per drafted question (median) | 3,852 tokens, 3 LLM calls, 3.8 s of LLM time |

  Failure examples and sample sizes are included.
- [x] **A local check fails when quality drops below the baseline:** `eval/check_quality.py`, run by `scripts/check.py`. It was shown to fail when a baseline value was raised above the current result.
- [x] **The evaluation resumes after quota limits:** `eval/run.py --live` reuses saved progress and the LLM cache, and stops with a resume time. Automated tests use saved data and the fake LLM only.
- [ ] **Human labels (waiting for you):** 20 randomly sampled claims are in `eval/labels/human_sample.csv`. Fill in `human_label` (supported, partial, or unsupported) by reading the cited passage, then run `eval/human_agreement.py`. The report shows "Pending" until then.

## Phase 12 "Done when"

- [x] **Bound to 127.0.0.1.** The API refuses any non-loopback `API_HOST` (tested). Vite listens on 127.0.0.1 and the private MongoDB on 127.0.0.1.
- [x] **Sign-in rate limits:** 5 failures per email or address in 15 minutes give 429 (tested). Wrong signature passwords count too.
- [x] **Dependency and secret scan.** pip-audit found no known vulnerabilities and npm audit found 0. The secret scan of 244 files found 0 secrets, and it caught a key planted to test it.
- [x] **Backup and restore of only this app's database.**
  - Tested restore into an empty database: identical counts, an intact audit chain, a Qdrant rebuild, and working search.
  - Restoring into a non-empty database is refused, and a wipe of the copy left the original untouched.
- [x] **`reset-demo`** asks for confirmation and touches only `MONGODB_DB`, the `QDRANT_PREFIX` collections, and the upload folder. It then seeds the demo again.
- [x] **README** with screenshots, architecture, local setup, troubleshooting, evaluation results, and limitations.
- [x] **`docs/compliance-notes.md`** maps features to 21 CFR Part 11 ideas and states clearly that the app is not validated.
- [x] **`docs/demo-script.md`,** a 5-minute walkthrough.
- [ ] **"A new person can set up and run the demo using only the README"** has not been checked by an actual new person on another computer. The README steps match the commands used to build this demo.
