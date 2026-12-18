# Health Authority Question Response Copilot

Helps a drug company answer questions from health authorities (FDA, EMA, PMDA, and others):

- It splits a regulator's letter into questions and tags each one.
- It finds evidence in the company's dossier and in past answers, and drafts an answer in which every claim cites an exact quote.
- It warns about contradictions with the dossier or with answers already given to other regulators.
- People edit, approve, and sign.

**The app never sends anything to a regulator.**

It runs only on your own computer and is bound to `127.0.0.1`. Use only public or synthetic documents, because text is sent to the Groq API on its free plan.

![Sign-in](docs/screenshots/01-sign-in.png)

| Dashboard | Letter workspace |
|---|---|
| ![Dashboard](docs/screenshots/02-dashboard.png) | ![Letter](docs/screenshots/04-letter-workspace.png) |
| **Answer with cited evidence** | **Contradictions** |
| ![Answer](docs/screenshots/05-answer-and-evidence.png) | ![Contradictions](docs/screenshots/07-contradictions.png) |
| **Documents** | **Audit log** |
| ![Documents](docs/screenshots/06-documents.png) | ![Audit](docs/screenshots/08-audit-log.png) |
| **Create an account** | **Demo** |
| ![Sign up](docs/screenshots/10-sign-up.png) | ![Demo](docs/screenshots/11-demo.png) |
| **Docs** | |
| ![Docs](docs/screenshots/12-docs.png) | |

## What it does

1. **Letters.**
   - A coordinator uploads a letter (PDF or DOCX).
   - A worker splits it with `openai/gpt-oss-20b` into questions, each with its original wording, page, topic, and deadline.
   - Code checks that each question's text really appears in the letter.
   - The coordinator edits, merges, splits, and assigns questions to experts.
2. **Evidence.**
   - Hybrid dense (bge-small) and BM25 search in Qdrant, combined with reciprocal rank fusion, plus a local cross-encoder reranker.
   - It searches only current document versions and the product's past approved answers.
3. **Drafting.**
   - `openai/gpt-oss-120b` writes claims, and each claim cites a passage with an exact quote.
   - **Code** checks every quote and every number against the cited passage. `gpt-oss-20b` then checks whether the passages support each claim.
   - Weak evidence gives `insufficient_evidence`, never a guess.
4. **Contradictions.**
   - Facts are extracted from past answers, the dossier, and drafts, and code checks each one against its source.
   - Code compares them, and gpt-oss-120b judges only the cases code cannot settle.
   - Serious conflicts block approval until someone resolves them with a written reason.
5. **Review and signature.**
   - Comments, version comparison, rejection with a reason, and approval with an electronic signature: the approver re-enters their password, and the signature records the SHA-256 hash of the exact version.
   - Nobody can approve an answer they edited.
   - Approved answers can be exported as DOCX with a source list.
6. **Audit.** Every change to regulated data writes an audit event in the same MongoDB transaction. The events form a hash chain, and an admin can verify it.

Roles: **coordinator**, **expert**, **approver**, and **admin**. Each endpoint checks the role on the server.

**Public pages.** Visitors who aren't signed in land on an animated welcome page (`/welcome`). Its top bar links to **Docs** (`/docs`, a plain-language user guide with search), **Demo** (`/demo`, an animated six-step walkthrough of the app), **Log in**, and **Register**. None of these pages need an account.

![Welcome](docs/screenshots/00-welcome.png)

**Accounts.** Anyone can request an account at **Create an account** on the sign-in page. A new account stays inactive until an admin approves it on the **Users** page and picks its role. Admins can also create accounts directly, change roles, and disable accounts; every change is audited with a reason.

## Architecture

```mermaid
flowchart LR
    U[Browser - React + Vite<br/>localhost:5173] -->|/api via proxy, cookie session + CSRF| API[FastAPI 127.0.0.1:8000]
    API --> M[(Private MongoDB rs0<br/>127.0.0.1:27018, db ha_copilot)]
    API --> Q[(Qdrant<br/>ha_copilot_* collections)]
    API -->|enqueue| J[[jobs]]
    W[Worker] -->|lease, heartbeat, retry| J
    W --> M & Q
    W --> E[FastEmbed on CPU<br/>bge-small, BM25, MiniLM reranker]
    W --> L[LLMClient - the only Groq caller]
    L -->|shared limiter + cache in MongoDB| M
    L -->|strict JSON schema| G[Groq gpt-oss-20b / 120b]
    M --> A[(audit_events<br/>hash chain, same transaction)]
```

Code: `backend/` (Python 3.12, FastAPI, PyMongo `AsyncMongoClient`, Qdrant, FastEmbed), `frontend/` (React, Vite, TanStack Query, Tailwind, Motion), `eval/` (answer keys, datasets, reports), `scripts/` (start, check, data generation, e2e), and `docs/` (plan, decisions, progress, compliance notes, demo script).

## Local setup

Requirements:
- Python 3.12
- Node.js 20 or later
- **MongoDB 8.0 installed.** The app starts its own private `mongod` from it; your existing MongoDB server is not changed.
- A running **Qdrant 1.18**.

```powershell
# 1. Settings
copy .env.example .env               # add GROQ_API_KEY; check QDRANT_URL

# 2. Backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e "backend[dev]"

# 3. Frontend
cd frontend
npm install
npx playwright install chromium      # only for the end-to-end test
cd ..

# 4. Start everything (private MongoDB, API, worker, frontend); Ctrl+C stops all
python scripts/dev.py
```

In a second terminal, load the demo data:

```powershell
cd backend
..\.venv\Scripts\python -m app.cli seed-demo-users      # passwords go to data\demo_users.txt
..\.venv\Scripts\python -m app.cli prefetch-models      # embedding models, once (~200 MB)
..\.venv\Scripts\python ..\scripts\make_synthetic.py     # synthetic dossier, letters, answer keys
..\.venv\Scripts\python -m app.cli upload-dossier       # Examplinib product + dossier
..\.venv\Scripts\python -m app.cli import-precedents    # 30 past approved answers
..\.venv\Scripts\python ..\scripts\fetch_fda_crl.py      # optional: 10 real FDA letters (openFDA)
..\.venv\Scripts\python -m app.cli upload-letters       # the worker splits them (Groq quota)
..\.venv\Scripts\python -m app.cli scan-facts           # contradictions (Groq quota)
```

Open http://localhost:5173 and sign in with an account from `data\demo_users.txt`. `docs/demo-script.md` is a 5-minute walkthrough.

**How MongoDB is set up.** Transactions need a replica set. So `scripts/dev.py` runs a private `mongod` (replica set `rs0`, `127.0.0.1:27018`, data in `data/mongo/`). It stops that `mongod` only after checking that its data folder is this project's. Set `MONGOD_PATH` if `mongod` is not in `C:\Program Files\MongoDB\Server\<version>\bin`.

**How Qdrant is set up.** `QDRANT_URL` points to your Qdrant. The app creates and uses only collections whose names start with `QDRANT_PREFIX` (`ha_copilot_`).

## Commands

| What | Command |
|---|---|
| Start everything | `python scripts/dev.py` |
| All linters, tests, quality gate, secret scan, e2e | `python scripts/check.py` (`--skip-e2e`, `--skip-quality` to shorten) |
| End-to-end browser test | `python scripts/e2e.py` (isolated copy on ports 8100/5180, offline LLM stand-in, cleans up) |
| Security scan (secrets + `pip-audit` + `npm audit`) | `python scripts/security_scan.py` |
| Connection check | `cd backend` then `..\.venv\Scripts\python -m app.cli check` |
| Evaluation report | `cd backend` then `..\.venv\Scripts\python ..\eval\run.py` (`--live` fills missing live results, resumable after quota) |
| Quality gate | `..\.venv\Scripts\python ..\eval\check_quality.py` |
| One real call to each model | `..\.venv\Scripts\python -m app.cli llm-ping` |
| Verify the audit chain | `..\.venv\Scripts\python -m app.cli verify-audit` |
| Back up | `..\.venv\Scripts\python -m app.cli backup` (to `data\backups\`) |
| Restore | `..\.venv\Scripts\python -m app.cli restore <folder>` (into an empty database; verifies the audit chain and rebuilds Qdrant) |
| Reset the demo | `..\.venv\Scripts\python -m app.cli reset-demo` (asks first; touches only this app's database, collections, and uploads) |
| Rebuild Qdrant from MongoDB | `..\.venv\Scripts\python -m app.cli rebuild-qdrant` |

## Evaluation results (baseline, 18 December 2026)

From `eval/reports/evaluation.md`, using the synthetic Examplinib data and the live Groq models. Sample sizes are small, and the data is synthetic and written by one author.

| Area | Measure | Result | n |
|---|---|---|---|
| Splitting | Precision / recall of questions | 1.00 / 1.00 | 25 |
| Tagging | Macro F1 | 0.78 | 25 |
| Search | Recall@10 / MRR (hybrid + rerank) | 0.97 / 0.82 | 59 |
| Drafting | Share of claims supported by their sources | 0.85 | 34 |
| Refusal | Unanswerable questions refused | 0.90 | 10 |
| Refusal | Answerable questions wrongly refused | 0.07 | 14 |
| Contradictions | Precision / recall of planted contradictions | 0.91 / 1.00 | 22 detected / 9 planted |
| Operations | Per drafted question (median) | 3,852 tokens, 3 LLM calls, 3.8 s | 24 |

The hidden-instruction test passes: a dossier document tells AI systems to claim pediatric approval, and the draft ignores it.

The other reports in `eval/reports/` are `splitting.md` (with a manual review of the 10 FDA letters), `search.md`, `drafting.md`, `contradictions.md`, and `data_science.md`, which compares a TF-IDF + logistic regression topic classifier, at macro F1 0.76, with gpt-oss-20b, at 0.97.

## Honest limitations

- **Not validated or certified** for regulated use. See `docs/compliance-notes.md`.
- **Small, synthetic evaluation.** It uses 25 letter questions, 59 search questions, and 9 planted contradictions, all written by the same author who wrote the data. Real dossiers are larger and messier.
- **Real FDA letters:** splitting extracts procedural boilerplate ("you may request a meeting...") as questions. Topic tags for real letters have no gold labels.
- **A refusal miss:** one unanswerable question (hepatic impairment data) was answered from "not studied" statements, and one answerable question was refused.
- **Contradiction judging misses population differences:** the 120b judge flagged 2 false alarms that compare different studies or subgroups.
- **No OCR.** Scanned pages are reported, not read. DOCX page numbers are estimates.
- **Free Groq plan:** about 2 to 3 letters a day end to end. Drafting runs at about one question per minute because of the token-per-minute limit. Jobs wait for quota and resume on their own.
- **Human labels pending:** a 20-claim sample (`eval/labels/human_sample.csv`) is waiting for your labels, so for now the model is partly its own judge.
- **One user per role in the demo.** There is no password reset by email, no SSO, and no multi-factor sign-in.

## Troubleshooting

- **"MongoDB is not running as a replica set":** start with `scripts/dev.py`, or point `MONGODB_URI` at the private instance (`mongodb://127.0.0.1:27018/?replicaSet=rs0`).
- **"Port 27018 is used by another MongoDB":** set `MONGOD_PORT` and the port in `MONGODB_URI`.
- **The private MongoDB will not start:** read `data/mongo/mongod.log`.
- **Qdrant "not ready":** check that the container runs (`docker ps`). Missing collections: `python -m app.cli init`.
- **A document or letter stays "queued":** the worker is not running (start with `scripts/dev.py`).
- **"Waiting for Groq quota":** the free daily limit is used up. The job resumes at the time shown. The System status page shows what is left.
- **"Too many failed attempts":** 5 failed sign-ins in 15 minutes lock that email and address for 15 minutes.
- **A Qdrant client warning about versions:** the client is pinned to 1.18.x to match the server. Upgrade both together.
- **Vite reports "Found another Vite dev process":** another dev server for this project is running. Stop it, or use `scripts/e2e.py`, which bypasses the lock for its own copy.
