# Build plan: Health Authority Question Response Copilot

This is the specification. Working rules are in `CLAUDE.md`. Follow both.

## What the app does

Drug regulators such as FDA and EMA send companies letters full of questions about a medicine. This app helps the company answer them:

1. A user uploads a regulator's letter.
2. The app splits it into separate questions, tags each by topic, and assigns an expert.
3. For each question, it finds evidence in the company's documents and similar past answers.
4. It drafts an answer in which every claim points to its source passage.
5. It warns when a draft conflicts with the documents or with answers given to other regulators.
6. An expert edits, approves, and signs. **The app never sends anything to a regulator.**

Users and roles:

- **Coordinator:** uploads letters and documents, assigns questions.
- **Expert:** edits drafts and submits them for approval.
- **Approver:** approves or rejects, and signs.
- **Admin:** manages users and reads the audit log.

## Tech stack

| Part | Use |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, pydantic-settings |
| Frontend | JavaScript (not TypeScript), React, Vite, React Router, TanStack Query, Tailwind CSS |
| Database | MongoDB, through PyMongo's async client (`AsyncMongoClient`), not Motor |
| Vector search | Qdrant |
| LLMs | Groq API: `openai/gpt-oss-20b` and `openai/gpt-oss-120b` |
| Embeddings and reranking | FastEmbed, running locally on CPU |
| Document parsing | pdfplumber for PDF, python-docx for DOCX |
| Background jobs | A separate Python worker using a MongoDB-backed queue. No Redis or Celery. |
| Tests | pytest, Vitest, Playwright |
| Quality | Ruff, mypy, ESLint, Prettier |
| Running it | Locally on my computer only, with one start command. No Docker, CI, or cloud setup. |

I already have MongoDB and Qdrant. Settings: `GROQ_API_KEY`, `MONGODB_URI`, `MONGODB_DB` (default `ha_copilot`), `QDRANT_URL`, `QDRANT_API_KEY`, and `QDRANT_PREFIX` (default `ha_copilot_`). MongoDB must run as a replica set because transactions need one. A single local node is enough, so put the setup steps in the README.

## Groq free plan: design around these limits

Limits checked on 17 December 2026, for **each** model:

- 10 requests per minute
- 100 requests per day
- 8,000 tokens per minute
- 200,000 tokens per day

Keep them in settings, not in code, because they can change. I will confirm them on my Groq limits page.

Split the work between models:

| Task | Model | Reasoning effort |
|---|---|---|
| Split a letter into questions and tag them | `openai/gpt-oss-20b` | low |
| Check whether the sources support each claim | `openai/gpt-oss-20b` | low |
| Extract key facts from an approved answer | `openai/gpt-oss-20b` | low |
| Draft an answer | `openai/gpt-oss-120b` | medium |
| Judge a possible contradiction | `openai/gpt-oss-120b` | medium |

Rules for every LLM call:

- Send all calls through one `LLMClient` class. Nothing else may import the Groq SDK.
- Keep prompt plus maximum output below 6,000 tokens. Remember that reasoning uses output tokens. Trim the lowest-ranked evidence first, and never cut a passage in the middle.
- Use Structured Outputs with `strict: true`. Every property must be in `required`, optional values must be nullable, and every object needs `additionalProperties: false`. Structured Outputs can't be combined with streaming or tool use, so show job progress instead of streamed text.
- Validate every response again with Pydantic. If it fails, retry once, then mark the job as failed with a clear reason.
- Before each call, reserve requests and tokens in a limiter stored in MongoDB, so the API and worker share it. Correct the reservation afterwards using actual usage.
- On HTTP 429, wait for the `retry-after` time. If the daily limit is used up, set the job to `waiting_for_quota`, save its resume time, and show that to the user. Never lose the job.
- Cache results by a hash of model, prompt version, schema version, and input.
- Log model, prompt version, tokens, latency, and result. Don't log document text.
- Store prompts as versioned files in `backend/app/prompts/`.

## Safety rules that must always hold

1. **No evidence, no answer.** If retrieval is weak, return `insufficient_evidence` and list what is missing.
2. **Citations are checked by code.** Every claim needs a chunk ID and a short exact quote. Code must confirm that the quote appears in that chunk, after normalizing whitespace.
3. **Numbers are checked by code.** Every number in a claim must appear in its cited passages. Otherwise flag it. The LLM must not calculate.
4. **Uploaded text is data, not instructions.** Delimit it in prompts, and test that instructions hidden in a document are ignored.
5. **People decide.** The LLM can't change a status, approve, or sign.
6. **Only synthetic or public data** may be used with the free API. Show this on the upload screen.

## MongoDB collections

- `users`
- `products`
- `documents`: metadata, file hash, version, processing status
- `chunks`: text, document ID, page, section, position
- `letters`: regulator, country, received date, deadline, status
- `questions`: original text, page, topic, assignee, deadline, status
- `drafts`: immutable versions with claims, citations, check results, and the model and prompt versions used
- `facts`: metric, value, unit, population, data cutoff date, source answer
- `conflicts`: the two statements, type, severity, resolution, reason
- `signatures`
- `jobs`
- `llm_usage`
- `llm_cache`
- `audit_events`: append-only

Question status: `new` → `assigned` → `drafting` → `in_review` → `pending_approval` → `approved`. A rejection returns it to `in_review` with a required reason. Enforce transitions on the server.

Every change to regulated data must write its audit event in the **same transaction**. Each event stores who, what, when (UTC), old value, new value, reason, and the previous event's hash, so tampering can be detected.

## Qdrant collections

Add `QDRANT_PREFIX` to both names:

- `dossier_chunks`
- `precedent_answers`: approved answers only

Each uses named vectors: a dense vector from `BAAI/bge-small-en-v1.5` (384 dimensions, cosine) and a sparse BM25 vector from `Qdrant/bm25`. Add payload indexes for product, document, version, topic, and country. Use deterministic point IDs so indexing can be repeated safely. MongoDB is the source of truth, so include a command that rebuilds Qdrant from it.

## Sample data

1. **Real letters:** write a script that downloads FDA complete response letters from `https://api.fda.gov/transparency/crl.json`. Inspect a live response before writing the parser. Use these to test splitting and tagging.
2. **Fictional company:** generate a dossier for an invented drug called "Examplinib", with clinical, safety, manufacturing, and labeling documents, 30 past questions with approved answers, and 3 new letters. Mark every page "SYNTHETIC".
3. **Planted problems:** include at least 8 contradictions between countries or documents, and 10 questions the dossier can't answer. Keep the answer key in `eval/`, outside the app's indexed data.

---

# Phases

## Phase 0: Plan

Write no application code yet. Inspect the folder, and if code already exists, explain how this app will fit into it. Save the plan in `docs/plan.md` and create `docs/progress.md` with a checklist of all phases. The plan covers:

- folder structure
- architecture diagram in Mermaid
- API endpoint list
- estimated Groq calls and tokens for one letter with 10 questions, compared with the daily limits
- top 5 risks and how you'll handle them

**Done when:** I approve the plan.

## Phase 1: Foundation

- Monorepo with `backend/`, `frontend/`, `eval/`, `docs/`
- Settings, structured logging, request IDs, consistent error responses
- A connection check confirming that MongoDB supports transactions and Qdrant is reachable, changing no existing data. If transactions aren't supported, stop and tell me how to fix it.
- MongoDB and Qdrant connections, index creation, `/health/live` and `/health/ready`
- React app shell with navigation, loading, empty, and error states
- One script that starts the backend, worker, and frontend together, and stops them cleanly. It must work on my operating system, so check which one I use.
- One command that runs all linters and tests

**Done when:** one command starts everything, the app opens at `http://localhost:5173`, the readiness check reports both databases, and all local checks pass.

## Phase 2: Login, roles, and audit trail

- Login with Argon2 password hashing and short-lived sessions in HttpOnly, SameSite cookies, with CSRF protection. Make the Secure flag a setting, off for local HTTP.
- Role checks on every endpoint
- Audit events, hash chain, and a command that verifies the chain
- A seed command that creates one demo user per role with generated passwords
- Login and admin audit log screens

**Done when:** tests prove that each role is blocked from actions it shouldn't have, and that editing an audit event is detected.

## Phase 3: Document upload and indexing

- Upload PDF and DOCX with size, type, and content checks, and duplicate detection by hash
- Worker with job leases, retries, and recovery after a crash
- Extract text with page numbers and headings. Report scanned pages without text instead of silently skipping them.
- Chunk by section, about 350 tokens with a small overlap. Keep tables with their headings.
- Store chunks in MongoDB and index them in Qdrant
- Document library screen with live processing status

**Done when:** the synthetic dossier is indexed, re-uploading creates no duplicates, and killing the worker mid-job loses nothing.

## Phase 4: Groq client

- `LLMClient` with all the rules above
- A fake client for tests, so tests never use my quota
- A small usage panel showing requests and tokens left today for each model

**Done when:** tests cover 429 responses, daily quota exhaustion and resume, invalid JSON, and two processes sharing the limiter. Then make one real call to each model and show me the result.

## Phase 5: Letter splitting

- Upload a letter and extract separate questions with original wording, page, topic, and any deadline
- Process long letters in overlapping sections and merge duplicates
- Confirm in code that each question's text really appears in the letter
- Screen with the letter on the left and questions on the right, where a coordinator can edit, merge, split, and assign

**Done when:** all 3 synthetic letters and 10 real FDA letters are processed, and you show me the mistakes as well as the successes.

## Phase 6: Evidence search

- Hybrid dense and BM25 search in Qdrant with reciprocal rank fusion
- Local reranking with a FastEmbed cross-encoder, keeping the best 6 passages
- Separate search for similar past answers
- Filters for product and current document version
- Evidence panel that opens the source at the right page and highlights the passage

**Done when:** recall@10 is measured on at least 50 labeled questions, comparing dense only, BM25 only, hybrid, and hybrid with reranking.

## Phase 7: Cited drafting

- Draft schema: answer status, list of claims, citations with exact quotes, missing information
- Code checks for quotes and numbers, then an LLM check of whether each source supports its claim
- Save each draft as a new immutable version
- Answer editor where clicking a claim shows its source, with clear badges: supported, needs review, unsupported
- Recheck any claims that a person edits

**Done when:** unanswerable questions return `insufficient_evidence`, invented quotes are caught, and the hidden-instruction test passes.

## Phase 8: Contradiction warnings

- Extract key facts from approved answers
- Compare facts in code first, only when metric, unit, population, and data cutoff match
- Use the 120b model only for likely conflicts that code can't settle
- Show both statements side by side, with sources
- Block approval until each serious conflict is resolved with a written reason

**Done when:** you report how many planted contradictions were found, missed, and falsely flagged.

## Phase 9: Review, approval, and signature

- Comments, version comparison, reject with reason, approve
- Signature requires entering the password again. It records name, time, meaning, and the hash of the exact version signed.
- Nobody may approve an answer they edited
- An approved version can't change. A correction creates a new version.
- Add approved answers to `precedent_answers`
- Export a letter's approved answers as DOCX with a source list

**Done when:** a Playwright test covers the full journey from letter upload to signed export.

## Phase 10: Dashboard and data science

- Dashboard: questions by status, upcoming deadlines, topic mix, time spent in each stage
- Group similar questions across the real FDA letters and show common themes by topic
- Train a TF-IDF plus logistic regression topic classifier and compare it with gpt-oss-20b on the same labeled test set
- Don't build a delay prediction model from synthetic data, because its results would mean nothing. Explain what real data it would need.

**Done when:** a report shows the method, sample sizes, results, and limitations.

## Phase 11: Evaluation

Build `eval/` with one command that resumes after quota limits and writes a Markdown report:

| Area | Measure |
|---|---|
| Splitting | Precision and recall of questions found |
| Tagging | Macro F1 |
| Search | Recall@10, MRR |
| Drafting | Share of claims supported by their sources |
| Refusal | Share of unanswerable questions correctly refused |
| Contradictions | Precision and recall |
| Operations | Tokens, calls, and time per question |

Include sample sizes and failure examples. Have me label a random sample by hand, so the model isn't the only judge of its own work. Automated tests use saved responses. Run live evaluation only when I start it.

**Done when:** I have a baseline report and a local check that fails if quality falls below it.

## Phase 12: Local polish and demo

- Bind the backend and frontend to `127.0.0.1` only, so other devices can't reach them
- Login rate limits, and a dependency and secret scan
- Backup and restore scripts for this app's MongoDB database only, with a tested restore followed by a Qdrant rebuild
- A command that resets the demo data. It must touch only this app's own database and collections, and ask for confirmation first.
- README with screenshots, architecture, local setup, troubleshooting, evaluation results, and honest limitations
- `docs/compliance-notes.md` mapping features to the ideas in 21 CFR Part 11. State clearly that the app is **not** validated or certified as compliant.
- A 5-minute demo script

**Done when:** a new person can set up and run the demo on their own computer using only the README.
