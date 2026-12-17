# Health Authority Question Response Copilot

Helps a drug company answer questions from health authorities (FDA, EMA, and others). It splits a regulator's letter into questions, finds evidence, drafts cited answers, warns about contradictions, and lets people approve and sign. **It never sends anything to a regulator.**

Runs only on your own computer. Use only public or synthetic documents: text is sent to the Groq API.

Status: Phase 3 (document upload and indexing). See `docs/progress.md`.

## Requirements

- Windows, macOS, or Linux
- Python 3.12
- Node.js 20 or later
- MongoDB 8.0 installed. The app starts **its own private `mongod`** from that installation, so your existing MongoDB server is not changed.
- A running Qdrant 1.18 server

## Local setup

```powershell
# 1. Settings
copy .env.example .env          # then put your GROQ_API_KEY in .env

# 2. Set up the backend (from the project folder)
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -e "backend[dev]"

# 3. Set up the frontend
cd frontend
npm install
cd ..
```

On macOS or Linux, use `python3.12 -m venv .venv` and `.venv/bin/python` instead.

### How MongoDB is set up

Transactions need MongoDB to run as a replica set. Instead of changing your existing MongoDB server, `scripts/dev.py` starts a second `mongod` from your installed MongoDB:

- one-node replica set `rs0` on `127.0.0.1:27018`
- data in `data/mongo/` inside this project (ignored by git)
- started with the app and stopped cleanly when you press Ctrl+C. It is stopped only after its data folder is confirmed to be this project's, so your own MongoDB is never stopped.

If `mongod` isn't in `C:\Program Files\MongoDB\Server\<version>\bin`, set `MONGOD_PATH` in `.env`. You can also manage it by hand:

```powershell
python scripts/mongo_local.py start | status | stop
```

### How Qdrant is set up

`QDRANT_URL` points to an existing Qdrant server (by default the shared container on `127.0.0.1:6343`). The app creates and uses only collections whose names start with `QDRANT_PREFIX` (`ha_copilot_`). The Python client is pinned to 1.18.x to match the server version.

## Commands

| What | Command (from the project folder) |
|---|---|
| Start everything (MongoDB, API, worker, frontend) | `python scripts/dev.py`, then open http://localhost:5173. Ctrl+C stops everything. |
| All linters and tests | `python scripts/check.py` |
| Connection check (read-only) | `cd backend` then `..\.venv\Scripts\python -m app.cli check` |
| Create indexes and Qdrant collections | `cd backend` then `..\.venv\Scripts\python -m app.cli init` (the API also does this at startup) |
| Private MongoDB | `python scripts/mongo_local.py start` / `status` / `stop` |
| Create demo users (one per role) | `cd backend` then `..\.venv\Scripts\python -m app.cli seed-demo-users`. Passwords go to `data/demo_users.txt` (ignored by git). Add `--reset-passwords` to rotate them. |
| Generate the synthetic dossier | `python scripts/make_synthetic.py` |
| Load the dossier into the app | `cd backend` then `..\.venv\Scripts\python -m app.cli upload-dossier` (the worker indexes it; watch **Documents**) |
| Download embedding models (about 100 MB, once) | `cd backend` then `..\.venv\Scripts\python -m app.cli prefetch-models` |
| Rebuild Qdrant from MongoDB | `cd backend` then `..\.venv\Scripts\python -m app.cli rebuild-qdrant` |
| Verify the audit trail | `cd backend` then `..\.venv\Scripts\python -m app.cli verify-audit` (or **Audit log → Verify chain** as admin) |

Addresses:
- App: http://localhost:5173
- API: http://127.0.0.1:8000, with API docs at `/docs`
- Health: `/health/live` and `/health/ready`

## Signing in and roles

The app starts empty. Run `seed-demo-users` once, then sign in at http://localhost:5173 with an account from `data/demo_users.txt`.

| Role | Can |
|---|---|
| Coordinator | upload letters and documents, edit and assign questions, export |
| Expert | generate and edit drafts, submit them, resolve conflicts, comment |
| Approver | approve, reject, sign, resolve conflicts, comment, export |
| Admin | manage users, read and verify the audit log |

How sessions work:
- They expire after 30 minutes of inactivity, and after 8 hours in any case.
- The session cookie is HttpOnly and SameSite=Strict. Its Secure flag is off for local http; set `COOKIE_SECURE=true` if you serve the app over https.
- Every change request needs the CSRF token, and requests from other sites are refused.

How the audit trail works:
- Every change to regulated data, including sign-ins and failed sign-ins, writes an audit event in the same database transaction as the change.
- Each event links to the hash of the event before it, so editing, deleting, or inserting an event is detected.

## Documents and indexing

Coordinators upload PDF and DOCX files on the **Documents** page, or load the synthetic dossier with `upload-dossier`. Each upload goes through these steps:

1. **Checks:**
   - The file must be 25 MB or smaller.
   - The extension, the declared type, and the file's actual content must agree.
   - The file is refused if it is encrypted, if it contains PDF JavaScript, launch actions, or embedded files, or if it is a DOCX with macros or a suspicious compression ratio (a zip bomb).
2. **Duplicates and versions:**
   - Uploading the exact same file again is refused, with a link to the existing copy.
   - A different file with the same title becomes a new version. It replaces the old version as "current" only once it has been indexed.
3. **Indexing by the worker:**
   - It extracts text with page numbers, headings, and tables, and reports pages that have no text (scanned) instead of skipping them silently.
   - It splits the text into sections of about 350 tokens, keeping each table together with its heading.
   - It stores the passages in MongoDB and indexes them in Qdrant, with dense bge-small vectors and BM25 vectors computed locally by FastEmbed.
4. **Crash recovery:** if the worker is killed, its job's lease expires after 60 seconds and the next worker redoes the job. Indexing can safely run more than once, so nothing is lost or duplicated.

DOCX files have no fixed pages, so their page numbers are estimated from page breaks and marked as estimated.

## Troubleshooting

- **"MongoDB is not running as a replica set"**: `MONGODB_URI` points to a standalone server. Use the default `mongodb://127.0.0.1:27018/?replicaSet=rs0` and start the app with `scripts/dev.py`.
- **"Port 27018 is used by another MongoDB"**: set `MONGOD_PORT` and the port in `MONGODB_URI` to a free port.
- **The private MongoDB won't start**: read `data/mongo/mongod.log`.
- **Qdrant shows "not ready"**: make sure the Qdrant container is running (`docker ps`). If collections are missing, run `python -m app.cli init`.
- **Port 5173 or 8000 is in use**: stop the other program. The app uses fixed ports.
- **A document stays "queued"**: the worker is not running. Start everything with `scripts/dev.py`. The first document processed after a fresh install downloads the embedding models (about 100 MB); run `prefetch-models` beforehand to avoid that wait.
- **A document failed**: open it on the Documents page to see why (for example "No text could be extracted ... run OCR on it first").
