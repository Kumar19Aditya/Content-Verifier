# Phase 0 plan: Health Authority Question Response Copilot

Status: **waiting for approval**. Written 17 December 2026.

## 1. What is already here

The folder held only `CLAUDE.md` and `BUILD_PLAN.md`. There was no code, so there is nothing to integrate with. I added `.gitignore` (with `.env` ignored), `.env`, and `docs/`, and ran `git init`.

What I found on this computer (Windows 11, read-only checks):

| Item | Found | What it means |
|---|---|---|
| Python | 3.12.5 (and 3.10) | Backend uses `py -3.12` in a project `.venv` |
| Node / npm | 26.14.0 / 11.21.3 | Fine for Vite and React |
| Git | 2.46.0 | Fine |
| Docker | 28.1.1 | Available for the databases |
| MongoDB | 8.0.4, Windows service on `127.0.0.1:27017`, **standalone, not a replica set** | Transactions will not work against it as is |
| Qdrant | 1.18.2 in container `citelens-qdrant` on `127.0.0.1:6343`, no API key | Works, but belongs to another project |

### Database choice

**MongoDB: option C (current plan), a private copy of your installed MongoDB.** The start script runs a second `mongod.exe` from `C:\Program Files\MongoDB\Server\8.0\bin\` as an ordinary process. It runs as the one-node replica set `rs0` on `127.0.0.1:27018`, with its data in `data/mongo/` (ignored by git). Your existing MongoDB service on 27017 is not touched, and nothing needs admin rights or Docker.

- On first start, `dev.py` creates `data/mongo/`, starts `mongod`, and initiates the replica set if it isn't initiated yet.
- On stop, `dev.py` shuts it down cleanly by its own process ID, never by name, so your MongoDB service is never affected.
- Its data lives in this project folder. Backup and restore (Phase 12) work on it.
- Not yet tested on this machine. The Phase 1 connection check proves that transactions work.

Earlier options that were set aside: A (MongoDB in Docker) and B (convert the existing service, which needs admin rights).

**Qdrant: share the existing `citelens-qdrant` container (your choice)** at `http://127.0.0.1:6343`, with no API key. This app creates and touches only collections that start with `ha_copilot_`. It never lists, changes, or deletes the citelens collections. Note: if that container is stopped or removed with the citelens project, this app's search stops working until it is back. MongoDB stays the source of truth, so `rebuild-qdrant` restores this app's collections.

## 2. Folder structure

```
.
├── CLAUDE.md, BUILD_PLAN.md, README.md
├── .env (ignored), .env.example, .gitignore
├── backend/
│   ├── pyproject.toml            # deps, ruff, mypy, pytest config
│   ├── app/
│   │   ├── main.py               # FastAPI app, middleware, routers
│   │   ├── config.py             # pydantic-settings (incl. Groq limits)
│   │   ├── logging.py            # structured JSON logs, request IDs
│   │   ├── errors.py             # one error response shape
│   │   ├── db/                   # mongo.py (AsyncMongoClient), indexes.py, qdrant.py, checks.py
│   │   ├── auth/                 # passwords (Argon2), sessions, CSRF, role deps
│   │   ├── audit/                # hash-chained events, verify command
│   │   ├── models/               # Pydantic models per collection
│   │   ├── api/                  # routers: health, auth, users, products, documents,
│   │   │                         #   letters, questions, drafts, conflicts, signatures,
│   │   │                         #   jobs, usage, audit, dashboard, exports
│   │   ├── services/             # workflow (status machine), documents, letters,
│   │   │                         #   retrieval, drafting, verification, facts, conflicts, export
│   │   ├── ingest/               # pdf.py, docx.py, chunker.py
│   │   ├── search/               # embeddings (FastEmbed), hybrid search, RRF, rerank
│   │   ├── llm/                  # client.py (LLMClient, sole Groq importer), limiter.py,
│   │   │                         #   cache.py, fake.py, schemas.py
│   │   ├── prompts/              # versioned prompt files, e.g. split_letter.v1.md
│   │   ├── jobs/                 # Mongo-backed queue: enqueue, lease, retry, handlers
│   │   └── cli.py                # seed, verify-audit, rebuild-qdrant, check-connections, reset-demo
│   ├── worker.py                 # worker process entry point
│   └── tests/                    # pytest (fake LLM, test DB per run)
├── frontend/
│   ├── package.json, vite.config.js, tailwind, eslint, prettier
│   ├── src/                      # routes, pages, components, api client (TanStack Query)
│   └── tests/                    # Vitest unit, Playwright e2e
├── data/
│   ├── synthetic/                # generated Examplinib dossier, letters, past Q&A
│   └── raw/                      # downloaded FDA CRLs (ignored by git)
├── eval/                         # answer keys, labels, runners, saved responses, reports
├── scripts/
│   ├── dev.py                    # starts backend, worker, frontend; Ctrl+C stops all
│   ├── check.py                  # all linters and tests
│   ├── fetch_fda_crl.py, make_synthetic.py
│   └── backup.py, restore.py
└── docs/                         # plan, progress, decisions, compliance-notes, demo script
```

The start and check scripts are Python, not PowerShell or bash, so they run the same way on Windows. `dev.py` stops child process trees with `taskkill /T` on Windows.

## 3. Architecture

```mermaid
flowchart LR
    U[Browser<br/>React + Vite<br/>127.0.0.1:5173] -->|/api via Vite proxy<br/>cookie session + CSRF| API[FastAPI<br/>127.0.0.1:8000]
    API --> M[(Private mongod rs0 :27018<br/>db ha_copilot<br/>source of truth)]
    API --> Q[(Qdrant citelens-qdrant :6343<br/>ha_copilot_dossier_chunks<br/>ha_copilot_precedent_answers)]
    API -->|enqueue| JQ[[jobs collection]]
    W[Worker process] -->|lease, heartbeat, retry| JQ
    W --> M
    W --> Q
    W --> FE[FastEmbed on CPU<br/>bge-small, BM25, cross-encoder]
    API --> FE
    W --> LLM[LLMClient]
    API --> LLM
    LLM -->|reserve / correct| LIM[(llm_usage limiter<br/>+ llm_cache in Mongo)]
    LLM -->|strict JSON schema| G[Groq API<br/>gpt-oss-20b / 120b]
    LLM --> V[Code checks<br/>quotes, numbers, schema]
    M --> AU[(audit_events<br/>hash chain, same txn)]
```

Main rules in this design:

- Only `app/llm/client.py` imports the Groq SDK. A lint check in `check.py` enforces it.
- The LLM returns data only. Status changes, approvals, and signatures happen in `services/workflow.py`, and only from user requests.
- Every write to regulated data goes through a helper that opens a transaction and writes the audit event inside it.

## 4. API endpoints

All are under `/api`, except health. The roles are C (coordinator), E (expert), A (approver), and Ad (admin).

| Method and path | Who | Purpose |
|---|---|---|
| `GET /health/live`, `GET /health/ready` | public | Process alive; Mongo (with transactions) and Qdrant ready |
| `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me` | any | Session cookie, CSRF token |
| `GET/POST /api/users`, `PATCH /api/users/{id}` | Ad | Manage users and roles |
| `GET/POST /api/products` | all read; C write | Products (for example Examplinib) |
| `POST /api/documents` (multipart), `GET /api/documents`, `GET /api/documents/{id}` | C write; all read | Upload, list, status |
| `GET /api/documents/{id}/file`, `GET /api/documents/{id}/pages/{n}` | all | Source viewer for evidence |
| `POST /api/documents/{id}/reprocess` | C | Re-queue processing |
| `POST /api/letters` (multipart), `GET /api/letters`, `GET /api/letters/{id}` | C write; all read | Upload letter, split job |
| `GET /api/letters/{id}/questions` | all | Questions of a letter |
| `PATCH /api/questions/{id}` | C | Edit text, topic, deadline |
| `POST /api/questions/merge`, `POST /api/questions/{id}/split` | C | Fix the split |
| `POST /api/questions/{id}/assign` | C | Assign an expert |
| `POST /api/questions/{id}/transition` | role-checked | Status change with reason (server-side state machine) |
| `GET /api/questions/{id}/evidence` | E, A, C | Ranked passages and precedent answers |
| `POST /api/questions/{id}/drafts/generate` | E | Queue a draft job |
| `GET /api/questions/{id}/drafts`, `GET /api/drafts/{id}` | all | Versions |
| `POST /api/questions/{id}/drafts` | E | Save an edited draft as a new version (rechecks edited claims) |
| `GET /api/drafts/{a}/diff/{b}` | all | Version comparison |
| `GET/POST /api/questions/{id}/comments` | E, A | Review comments |
| `GET /api/questions/{id}/conflicts`, `POST /api/conflicts/{id}/resolve` | E, A | Contradiction warnings and resolutions |
| `POST /api/questions/{id}/approve`, `POST /api/questions/{id}/reject` | A | Reject needs a reason; nobody may approve their own edits |
| `POST /api/drafts/{id}/sign` | A | Re-enter password; stores name, time, meaning, version hash |
| `GET /api/letters/{id}/export.docx` | C, A | Approved answers with source list |
| `GET /api/jobs/{id}`, `GET /api/jobs?ref=` | all | Progress, `waiting_for_quota` with resume time |
| `GET /api/usage` | all | Requests and tokens left today per model |
| `GET /api/audit`, `GET /api/audit/verify` | Ad | Audit log and chain check |
| `GET /api/dashboard/*` | all | Status counts, deadlines, topic mix, stage times, themes |

## 5. Groq budget for one letter with 10 questions

These are my assumptions. Phase 11 will replace them with measured values.

| Step | Model | Calls | Tokens per call (prompt + max output) | Tokens |
|---|---|---|---|---|
| Split and tag (about 4 pages, 2 overlapping sections) | 20b | 2 | ~4,500 | ~9,000 |
| Support check (one call per draft, all claims together) | 20b | 10 | ~3,300 | ~33,000 |
| Fact extraction after approval | 20b | 10 | ~1,500 | ~15,000 |
| Retries and edited-claim rechecks (about 20%) | 20b | 4 | ~3,000 | ~12,000 |
| **20b total** | | **26 / 100 per day** | | **~69,000 / 200,000 per day** |
| Draft (6 passages + 2 precedents ≈ 3,800 in, 2,000 max out) | 120b | 10 | ~5,800 | ~58,000 |
| Draft retries (about 20%) | 120b | 2 | ~5,800 | ~11,600 |
| Contradiction judgments that code couldn't settle | 120b | ~3 | ~3,000 | ~9,000 |
| **120b total** | | **15 / 100 per day** | | **~79,000 / 200,000 per day** |

What this means:

- **Daily tokens are the real limit, not requests.** About **2.5 letters a day**, limited by the 120b model. Requests are well below the cap.
- **Tokens per minute set the speed.** One draft uses about 5,800 of the 8,000 tokens allowed per minute, so drafting runs at about one question per minute. A 10-question letter takes about 10 to 12 minutes, and the UI shows job progress.
- The rule "prompt plus maximum output below 6,000 tokens" keeps every single call under the per-minute limit.
- The cache means re-running the same input costs nothing. Live evaluation across 50 or more questions will take several days of quota, so the eval runner has to resume after limits (planned for Phase 11).

## 6. Top 5 risks

| # | Risk | How I'll handle it |
|---|---|---|
| 1 | **Groq free-plan limits** make work slow, and live evaluation takes days | A shared limiter in Mongo, caching, cheap tasks on 20b, `waiting_for_quota` with a resume time, a resumable eval runner, and the fake client plus saved responses for all tests. The limits live in settings. |
| 2 | **Hallucinated answers, quotes, or numbers** | Strict schemas, then code checks of quotes (after normalizing whitespace) and numbers, then the LLM support check. Weak retrieval below a reranker score threshold returns `insufficient_evidence`. The planted unanswerable questions measure it. |
| 3 | **Prompt injection in uploaded documents** | Document text goes in delimited data blocks, with no tool use and no streaming. LLM output is data only and can't change status. A test document with hidden instructions has to be ignored. |
| 4 | **Damaging your existing databases** | Only the `ha_copilot` database is used, and Qdrant names always start with the prefix. Read-only startup checks, and nothing that drops a collection this app didn't create. Tests use a throwaway `ha_copilot_test_<random>` database and prefix, and refuse to run against the real names. |
| 5 | **Windows-specific breakage**: process cleanup, first-run model downloads, CPU speed of FastEmbed | A Python `dev.py` that kills the whole process tree, and a prefetch command that caches models into the project. Batched embedding, and a reranker limited to the top 30 candidates. Timing is measured in Phase 6. |

Other things I'll verify against the official docs when I reach them: whether Groq strict Structured Outputs works with `gpt-oss` models and the `reasoning_effort` parameter (Phase 4), the live response shape of the FDA CRL API (Phase 5), and the current FastEmbed model names for BM25 and the cross-encoder (Phase 6).
