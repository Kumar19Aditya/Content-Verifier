# Progress

Current phase: **Phase 1: Foundation (complete, waiting for "next")**

- [x] Phase 0: Plan (approved 2026-12-17; MongoDB = private mongod, Qdrant = shared citelens container)
- [x] Phase 1: Foundation
- [ ] Phase 2: Login, roles, and audit trail
- [ ] Phase 3: Document upload and indexing
- [ ] Phase 4: Groq client
- [ ] Phase 5: Letter splitting
- [ ] Phase 6: Evidence search
- [ ] Phase 7: Cited drafting
- [ ] Phase 8: Contradiction warnings
- [ ] Phase 9: Review, approval, and signature
- [ ] Phase 10: Dashboard and data science
- [ ] Phase 11: Evaluation
- [ ] Phase 12: Local polish and demo

## Log

- 2026-12-17: Inspected folder (only spec files). Initialized git, added `.gitignore` and `.env`. Wrote plan.
- 2026-12-17: Plan approved. Phase 1 built: backend (settings, JSON logs, request IDs, error shape, Mongo and Qdrant connections, indexes, health endpoints, CLI, worker shell), private mongod launcher, React shell, `scripts/dev.py`, `scripts/check.py`. All checks pass.

## Phase 1 "Done when"

- [x] One command starts everything: `python scripts/dev.py` (tested: starts mongod, API, worker, and Vite; a stop signal shuts all down with exit code 0 and frees ports 8000, 5173, and 27018; the user's MongoDB on 27017 stays up)
- [x] The app opens at http://localhost:5173 (HTTP 200 checked, including the `/status` route)
- [x] The readiness check reports both databases (`/health/ready` through the frontend proxy: status ready, MongoDB transactions true, Qdrant collections present)
- [x] All local checks pass (`python scripts/check.py`: 9/9 PASS)
