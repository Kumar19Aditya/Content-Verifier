# Design decisions

## 2026-12-17: Option B, set aside

The existing MongoDB 8.0.4 Windows service (`C:\Program Files\MongoDB\Server\8.0\bin\mongod.cfg`) is standalone, and transactions need a replica set. The user chose to convert it to the one-node replica set `rs0` on `127.0.0.1:27017`, rather than run a separate container. The user makes the change in an admin shell; the steps are in `docs/plan.md` and will go in the README. This app uses only the `ha_copilot` database. `MONGODB_URI=mongodb://127.0.0.1:27017/?replicaSet=rs0`.

## 2026-12-17: Separate Qdrant container (set aside)

The existing Qdrant runs in another project's container (`citelens-qdrant`). Proposed: a separate container on `127.0.0.1:6335`, started with a single `docker run` command in the README (no Dockerfile or Compose file). To share `citelens-qdrant` instead, set `QDRANT_URL=http://127.0.0.1:6343`. The `ha_copilot_` prefix keeps the collections apart either way.

## 2026-12-17: Python scripts for start and check

`scripts/dev.py` and `scripts/check.py` are Python, so they behave the same on Windows. On Windows, child process trees are stopped with `taskkill /T`.

## 2026-12-17: Groq SDK isolation is enforced by a check

`scripts/check.py` fails if any file other than `backend/app/llm/client.py` imports `groq`.

## 2026-12-17: Private mongod process for this app (option C, current)

The user wanted to use local MongoDB without changing the existing service with admin rights. So `scripts/dev.py` starts a second `mongod.exe` from the installed MongoDB 8.0 as a normal process: replica set `rs0` on `127.0.0.1:27018`, data in `data/mongo/`. It is stopped by PID only. `MONGODB_URI=mongodb://127.0.0.1:27018/?replicaSet=rs0`.

## 2026-12-17: Share the citelens Qdrant (current)

The user chose to share the existing `citelens-qdrant` container: `QDRANT_URL=http://127.0.0.1:6343`. Only collections that start with `QDRANT_PREFIX` (`ha_copilot_`) are created or touched. Test collections use a separate random prefix and are deleted after tests. If the container goes away, `rebuild-qdrant` restores this app's collections from MongoDB.

## 2026-12-17: Phase 1 choices

- **Qdrant client pinned to 1.18.x.** qdrant-client 1.20 warned that it is incompatible with the 1.18.2 server (the minor versions may differ by at most 1). Raise the pin when the server is upgraded.
- **ESLint instead of oxlint.** The current Vite React template ships oxlint. It was replaced with ESLint to follow the plan.
- **Library versions differ from older docs:** React Router 8 (single `react-router` package, `createBrowserRouter`), Tailwind 4 (`@tailwindcss/vite` plugin, `@import 'tailwindcss'`), ESLint 10 flat config, Vitest 5, FastAPI 0.168, PyMongo 4.20 (`AsyncMongoClient`).
- **Unhandled errors are answered by the request-ID middleware.** FastAPI's catch-all handler runs outside other middleware, so its 500 responses lost the request ID. The middleware now produces the 500 error body itself.
- **Readiness check proves transactions with a read-only transaction that is aborted.** It changes no data.
- **Startup creates indexes and collections idempotently.** It never drops or changes anything that exists. An existing Qdrant collection with the wrong layout is reported, not changed.
- **`dev.py` stops children by PID.** Each child gets its own process group; dev.py sends CTRL_BREAK on Windows (SIGTERM elsewhere), waits 10 s, and only then uses `taskkill /T /F /PID`. The private mongod is stopped with the `shutdown` command after confirming its data folder is this project's.
- **The uvicorn server runs without `--reload`** so stop signals are reliable. Restart `dev.py` after backend changes.

## 2026-12-17: Phase 2 choices

- **One role per user.** The spec names four distinct roles, and nothing needs a user to hold two. Who may do what lives in one table, `app/auth/permissions.py`, and a test compares it with an independently written copy of the intended policy. Admin cannot approve or sign.
- **Server-side sessions.** Only the SHA-256 hash of a random 256-bit token is stored. Sessions have a 30-minute sliding idle timeout and an 8-hour absolute limit (both settings). They are deleted on logout and on any role, active, or password change for that user.
- **CSRF: a session-bound token plus an Origin check.** The token is sent in a readable `ha_csrf` cookie and must come back in `X-CSRF-Token` on POST, PUT, PATCH and DELETE, compared in constant time. State-changing requests with a foreign `Origin` are refused, which also covers login CSRF. Session cookies are SameSite=Strict.
- **Audit chain head in `audit_head`.** A single document holds the last sequence number and hash. Each audited transaction reads and updates it, so concurrent writers hit a write conflict, and PyMongo's `with_transaction` retries the loser on the new head. Tested with 20 concurrent writers: contiguous sequence, valid chain. This collection is not in the plan's list; it exists only for the chain.
- **Hashes use millisecond-truncated UTC times and canonical JSON** (sorted keys) of normalized values, because MongoDB stores dates to the millisecond. Keys such as `password_hash` are redacted before hashing and storing.
- **Sign-ins, failed sign-ins and sign-outs are audited too.** This is useful for Part 11-style review; failed attempts record the reason (unknown email, wrong password, inactive).
- **Demo passwords go to a git-ignored file**, `data/demo_users.txt`, not to the console, following the rule against printing secrets.
- **FastAPI 0.168 change:** `app.routes` no longer lists routes from included routers (they are wrapped in `_IncludedRouter`). The route-coverage test uses `fastapi.routing.iter_route_contexts`, and also checks that it finds at least 9 `/api` routes, so it can never pass vacuously. The first version of the test did pass vacuously; this was caught and fixed.
- **Dependencies use the `Annotated` style** (`user: Admin`), as current FastAPI recommends.
- **Frontend sign-out keeps the live "me" query.** Clearing the whole query cache orphaned the components watching it, so sign-out did not return to the sign-in page. A test caught this. Now only other cached data is removed.

## 2026-12-17: Phase 3 choices

- **Job queue in MongoDB with leases.**
  - Claiming a job is a single atomic `find_one_and_update`, and it counts as one attempt.
  - Workers send heartbeats every lease/3 (lease: 60 s).
  - If a worker dies, its lease expires and another worker claims the job again.
  - After `job_max_attempts` (3) the job fails with a clear reason instead of looping forever.
  - Retries back off exponentially, starting at 5 s.
  - A clean stop (Ctrl+C or CTRL_BREAK) hands the job back without using an attempt.
  - Unreadable files raise `PermanentJobError` and are not retried.
- **Indexing can safely run more than once.**
  - Chunks are replaced in one transaction.
  - Qdrant point IDs are UUIDv5 values derived from (document, position).
  - Points left over from a longer earlier run are deleted.
  - Chunk writes are not audited, because chunks are derived data; the `document.processed` event records the chunk and page counts.
- **Versions.** The same product and the same normalised title make a new version. A version becomes current only when indexed, and only if no newer ready version exists. The old version is then marked superseded in MongoDB and in the Qdrant payload (`is_current`), so search can filter to current versions.
- **Exact duplicates** (same product, same SHA-256) are refused with 409 and a link to the existing document. A unique index also guards against two simultaneous uploads.
- **Files are stored by content hash** in `data/uploads/<sha256>.<ext>` (ignored by git).
- **Active-content check parses the PDF.** The first version searched the raw bytes for `/JS` and the like. Uploading the real synthetic dossier showed that this wrongly rejected a PDF with a scanned image, because the compressed image data contained `/JS` by chance. It now parses every PDF object with pdfminer, including compressed object streams, and checks the actual dictionary keys and action types. A regression test covers it.
- **Page headers and footers** (lines near the top or bottom edge that repeat on at least half the pages) are dropped from PDF text. Headings are found by font size, or by bold short lines; a heading that wraps onto two lines is merged.
- **Pages without text** (fewer than 20 characters after removing headers and footers) are listed on the document, with a warning that says whether they hold only images (likely scanned). A PDF with no text at all fails with "run OCR first". The app does not run OCR.
- **Token counts are estimated** (the larger of words × 4/3 and characters / 4), deliberately on the high side. The Groq client in Phase 4 may switch to an exact tokenizer.
- **Embeddings:** FastEmbed 0.10. The models are cached in `.fastembed_cache/` (ignored by git), and the embedding text is "title > heading path" plus the passage. Tests use `EMBEDDER=fake`, a deterministic hashed bag of words, so they never download models.
- **Qdrant payload index types.** `version` and `position` became INTEGER, and `is_current` (BOOL) and `doc_type` were added. Startup migrates the index types on this app's own collections; this was verified on the live `ha_copilot_dossier_chunks`.
- **New permission `product.manage` (coordinator)**, for creating products.
- **Synthetic dossier:** 9 files for the fictional Examplinib, with a SYNTHETIC banner on every page.
  - The files cover a CSR synopsis, the Clinical Overview, the Summary of Clinical Safety, the RMP, the drug substance specification and stability, process validation, two versions of the Prescribing Information, and a Certificate of Analysis with a scanned page.
  - 5 contradictions are planted between documents, listed in `eval/answer_key/document_contradictions.json`.
  - The remaining planted contradictions (at least 3 between countries), the 30 past answers, and the 3 letters come with Phase 5, where letters and past answers first exist.

## 2026-12-17: Phase 4 choices

- **Groq docs checked on 17 December 2026** (structured outputs, reasoning, rate limits, models, errors):
  - Strict mode supports both gpt-oss models. It requires every property in `required`, `additionalProperties: false`, and nullable fields written as `["type","null"]`.
  - Structured outputs cannot be combined with streaming or tools.
  - Reasoning effort is set with `reasoning_effort` (low, medium, high), and the output limit with `max_completion_tokens`. `include_reasoning=false` keeps reasoning text out of responses.
  - Seen in a live response: reasoning tokens are counted inside `completion_tokens` (`completion_tokens_details.reasoning_tokens`), so reasoning uses the output budget.
- **Strict schemas are generated from Pydantic models** (`app/llm/schema.py`):
  - references are inlined, and every object is closed with `additionalProperties: false`
  - Optional fields become a union with null, and `const` becomes `enum`
  - the schema version is a hash of the generated schema, so it changes automatically when the model changes
- **Per-task budgets:** the maximum output is 2,500 tokens for splitting, 1,500 for the support check, 1,800 for fact extraction, 2,200 for drafting, and 1,200 for judging a conflict. Prompt plus maximum output must stay at or below 6,000 tokens; above that the call is refused before anything is sent.
- **Limiter:** fixed calendar-minute and UTC-day windows in `llm_usage`, reserved with a conditional `$inc` (atomic across processes) and corrected after the call.
  - A daily 429 (or `retry-after` over 120 s) writes a block that all processes respect.
  - When the per-minute budget is used, the call waits for the next minute (at most 5 waits).
  - Groq's own windows may roll rather than reset at fixed times; any 429 is still handled.
- **New collection `llm_calls`.** It records task, model, prompt version, tokens, reasoning tokens, latency, and outcome, with no prompt or document text. It is used for the Phase 11 operations metrics. The cache lives in `llm_cache`.
- **`temperature=0`** for repeatability.
- **Frontend design system:**
  - `motion` (Motion for React, v15) for page transitions, the animated active nav pill, staggered cards, and toasts
  - `lucide-react` icons, and Inter Variable (bundled locally, no network fonts)
  - original inline SVG illustrations: the logo, the sign-in hero, empty states, errors, and 404
  - `MotionConfig reducedMotion="user"`, plus a CSS rule that turns animation off when the OS asks for reduced motion

## 2026-12-17: Phase 5 choices

- **FDA letters are rendered to PDF.**
  - openFDA gives OCR text, not the original PDFs. The fetch script splits that text at its "Page N" lines and renders one PDF page per original page, marked PUBLIC FDA LETTER.
  - Letters then use the same upload checks and extraction as any other letter.
  - Selection rule: complete response letters with 2,500 to 9,000 characters, newest first, one per application (to stay within the free Groq budget).
- **Splitting budget.**
  - Sections are about 1,400 tokens, with about 200 tokens of overlap; the output limit is 3,000 tokens.
  - The first runs used 2,400-token sections and a 2,500-token output limit. On one long letter Groq answered `400 json_validate_failed` with an empty generation, most likely because the output ran out of tokens.
  - `json_validate_failed` is now treated as invalid output: retried once, then failed clearly.
  - Five letters were split with the first setting before the change. Their results are kept; the setting is a size limit only, and the prompt was the same.
- **Code, not the model, decides question text and page.**
  - Each extracted question is looked up in the letter's text, ignoring whitespace, hyphenation, typographic quotes, and leading numbering.
  - Exact match: `exact`. Fuzzy match of 0.92 or more: the text is replaced by the letter's own wording, `corrected`. Otherwise it is kept and flagged `not_found` for review.
  - The page comes from where the text was found, not from the model.
- **Duplicates** from overlapping sections are merged when the normalized texts are equal, one contains the other, or their word overlap (Jaccard) is at least 0.85. The better-verified, longer text is kept.
- **Merge and split keep the originals** with status `merged` or `split` (hidden from lists) and links to the new questions, so the history stays complete. Split parts must be copied from the original text; this is checked in code.
- **Re-splitting a letter is refused** once any of its questions was edited, assigned, merged, or split. Before that, it replaces the automatically extracted `new` questions in one transaction with a `letter.split` audit event.
- **Status machine** (`app/workflow.py`): new→assigned (coordinator), assigned→drafting (the assigned expert), drafting→in_review, in_review→pending_approval or back to drafting (expert), pending_approval→approved (approver), and pending_approval→in_review (approver, reason required). It is enforced on the server and audited.
- **Past answers** are stored in `data/synthetic/past_answers.json` with no contradiction labels. The labels live only in `eval/answer_key/`.
- **Known weakness:** standard procedural paragraphs of FDA letters are extracted as questions. A v2 prompt could fix this; it was not run, to save quota.

## 2026-12-18: Phases 7-9 choices

- **Drafting**
  - The output budget for drafting is 3,000 tokens. With 2,200, medium reasoning sometimes produced no JSON (`json_validate_failed`).
  - The draft prompt fits within 6,000 tokens; lower-ranked passages are dropped first and none is cut.
  - Past answers are given as context only and cannot be cited.
- **Claim status**
  - `unsupported`: a missing or unknown citation, a quote not found in its passage, or the support check says not_supported.
  - `needs_review`: numbers missing from the cited passages, a partial verdict, or no verdict yet.
  - `supported`: otherwise.
  - The quote check ignores whitespace, case, typographic quotes, and the `|` table separators added during extraction.
- **Draft content is immutable,** with a content hash over the question, version, status, claims, citations, and missing information. Support-check results are annotations that may be filled in later by the recheck job (audited `draft.checked`); they do not change the hash.
- **Corrections after approval** create a new version and move the question back to `in_review` (audited, reason "Correction to an approved answer"). The signed version and its signature stay unchanged.
- **Facts and conflicts**
  - Facts are extracted in batches of about 900 tokens. A batch whose output is invalid is split in half and retried, and a single source that still fails is skipped and logged.
  - A fact is kept only if its quote is in the source and its value is in the quote.
  - Code settles a conflict when unit, population, and data cutoff are all known and equal on both sides. It skips pairs whose population or cutoff differ. Everything else goes to gpt-oss-120b to judge.
  - New collections: `fact_scans` (which sources were scanned) and `comments`.
- **Approval and signature are one action.** The approver re-enters their password, and the signature is linked to the exact version through its content hash (in the spirit of 21 CFR 11.70).
  - Approval is blocked when the approver created any version of the answer, when any claim is unsupported, or while a critical or major contradiction is open.
  - Approved answers become precedents (`source: approved_in_app`) and queue a fact scan.
- **Offline LLM mode (`LLM_MODE=fake`)** is a rule-based stand-in used by the end-to-end test. It never calls Groq.
- **Vite 8 lock:** Vite now refuses a second dev server for the same project. The e2e runner passes `--bypass-lock` and uses its own ports.
- **UI bug found by the e2e test:** `AnimatePresence mode="wait"` around the routed page remounted the whole page on ordinary re-renders, so file inputs lost their files. The page fade-in is kept, without exit animations. Unit tests missed it because they run with reduced motion.
- **The DOCX re-upload created v2 of the 3 DOCX dossier files** (identical text), after DOCX generation was made byte-for-byte repeatable.

## 2026-12-18: Phase 10 choices

- **Time in each stage** is computed from `question.status` audit events, as the time between leaving and entering each status. Stages still in progress are not counted.
- **Charts follow the bundled dataviz method.** They are single-series horizontal bars in palette slot 1 (`#257de0`), with direct value labels, no legend (one series), tooltips on hover and keyboard focus, a table view per chart, and growth anchored at the baseline. The deadlines are a list, not a chart.
- **New task `classify_topics`** (gpt-oss-20b, low reasoning). It is used only by the data-science comparison.
- **scikit-learn** was added as a development dependency for the classical model and clustering.

## 2026-12-18: Phase 11 choices

- **The evaluation reads stored live results by default,** with no LLM calls, so it is repeatable and free. Live work happens only with `--live` and is resumable: drafts already done are skipped, identical calls come from the cache, and on a quota stop the run exits with code 3 and a resume time.
- **Drafting quality is recomputed with the current code checks** against the stored model output and support verdicts, so improvements to checks show up without new LLM calls.
- **The quality gate allows a drop of at most 0.02 per measure** (about one item in fifty). Search is included, using the local models (about 2.5 minutes).
- **The human sample is 20 claims** drawn with seed 11 from the live drafts. Agreement compares the human label with the app's status (supported, needs_review = partial, unsupported).

## 2026-12-18: Phase 12 choices

- **Sign-in rate limiting is stored in MongoDB** (`login_attempts`, with TTL) per email and per client address, so it survives restarts and is shared between processes. A successful sign-in clears the email's failures.
- **Backups use extended-JSON lines per collection,** plus the uploaded files and a manifest with SHA-256 hashes. `mongodump` is not needed.
  - Restore requires an empty target database. It checks the file hashes and document counts, verifies the audit chain, and rebuilds Qdrant.
  - Backups are written to `data/backups/` (ignored by git) and are not encrypted.
- **The secret scan runs offline in `check.py`.** The dependency audits need the network, so they are a separate command.
- **UI polish:** Documents, Document detail, and Audit log moved to the shared design system. The audit filter lists every action. The chart tooltip no longer covers the bar.

## 2026-12-18: UI restructure, sign-up, and user administration

- **Sign-up is a request, not instant access.** `POST /api/auth/register` (public, rate-limited per address, audited as `user.register`) creates an inactive, pending account. The answer is the same whether or not the email exists, so it cannot be used to discover accounts. Only after an admin approves the account and picks its role can it sign in. A pending user who enters the right password is told the request is waiting; a wrong password still gets the generic error. Rejecting a request clears `pending` and keeps the account inactive. Accounts are never deleted, so the audit trail stays intact.
- **Users page (admin):** access requests, approve with a role, reject, enable or disable, change role (with a reason), and create an account.
- **Responsive shell.** Below the `lg` breakpoint the sidebar becomes a slide-out drawer with a menu button, and the header notice shortens. The desktop sidebar remembers whether it is collapsed (localStorage).
- **Sign-in and sign-up share an `AuthLayout`.** Its brand panel fits short screens: the illustration is capped at 38% of the screen height, and the illustration and feature list hide on short viewports. A show/hide password toggle was added.
- **Bug fixed: the logo vanished on narrow screens.** Two copies on one page shared the SVG gradient id `lm-g`, and the copy in the hidden panel broke the visible one. Each copy now gets a unique id (`useId`).
- **Mobile dashboard tiles** use two columns.
- **Checked by screenshots** at 1366x768, 1920x1080, and 390x844 (phone), and by tests: 45 frontend tests, 288 backend tests, and the end-to-end journey.

## 2026-12-19: Public welcome, demo, and docs pages

- **Where visitors land.** A signed-out visitor who opens `/` is sent to `/welcome`. Any other protected address still goes to sign-in and returns there afterwards. After a sign-out in the same tab, `/` goes to sign-in, because someone who just signed out usually wants to sign in again.
- **The demo is drawn in code.** It is built with React and motion, not recorded video, so it never goes out of date with the styling and adds nothing to download. Each scene is a pretend screen that plays when it appears; the step list and an announcement for screen readers give the same information in words. Autoplay stops if the user has asked their system to reduce motion.
- **The docs live in the app** (`DocsPage.jsx`), in plain language, checked against the code: file types and the 25 MB limit, roles and permissions, the order of workflow statuses, signing with a password, and letter deadlines.
- **Sign-in and sign-up look different on purpose.** Sign-in uses blue, with citations that trace back to their sources. Sign-up uses teal and violet, with a timeline from request to first answer. The forms also enter differently: sign-in slides in, sign-up springs up.
- **Figures on the welcome page** come from the synthetic evaluation set and are labelled that way.
- **Tests:** jsdom has no IntersectionObserver, so the test setup provides an empty stand-in for the scroll animations.
