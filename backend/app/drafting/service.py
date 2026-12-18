"""Cited drafting.

1. Evidence: the best passages from current dossier versions (Phase 6). If evidence is weak,
   code writes an `insufficient_evidence` draft without calling the LLM.
2. Draft: gpt-oss-120b writes claims, each citing a passage with an exact quote. Passages
   are added best-first until the per-call budget is reached; a passage is never cut.
3. Code checks every quote and every number against the cited passages.
4. gpt-oss-20b judges whether the cited passages support each claim.
5. The draft is saved as a new immutable version (content hash), audited.

Edits by people create a new version; claims whose text or citations changed are checked
again (code at once, support check by a job).
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from bson import ObjectId
from pymongo.asynchronous.client_session import AsyncClientSession

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.db.mongo import Document
from app.documents.model import count_tokens
from app.drafting.checks import ClaimCheck, check_claim, claim_status
from app.drafting.schemas import DraftOutput, SupportOutput
from app.errors import AppError
from app.jobs.queue import Job, JobQueue
from app.jobs.runner import JobContext, PermanentJobError
from app.llm.client import TASKS, LLMClient, Task, build_llm_client
from app.llm.prompts import load_prompt
from app.resources import Resources
from app.search.embeddings import Embedder
from app.search.retrieval import Hit, gather_evidence
from app.workflow import ARCHIVED, parse_question_id, transition_in_session

DRAFT_JOB = "draft.generate"
RECHECK_JOB = "draft.recheck"
SYSTEM = Actor.system("worker")
PROMPT_OVERHEAD = 700  # system prompt, rules, labels


def content_hash(draft: Document) -> str:
    content = {
        "question_id": draft["question_id"],
        "version": draft["version"],
        "answer_status": draft["answer_status"],
        "claims": [
            {
                "text": c["text"],
                "citations": [
                    {"chunk_id": x["chunk_id"], "quote": x["quote"]} for x in c["citations"]
                ],
            }
            for c in draft["claims"]
        ],
        "missing_information": draft["missing_information"],
    }
    encoded = json.dumps(content, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def render_passages(hits: list[Hit], budget: int) -> tuple[str, list[Hit]]:
    """Add whole passages best-first while they fit in `budget` tokens."""
    blocks: list[str] = []
    used: list[Hit] = []
    total = 0
    for hit in hits:
        r = hit.record
        block = (
            f"[chunk_id: {r['_id']}] {r['title']} (version {r['version']}, page "
            f"{r['page_start']}) - {' > '.join(r.get('section_path', []))}\n{r['text']}"
        )
        size = count_tokens(block) + 5
        if total + size > budget:
            continue  # lower-ranked passages are dropped first; never cut a passage
        blocks.append(block)
        used.append(hit)
        total += size
    return "\n\n".join(blocks), used


def render_precedents(hits: list[Hit], budget: int) -> str:
    out, total = [], 0
    for hit in hits:
        r = hit.record
        block = (
            f"- To {r['regulator']} ({r.get('answered_on')}): Q: {r['question']} A: {r['answer']}"
        )
        size = count_tokens(block)
        if total + size > budget:
            break
        out.append(block)
        total += size
    return "\n".join(out) or "(none)"


async def _chunks_by_id(res: Resources, ids: list[str]) -> dict[str, Document]:
    return {c["_id"]: c async for c in res.db["chunks"].find({"_id": {"$in": ids}})}


def _citation_record(citation: dict[str, str], chunks: dict[str, Document]) -> dict[str, Any]:
    chunk = chunks.get(citation["chunk_id"], {})
    return {
        "chunk_id": citation["chunk_id"],
        "quote": citation["quote"],
        "document_id": chunk.get("document_id"),
        "title": chunk.get("title"),
        "version": chunk.get("version"),
        "page": chunk.get("page_start"),
    }


def build_claims(raw: list[dict[str, Any]], chunks: dict[str, Document]) -> list[Document]:
    passages = {cid: c["text"] for cid, c in chunks.items()}
    claims = []
    for i, claim in enumerate(raw, start=1):
        citations = [{"chunk_id": x["chunk_id"], "quote": x["quote"]} for x in claim["citations"]]
        check = check_claim(claim["text"], citations, passages)
        support = claim.get("support")
        claims.append(
            {
                "id": f"c{i}",
                "text": claim["text"],
                "citations": [_citation_record(x, chunks) for x in citations],
                "check": check.__dict__,
                "support": support,
                "status": claim_status(check, support["verdict"] if support else None),
            }
        )
    return claims


async def support_check(
    client: LLMClient, claims: list[Document], chunks: dict[str, Document], context: dict[str, Any]
) -> dict[str, dict[str, Any]]:
    """Ask gpt-oss-20b whether each claim is supported by its cited passages. Only claims that
    passed the quote check are sent."""
    eligible = [c for c in claims if c["check"]["quote_ok"]]
    if not eligible:
        return {}
    prompt = load_prompt("check_support", 1)
    budget = 6_000 - TASKS[Task.CHECK_SUPPORT].max_output_tokens - PROMPT_OVERHEAD
    blocks, total, sent = [], 0, []
    for claim in eligible:
        cited = "\n".join(
            f"  [{x['chunk_id']}] {chunks[x['chunk_id']]['text']}"
            for x in claim["citations"]
            if x["chunk_id"] in chunks
        )
        block = f"Claim {claim['id']}: {claim['text']}\nCited passages:\n{cited}"
        if total + count_tokens(block) > budget:
            continue  # left unchecked: shown as needs review
        blocks.append(block)
        sent.append(claim["id"])
        total += count_tokens(block)
    if not blocks:
        return {}
    result = await client.run(
        Task.CHECK_SUPPORT,
        prompt,
        SupportOutput,
        data={"claims": "\n\n".join(blocks)},
        context=context,
    )
    return {
        v.claim_id: {"verdict": v.verdict, "note": v.note}
        for v in result.output.verdicts
        if v.claim_id in sent
    }


async def _next_version(
    res: Resources, question_id: str, session: AsyncClientSession | None = None
) -> int:
    last = await res.db["drafts"].find_one(
        {"question_id": question_id}, sort=[("version", -1)], session=session
    )
    return int(last["version"]) + 1 if last else 1


CONFLICTS_JOB = "draft.conflicts"


async def enqueue_conflict_check(res: Resources, draft: Document) -> None:
    """Answered drafts are compared with past answers and the dossier (Phase 8)."""
    if draft["answer_status"] != "answered" or not draft["claims"]:
        return
    queue = JobQueue(
        res.db,
        lease_seconds=res.settings.job_lease_seconds,
        max_attempts=res.settings.job_max_attempts,
        retry_base_seconds=res.settings.job_retry_base_seconds,
    )
    await queue.enqueue(
        CONFLICTS_JOB, {"draft_id": str(draft["_id"])}, ref_type="draft", ref_id=str(draft["_id"])
    )


async def store_draft(res: Resources, actor: Actor, draft: Document) -> Document:
    async def work(session: AsyncClientSession) -> Document:
        draft["version"] = await _next_version(res, draft["question_id"], session)
        draft["content_hash"] = content_hash(draft)
        await res.db["drafts"].insert_one(draft, session=session)
        await res.db["questions"].update_one(
            {"_id": ObjectId(draft["question_id"])},
            {
                "$set": {
                    "latest_draft_id": str(draft["_id"]),
                    "latest_draft_version": draft["version"],
                    "updated_at": utc_now_ms(),
                }
            },
            session=session,
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="draft.create",
            entity_type="draft",
            entity_id=str(draft["_id"]),
            new={
                "question_id": draft["question_id"],
                "version": draft["version"],
                "source": draft["source"],
                "answer_status": draft["answer_status"],
                "claims": len(draft["claims"]),
                "content_hash": draft["content_hash"],
            },
        )
        return draft

    stored = await audited_transaction(res.mongo, work)
    await enqueue_conflict_check(res, stored)
    return stored


async def generate_draft(
    res: Resources, client: LLMClient, embedder: Embedder, question: Document, progress: Any = None
) -> Document:
    qid = str(question["_id"])
    if progress:
        await progress("searching")
    evidence = await gather_evidence(res, embedder, question["text"], question["product_id"])
    base: Document = {
        "_id": ObjectId(),
        "question_id": qid,
        "letter_id": question["letter_id"],
        "product_id": question["product_id"],
        "created_by": SYSTEM.email,
        "created_by_id": None,
        "created_at": utc_now_ms(),
        "based_on": question.get("latest_draft_id"),
        "evidence": {
            "chunk_ids": [h.record["_id"] for h in evidence.passages],
            "best_score": evidence.best_score,
            "weak": evidence.weak,
        },
    }
    if evidence.weak or not evidence.passages:
        best_text = f"{evidence.best_score:.2f}" if evidence.best_score is not None else "n/a"
        return await store_draft(
            res,
            SYSTEM,
            {
                **base,
                "source": "code",
                "answer_status": "insufficient_evidence",
                "claims": [],
                "missing_information": [
                    "No passage in the current dossier matches this question closely enough "
                    f"(best reranker score {best_text} < {res.settings.evidence_min_score})."
                ],
                "model": None,
                "prompt": None,
            },
        )

    budget = res.settings.llm_max_call_tokens - TASKS[Task.DRAFT_ANSWER].max_output_tokens
    budget -= PROMPT_OVERHEAD + count_tokens(question["text"])
    precedent_text = render_precedents(evidence.precedents, budget // 4)
    passages_text, used = render_passages(evidence.passages, budget - count_tokens(precedent_text))
    if progress:
        await progress("drafting")
    result = await client.run(
        Task.DRAFT_ANSWER,
        load_prompt("draft_answer", 1),
        DraftOutput,
        values={"regulator": question["regulator"], "country": question["country"]},
        data={
            "question": question["text"],
            "passages": passages_text,
            "precedents": precedent_text,
        },
        context={"question_id": qid},
    )
    output = result.output
    chunks = {h.record["_id"]: h.record for h in used}
    raw = [c.model_dump() for c in output.claims] if output.answer_status == "answered" else []
    claims = build_claims(raw, chunks)
    if claims:
        if progress:
            await progress("checking")
        verdicts = await support_check(client, claims, chunks, {"question_id": qid})
        with_support = [
            {**raw_claim, "support": verdicts.get(claim["id"])}
            for claim, raw_claim in zip(claims, claims_raw(claims), strict=True)
        ]
        claims = build_claims(with_support, chunks)
    return await store_draft(
        res,
        SYSTEM,
        {
            **base,
            "source": "llm",
            "answer_status": output.answer_status,
            "claims": claims,
            "missing_information": output.missing_information,
            "model": result.model,
            "prompt": result.prompt_id,
            "evidence": {**base["evidence"], "used_chunk_ids": list(chunks)},
        },
    )


def claims_raw(claims: list[Document]) -> list[dict[str, Any]]:
    return [
        {
            "text": c["text"],
            "citations": [{"chunk_id": x["chunk_id"], "quote": x["quote"]} for x in c["citations"]],
            "support": c.get("support"),
        }
        for c in claims
    ]


# ---- Requests from people -------------------------------------------------------------


async def _question(
    res: Resources, question_id: str, session: AsyncClientSession | None = None
) -> Document:
    q = await res.db["questions"].find_one({"_id": parse_question_id(question_id)}, session=session)
    if q is None or q["status"] in ARCHIVED:
        raise AppError(404, "not_found", "Question not found.")
    return q


def _require_assignee(question: Document, actor: Actor) -> None:
    if question.get("assignee_id") != actor.id:
        raise AppError(403, "not_assignee", "Only the assigned expert can draft this answer.")


async def request_draft(res: Resources, queue: JobQueue, actor: Actor, question_id: str) -> str:
    if await queue.active_for("question", question_id):
        raise AppError(409, "already_drafting", "A draft is already being prepared.")

    async def work(session: AsyncClientSession) -> str:
        question = await _question(res, question_id, session)
        _require_assignee(question, actor)
        if question["status"] == "assigned":
            await transition_in_session(res, session, actor, question, "drafting", None)
        elif question["status"] not in ("drafting", "in_review"):
            raise AppError(
                409,
                "not_draftable",
                "New drafts can be generated while the question is assigned, "
                "drafting, or in review.",
            )
        job_id = await queue.enqueue(
            DRAFT_JOB,
            {"question_id": question_id},
            ref_type="question",
            ref_id=question_id,
            session=session,
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="draft.request",
            entity_type="question",
            entity_id=question_id,
            new={"job_id": job_id},
        )
        return job_id

    return await audited_transaction(res.mongo, work)


async def save_edited_draft(
    res: Resources,
    queue: JobQueue,
    actor: Actor,
    question_id: str,
    *,
    answer_status: str,
    claims: list[dict[str, Any]],
    missing_information: list[str],
) -> Document:
    question = await _question(res, question_id)
    _require_assignee(question, actor)
    if question["status"] not in ("drafting", "in_review", "approved"):
        raise AppError(409, "not_editable", "This answer cannot be edited now.")
    previous = None
    if question.get("latest_draft_id"):
        previous = await res.db["drafts"].find_one({"_id": ObjectId(question["latest_draft_id"])})
    old = {c["text"]: c for c in (previous or {}).get("claims", [])}
    cited_ids = sorted({x["chunk_id"] for c in claims for x in c["citations"]})
    chunks = await _chunks_by_id(res, cited_ids)
    carried = []
    for claim in claims:
        before = old.get(claim["text"])
        same = before is not None and [
            (x["chunk_id"], x["quote"]) for x in before["citations"]
        ] == [(x["chunk_id"], x["quote"]) for x in claim["citations"]]
        carried.append({**claim, "support": before.get("support") if same and before else None})
    built = build_claims(carried, chunks)
    if answer_status == "answered" and not built:
        raise AppError(422, "validation_error", "An answer needs at least one claim.")
    draft: Document = {
        "_id": ObjectId(),
        "question_id": question_id,
        "letter_id": question["letter_id"],
        "product_id": question["product_id"],
        "created_by": actor.email,
        "created_by_id": actor.id,
        "created_at": utc_now_ms(),
        "based_on": question.get("latest_draft_id"),
        "source": "edit",
        "answer_status": answer_status,
        "claims": built,
        "missing_information": [m for m in missing_information if m.strip()],
        "model": None,
        "prompt": None,
        "evidence": (previous or {}).get("evidence", {}),
    }
    if question["status"] == "approved":
        # A correction to an approved answer: back to review, as a new version.
        async def reopen(session: AsyncClientSession) -> None:
            q = await _question(res, question_id, session)
            await transition_in_session(
                res, session, actor, q, "in_review", "Correction to an approved answer"
            )

        await audited_transaction(res.mongo, reopen)
    stored = await store_draft(res, actor, draft)
    if any(c["support"] is None and c["check"]["quote_ok"] for c in built):
        await queue.enqueue(
            RECHECK_JOB,
            {"draft_id": str(stored["_id"])},
            ref_type="draft",
            ref_id=str(stored["_id"]),
        )
    return stored


async def recheck_draft(res: Resources, client: LLMClient, draft_id: str) -> dict[str, Any]:
    draft = await res.db["drafts"].find_one({"_id": ObjectId(draft_id)})
    if draft is None:
        raise PermanentJobError("Draft not found.")
    pending = [c for c in draft["claims"] if c.get("support") is None]
    chunks = await _chunks_by_id(
        res, sorted({x["chunk_id"] for c in pending for x in c["citations"]})
    )
    verdicts = await support_check(client, pending, chunks, {"draft_id": draft_id})
    claims = []
    for c in draft["claims"]:
        support = verdicts.get(c["id"], c.get("support"))
        check = ClaimCheck(**c["check"])
        claims.append(
            {
                **c,
                "support": support,
                "status": claim_status(check, support["verdict"] if support else None),
            }
        )

    async def work(session: AsyncClientSession) -> None:
        # Only check annotations change; the draft's content (and hash) stays the same.
        await res.db["drafts"].update_one(
            {"_id": draft["_id"]}, {"$set": {"claims": claims}}, session=session
        )
        await record_event(
            res.db,
            session,
            actor=SYSTEM,
            action="draft.checked",
            entity_type="draft",
            entity_id=draft_id,
            new={"rechecked_claims": sorted(verdicts)},
        )

    await audited_transaction(res.mongo, work)
    return {"rechecked": len(verdicts)}


# ---- Job handlers ---------------------------------------------------------------------


class _LLMHandler:
    def __init__(self, client_factory: Any = None) -> None:
        self.client_factory = client_factory

    def client(self, res: Resources) -> LLMClient:
        if self.client_factory is not None:
            made: LLMClient = self.client_factory(res)
            return made
        return build_llm_client(res.db, res.settings)

    async def on_failed(self, res: Resources, job: Job, error: str) -> None:
        return None


class DraftHandler(_LLMHandler):
    async def run(self, ctx: JobContext) -> dict[str, Any]:
        question = await _question(ctx.res, ctx.job.payload["question_id"])
        draft = await generate_draft(
            ctx.res, self.client(ctx.res), ctx.embedder, question, ctx.progress
        )
        return {
            "draft_id": str(draft["_id"]),
            "version": draft["version"],
            "answer_status": draft["answer_status"],
        }


class RecheckHandler(_LLMHandler):
    async def run(self, ctx: JobContext) -> dict[str, Any]:
        return await recheck_draft(ctx.res, self.client(ctx.res), ctx.job.payload["draft_id"])


def draft_public(d: Document) -> dict[str, Any]:
    keys = (
        "question_id",
        "version",
        "source",
        "answer_status",
        "claims",
        "missing_information",
        "model",
        "prompt",
        "created_by",
        "created_by_id",
        "created_at",
        "based_on",
        "content_hash",
        "evidence",
    )
    return {"id": str(d["_id"]), **{k: d.get(k) for k in keys}}
