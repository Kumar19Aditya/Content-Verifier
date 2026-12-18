# Compliance notes: 21 CFR Part 11 ideas

> **This application is not validated and is not certified as compliant with 21 CFR Part 11, EU GMP Annex 11, or any other regulation.** It is a local prototype that uses synthetic and public data. These notes show how its features relate to the *ideas* in Part 11. They are not a compliance assessment. Using it for real regulated work would need computer system validation (for example GAMP 5), procedures, training, vendor qualification, and an assessment by your quality organisation.

| Part 11 idea | Section | What the app does | Gaps |
|---|---|---|---|
| Validation | 11.10(a) | Automated tests (unit, integration, and a Playwright end-to-end journey); an evaluation harness with a baseline and a quality gate; documented design decisions | No formal validation plan, requirements traceability, IQ/OQ/PQ, or change control |
| Accurate and complete copies | 11.10(b) | DOCX export of approved answers with their sources, signature lines, and content hashes; original files downloadable; JSON-lines backups | No PDF/A export; no export of complete audit records per answer |
| Protection of records | 11.10(c) | MongoDB is the source of truth; drafts are immutable versions; backup and restore with hash-checked files; restore verifies the audit chain | Backups are not encrypted; there are no retention or archiving rules |
| Limited system access | 11.10(d) | Argon2 passwords; server-side sessions with idle and absolute timeouts; HttpOnly SameSite cookies; CSRF protection; bound to 127.0.0.1; rate-limited sign-in | No SSO, MFA, password expiry, or account lockout policy beyond the rate limit |
| Audit trails | 11.10(e) | Every change to regulated data writes an append-only event (who, what, when in UTC, old value, new value, reason) **in the same transaction** as the change. Events are hash-chained, and `verify-audit` detects edits, deletions, and insertions | The chain is not anchored outside the database; an attacker with database access could rebuild the whole chain; no time-stamping authority |
| Operational checks (sequencing) | 11.10(f) | A server-side status machine: new → assigned → drafting → in_review → pending_approval → approved, with rejection back to review | Steps are not configurable |
| Authority checks | 11.10(g) | One permission table, enforced on every endpoint (a test proves every route declares a rule); the LLM cannot change a status, approve, or sign | Roles are fixed (four), with no delegation |
| Device checks | 11.10(h) | Not applicable (local single-user deployment) | |
| Training | 11.10(i) | README and demo script | No training records |
| Written policies and accountability | 11.10(j) | Signature meanings are stated ("I approve this answer as the company's response...") | No signed policy that holds people accountable for electronic signatures |
| Documentation controls | 11.10(k) | Git history; versioned prompts; decision log | No controlled-document system |
| Signature manifestation | 11.50 | Each signature shows the signer's printed name, the date and time (UTC), and the meaning, in the app and in the export | |
| Signature/record linking | 11.70 | The signature stores the SHA-256 content hash of the exact version signed and its own hash. A correction creates a new version, and the signed version is never changed | |
| Signature components | 11.200 | The signer re-enters their password at signing (together with their session identity), and repeated wrong passwords are rate-limited | No second distinct component for non-continuous sessions; no biometrics |
| Uniqueness of signatures | 11.100 | Users are unique by email; accounts are deactivated, not deleted | No identity verification process |

## LLM-specific controls (beyond Part 11)

- **Uploaded text is treated as data.** It is wrapped in delimited blocks, tested against hidden instructions in documents, and the output schemas contain no fields that change workflow state.
- **Citations and numbers are checked by code,** not by the model. Weak evidence produces `insufficient_evidence`.
- **LLM calls are logged without document text,** recording model, prompt version, tokens, latency, and outcome, and their results are cached.
- **Only synthetic and public data may be used with the free API.** This is shown on the upload screens and in the header.
