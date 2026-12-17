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
