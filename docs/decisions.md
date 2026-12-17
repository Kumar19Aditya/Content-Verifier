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
