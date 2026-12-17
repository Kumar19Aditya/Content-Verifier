# Health Authority Question Response Copilot

Helps a drug company answer questions from health authorities (FDA, EMA, and others). It splits a regulator's letter into questions, finds evidence, drafts cited answers, warns about contradictions, and lets people approve and sign. **It never sends anything to a regulator.**

Runs only on your own computer. Use only public or synthetic documents: text is sent to the Groq API.

Status: Phase 1 (foundation). See `docs/progress.md`.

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

Addresses:
- App: http://localhost:5173
- API: http://127.0.0.1:8000, with API docs at `/docs`
- Health: `/health/live` and `/health/ready`

## Troubleshooting

- **"MongoDB is not running as a replica set"**: `MONGODB_URI` points to a standalone server. Use the default `mongodb://127.0.0.1:27018/?replicaSet=rs0` and start the app with `scripts/dev.py`.
- **"Port 27018 is used by another MongoDB"**: set `MONGOD_PORT` and the port in `MONGODB_URI` to a free port.
- **The private MongoDB won't start**: read `data/mongo/mongod.log`.
- **Qdrant shows "not ready"**: make sure the Qdrant container is running (`docker ps`). If collections are missing, run `python -m app.cli init`.
- **Port 5173 or 8000 is in use**: stop the other program. The app uses fixed ports.
