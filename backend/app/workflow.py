"""Question status rules, enforced on the server.

new -> assigned -> drafting -> in_review -> pending_approval -> approved

- assigned: a coordinator assigns an expert (re-assigning keeps the status).
- drafting: the assigned expert starts drafting (or a draft job is queued).
- in_review: the expert has a draft to review and edit.
- pending_approval: the expert submits a draft for approval.
- approved: an approver approves (Phase 9 adds signing).
- A rejection returns the question from pending_approval to in_review, with a reason.

Only people cause transitions; the LLM never changes a status.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.auth.permissions import Role
from app.db.mongo import Document
from app.errors import AppError
from app.resources import Resources

STATUSES = ("new", "assigned", "drafting", "in_review", "pending_approval", "approved")
ARCHIVED = ("merged", "split")


@dataclass(frozen=True)
class Rule:
    to: str
    roles: frozenset[Role]
    needs_reason: bool = False


TRANSITIONS: dict[str, list[Rule]] = {
    "new": [Rule("assigned", frozenset({Role.COORDINATOR}))],
    "assigned": [Rule("drafting", frozenset({Role.EXPERT}))],
    "drafting": [Rule("in_review", frozenset({Role.EXPERT}))],
    "in_review": [
        Rule("pending_approval", frozenset({Role.EXPERT})),
        Rule("drafting", frozenset({Role.EXPERT})),
    ],
    "pending_approval": [
        Rule("approved", frozenset({Role.APPROVER})),
        Rule("in_review", frozenset({Role.APPROVER}), needs_reason=True),
    ],
    # A correction to an approved answer reopens review with a new version.
    "approved": [Rule("in_review", frozenset({Role.EXPERT}), needs_reason=True)],
}


def parse_question_id(question_id: str) -> ObjectId:
    try:
        return ObjectId(question_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Question not found.") from exc


def check_transition(current: str, to: str, role: str, reason: str | None) -> Rule:
    rule = next((r for r in TRANSITIONS.get(current, []) if r.to == to), None)
    if rule is None:
        raise AppError(
            409,
            "invalid_transition",
            f"A question cannot move from '{current}' to '{to}'.",
            {"from": current, "to": to, "allowed": [r.to for r in TRANSITIONS.get(current, [])]},
        )
    if Role(role) not in rule.roles:
        raise AppError(
            403,
            "forbidden",
            f"Your role cannot move a question from '{current}' to '{to}'.",
            {"from": current, "to": to, "role": role},
        )
    if rule.needs_reason and not (reason and reason.strip()):
        raise AppError(422, "reason_required", "A reason is required for this change.")
    return rule


async def transition_in_session(
    res: Resources,
    session: AsyncClientSession,
    actor: Actor,
    question: Document,
    to: str,
    reason: str | None,
    extra: dict[str, Any] | None = None,
) -> Document:
    """Apply a checked transition inside an existing transaction, with its audit event."""
    check_transition(question["status"], to, actor.role or "", reason)
    if (
        question.get("assignee_id")
        and actor.role == Role.EXPERT.value
        and question["assignee_id"] != actor.id
    ):
        raise AppError(403, "not_assignee", "Only the assigned expert can do this.")
    update = {"status": to, "updated_at": utc_now_ms(), **(extra or {})}
    result = await res.db["questions"].update_one(
        {"_id": question["_id"], "status": question["status"]},
        {"$set": update},
        session=session,
    )
    if result.modified_count != 1:
        raise AppError(409, "conflict", "The question changed meanwhile. Reload and retry.")
    await record_event(
        res.db,
        session,
        actor=actor,
        action="question.status",
        entity_type="question",
        entity_id=str(question["_id"]),
        old={"status": question["status"]},
        new={"status": to, **{k: v for k, v in (extra or {}).items() if k != "updated_at"}},
        reason=reason,
    )
    return {**question, **update}


async def transition(
    res: Resources, actor: Actor, question_id: str, to: str, reason: str | None = None
) -> Document:
    oid = parse_question_id(question_id)

    async def work(session: AsyncClientSession) -> Document:
        question = await res.db["questions"].find_one({"_id": oid}, session=session)
        if question is None or question["status"] in ARCHIVED:
            raise AppError(404, "not_found", "Question not found.")
        return await transition_in_session(res, session, actor, question, to, reason)

    return await audited_transaction(res.mongo, work)
