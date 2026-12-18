"""Review, approval with electronic signature, rejection, comments, version comparison,
and export of a letter's approved answers.

Approval rules (enforced here, on the server):
- The question must be pending approval, and the approver must approve the latest version.
- Nobody may approve an answer they edited (created any version of).
- No claim of the version may be unsupported.
- No open critical or major contradiction may be linked to the question.
- The approver re-enters their password. The signature records name, time, meaning, and the
  SHA-256 hash of the exact version signed, and is written in the same transaction as the
  status change and both audit events.
Approved versions never change; a correction creates a new version (see drafting).
"""

from __future__ import annotations

import difflib
import hashlib
import io
from datetime import UTC
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.auth.passwords import verify_password
from app.auth.ratelimit import check_allowed, record_failure
from app.conflicts.service import SCAN_JOB, blocking_conflicts
from app.db.mongo import Document
from app.errors import AppError
from app.jobs.queue import JobQueue
from app.precedents import index_precedents
from app.resources import Resources
from app.search.embeddings import get_embedder
from app.workflow import ARCHIVED, parse_question_id, transition_in_session

MEANINGS = {
    "approval": "I approve this answer as the company's response to the regulator.",
    "review": "I have reviewed this answer and its sources.",
}


def _oid(value: str, what: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", f"{what} not found.") from exc


async def approval_blockers(
    res: Resources, actor: Actor, question: Document, session: AsyncClientSession | None = None
) -> list[str]:
    blockers: list[str] = []
    qid = str(question["_id"])
    if question["status"] != "pending_approval":
        blockers.append("The question is not pending approval.")
    latest_id = question.get("latest_draft_id")
    draft = (
        await res.db["drafts"].find_one({"_id": ObjectId(latest_id)}, session=session)
        if latest_id
        else None
    )
    if draft is None:
        blockers.append("There is no draft to approve.")
    else:
        unsupported = [c["id"] for c in draft["claims"] if c["status"] == "unsupported"]
        if unsupported:
            blockers.append(f"Claims {', '.join(unsupported)} are unsupported by their sources.")
    if actor.id and await res.db["drafts"].find_one(
        {"question_id": qid, "created_by_id": actor.id}, session=session
    ):
        blockers.append("You edited this answer, so you cannot approve it.")
    serious = await blocking_conflicts(res, qid, session)
    if serious:
        blockers.append(f"{len(serious)} serious contradiction(s) must be resolved first.")
    return blockers


async def approve_and_sign(
    res: Resources,
    actor: Actor,
    question_id: str,
    draft_id: str,
    password: str,
    meaning: str,
) -> Document:
    if meaning not in MEANINGS:
        raise AppError(422, "validation_error", "Unknown signature meaning.")
    user = await res.db["users"].find_one({"_id": _oid(actor.id or "", "User")})
    s = res.settings
    await check_allowed(
        res.db, actor.email, "signature", s.login_max_failures, s.login_window_minutes
    )
    if user is None or not verify_password(user.get("password_hash"), password):
        await record_failure(res.db, actor.email, "signature", s.login_window_minutes)
        raise AppError(
            401,
            "invalid_signature_password",
            "The password is not correct. The answer was not approved.",
        )
    qoid = parse_question_id(question_id)

    async def work(session: AsyncClientSession) -> Document:
        question = await res.db["questions"].find_one({"_id": qoid}, session=session)
        if question is None or question["status"] in ARCHIVED:
            raise AppError(404, "not_found", "Question not found.")
        if question.get("latest_draft_id") != draft_id:
            raise AppError(
                409,
                "not_latest_version",
                "Only the latest version can be approved. Reload the page.",
            )
        blockers = await approval_blockers(res, actor, question, session)
        if blockers:
            raise AppError(409, "approval_blocked", " ".join(blockers), {"blockers": blockers})
        draft = await res.db["drafts"].find_one({"_id": ObjectId(draft_id)}, session=session)
        assert draft is not None
        signed_at = utc_now_ms()
        material = f"{draft['content_hash']}|{user['_id']}|{signed_at.isoformat()}|{meaning}"
        signature = {
            "_id": ObjectId(),
            "question_id": question_id,
            "draft_id": draft_id,
            "draft_version": draft["version"],
            "content_hash": draft["content_hash"],
            "signer_id": str(user["_id"]),
            "signer_name": user["name"],
            "signer_email": user["email"],
            "meaning": meaning,
            "meaning_text": MEANINGS[meaning],
            "signed_at": signed_at,
            "signature_hash": hashlib.sha256(material.encode()).hexdigest(),
        }
        await res.db["signatures"].insert_one(signature, session=session)
        await transition_in_session(
            res,
            session,
            actor,
            question,
            "approved",
            None,
            {
                "approved_draft_id": draft_id,
                "approved_version": draft["version"],
                "approved_at": signed_at,
                "approved_by": user["name"],
            },
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="signature.create",
            entity_type="draft",
            entity_id=draft_id,
            new={
                k: signature[k]
                for k in (
                    "draft_version",
                    "content_hash",
                    "signer_name",
                    "meaning",
                    "signature_hash",
                )
            },
        )
        return {"question": question, "draft": draft, "signature": signature}

    result = await audited_transaction(res.mongo, work)
    await add_precedent(res, result["question"], result["draft"])
    signed: Document = result["signature"]
    return signed


async def add_precedent(res: Resources, question: Document, draft: Document) -> None:
    """Approved answers become precedents for future questions (approved answers only)."""
    answer = " ".join(c["text"] for c in draft["claims"]) or "; ".join(draft["missing_information"])
    precedent: Document = {
        "_id": f"Q-{question['_id']}-v{draft['version']}",
        "product_id": question["product_id"],
        "regulator": question["regulator"],
        "country": question["country"],
        "answered_on": utc_now_ms().date().isoformat(),
        "topic": question.get("topic"),
        "question": question["text"],
        "answer": answer,
        "source": "approved_in_app",
        "question_id": str(question["_id"]),
        "draft_id": str(draft["_id"]),
    }
    await res.db["precedents"].replace_one({"_id": precedent["_id"]}, precedent, upsert=True)
    await index_precedents(res, get_embedder(res.settings), [precedent])
    queue = JobQueue(
        res.db,
        lease_seconds=res.settings.job_lease_seconds,
        max_attempts=res.settings.job_max_attempts,
    )
    if not await queue.active_for("product", question["product_id"]):
        await queue.enqueue(
            SCAN_JOB,
            {"product_id": question["product_id"]},
            ref_type="product",
            ref_id=question["product_id"],
        )


async def reject(res: Resources, actor: Actor, question_id: str, reason: str) -> Document:
    qoid = parse_question_id(question_id)

    async def work(session: AsyncClientSession) -> Document:
        question = await res.db["questions"].find_one({"_id": qoid}, session=session)
        if question is None:
            raise AppError(404, "not_found", "Question not found.")
        return await transition_in_session(
            res, session, actor, question, "in_review", reason, {"last_rejection": reason}
        )

    return await audited_transaction(res.mongo, work)


async def add_comment(res: Resources, actor: Actor, question_id: str, text: str) -> Document:
    parse_question_id(question_id)
    comment = {
        "_id": ObjectId(),
        "question_id": question_id,
        "author_id": actor.id,
        "author_email": actor.email,
        "author_role": actor.role,
        "text": text.strip(),
        "created_at": utc_now_ms(),
    }

    async def work(session: AsyncClientSession) -> Document:
        await res.db["comments"].insert_one(comment, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="comment.create",
            entity_type="question",
            entity_id=question_id,
            new={"text": comment["text"]},
        )
        return comment

    return await audited_transaction(res.mongo, work)


def diff_drafts(a: Document, b: Document) -> list[dict[str, Any]]:
    """Claim-level comparison of two versions: equal, changed (with word diff), added,
    removed."""
    old = [c["text"] for c in a["claims"]]
    new = [c["text"] for c in b["claims"]]
    out: list[dict[str, Any]] = []
    matcher = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
    for op, i1, i2, j1, j2 in matcher.get_opcodes():
        if op == "equal":
            out += [{"op": "equal", "text": t} for t in old[i1:i2]]
        elif op == "delete":
            out += [{"op": "removed", "text": t} for t in old[i1:i2]]
        elif op == "insert":
            out += [{"op": "added", "text": t} for t in new[j1:j2]]
        else:
            for k in range(max(i2 - i1, j2 - j1)):
                before = old[i1 + k] if i1 + k < i2 else None
                after = new[j1 + k] if j1 + k < j2 else None
                if before is None:
                    out.append({"op": "added", "text": after})
                elif after is None:
                    out.append({"op": "removed", "text": before})
                else:
                    words = difflib.ndiff(before.split(), after.split())
                    out.append(
                        {
                            "op": "changed",
                            "before": before,
                            "after": after,
                            "words": [w for w in words if not w.startswith("?")],
                        }
                    )
    return out


async def export_letter(res: Resources, actor: Actor, letter_id: str) -> tuple[str, bytes]:
    from docx import Document as Docx
    from docx.shared import Pt, RGBColor

    letter = await res.db["letters"].find_one({"_id": _oid(letter_id, "Letter")})
    if letter is None:
        raise AppError(404, "not_found", "Letter not found.")
    questions = (
        await res.db["questions"]
        .find({"letter_id": letter_id, "status": {"$nin": list(ARCHIVED)}})
        .sort("position", 1)
        .to_list(None)
    )
    doc = Docx()
    doc.add_heading(f"Response to {letter['regulator']}: {letter['title']}", level=1)
    doc.add_paragraph(
        f"Received {letter.get('received_date') or '-'}; response due "
        f"{letter.get('deadline') or '-'}. Exported "
        f"{utc_now_ms().astimezone(UTC):%Y-%m-%d %H:%M} UTC by {actor.email}."
    )
    note = doc.add_paragraph()
    run = note.add_run(
        "Draft for internal use. This application never sends anything to a regulator."
    )
    run.italic, run.font.size, run.font.color.rgb = True, Pt(9), RGBColor(0x88, 0, 0)
    sources: list[str] = []
    source_index: dict[tuple[str, str], int] = {}
    approved = 0
    for q in questions:
        doc.add_heading(f"Question {q['number']}", level=2)
        doc.add_paragraph(q["text"]).runs[0].italic = True
        if q["status"] != "approved" or not q.get("approved_draft_id"):
            doc.add_paragraph(f"Not yet approved (status: {q['status'].replace('_', ' ')}).")
            continue
        approved += 1
        draft = await res.db["drafts"].find_one({"_id": ObjectId(q["approved_draft_id"])})
        signature = await res.db["signatures"].find_one({"draft_id": q["approved_draft_id"]})
        if draft is None:
            continue
        if draft["answer_status"] == "insufficient_evidence":
            doc.add_paragraph(
                "The current dossier does not contain the information requested: "
                + "; ".join(draft["missing_information"])
            )
        for claim in draft["claims"]:
            refs = []
            for citation in claim["citations"]:
                key = (citation["chunk_id"], citation["quote"])
                if key not in source_index:
                    sources.append(
                        f"{citation.get('title')} (version {citation.get('version')}, "
                        f'page {citation.get("page")}): "{citation["quote"]}"'
                    )
                    source_index[key] = len(sources)
                refs.append(str(source_index[key]))
            doc.add_paragraph(f"{claim['text']} [{', '.join(refs)}]")
        if signature:
            sig = doc.add_paragraph()
            sig_run = sig.add_run(
                f"Signed by {signature['signer_name']} on "
                f"{signature['signed_at']:%Y-%m-%d %H:%M} UTC - {signature['meaning_text']} "
                f"Version {signature['draft_version']}, SHA-256 {signature['content_hash']}"
            )
            sig_run.font.size = Pt(8)
    doc.add_heading("Sources", level=2)
    for i, source in enumerate(sources, start=1):
        doc.add_paragraph(f"[{i}] {source}")
    buffer = io.BytesIO()
    doc.save(buffer)

    async def work(session: AsyncClientSession) -> None:
        await record_event(
            res.db,
            session,
            actor=actor,
            action="letter.export",
            entity_type="letter",
            entity_id=letter_id,
            new={"approved_answers": approved, "questions": len(questions)},
        )

    await audited_transaction(res.mongo, work)
    safe = "".join(ch if ch.isalnum() else "_" for ch in letter["title"])[:60]
    return f"Response_{safe}.docx", buffer.getvalue()
