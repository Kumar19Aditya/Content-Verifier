"""Append-only, hash-chained audit events.

Every change to regulated data runs through `audited_transaction`: the change and its audit
event are written in one MongoDB transaction, so either both are saved or neither is.

Each event stores the hash of the previous event. The head of the chain (last sequence number
and hash) lives in the `audit_head` collection. Concurrent transactions that both try to move
the head conflict, and MongoDB's transaction retry then runs the loser again on the new head,
so sequence numbers stay contiguous.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo import AsyncMongoClient
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.read_concern import ReadConcern
from pymongo.write_concern import WriteConcern

from app.db.mongo import Document

AUDIT_COLLECTION = "audit_events"
HEAD_COLLECTION = "audit_head"
HEAD_ID = "chain"
GENESIS_HASH = "0" * 64
REDACTED = "[redacted]"
SENSITIVE_KEYS = frozenset({"password", "password_hash", "token", "token_hash", "csrf_token"})


@dataclass(frozen=True)
class Actor:
    """Who caused a change. `id` is None for the system (for example the seed command)."""

    id: str | None
    email: str
    role: str | None = None

    @classmethod
    def system(cls, name: str = "system") -> Actor:
        return cls(id=None, email=name, role=None)


def utc_now_ms() -> datetime:
    """Current UTC time truncated to milliseconds, the precision MongoDB stores."""
    now = datetime.now(UTC)
    return now.replace(microsecond=(now.microsecond // 1000) * 1000)


def _to_jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            str(k): (REDACTED if str(k) in SENSITIVE_KEYS else _to_jsonable(v))
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [_to_jsonable(v) for v in value]
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        value = value.astimezone(UTC)
        return value.replace(microsecond=(value.microsecond // 1000) * 1000).isoformat()
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


def normalize_value(value: Any) -> Any:
    """Make an old/new value JSON-safe and stable, with secrets redacted."""
    return _to_jsonable(value)


def canonical_json(data: Any) -> str:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


HASHED_FIELDS = (
    "seq",
    "at",
    "actor_id",
    "actor_email",
    "actor_role",
    "action",
    "entity_type",
    "entity_id",
    "old",
    "new",
    "reason",
    "prev_hash",
)


def compute_hash(event: Document) -> str:
    payload = {key: _to_jsonable(event.get(key)) for key in HASHED_FIELDS}
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


async def record_event(
    db: AsyncDatabase[Document],
    session: AsyncClientSession,
    *,
    actor: Actor,
    action: str,
    entity_type: str,
    entity_id: str | None,
    old: Any = None,
    new: Any = None,
    reason: str | None = None,
) -> Document:
    """Append one audit event. Must be called inside a transaction on `session`."""
    if not session.in_transaction:
        raise RuntimeError("Audit events must be written inside a transaction.")
    head = await db[HEAD_COLLECTION].find_one({"_id": HEAD_ID}, session=session)
    prev_seq = int(head["seq"]) if head else 0
    prev_hash = str(head["hash"]) if head else GENESIS_HASH
    event: Document = {
        "seq": prev_seq + 1,
        "at": utc_now_ms(),
        "actor_id": actor.id,
        "actor_email": actor.email,
        "actor_role": actor.role,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "old": normalize_value(old),
        "new": normalize_value(new),
        "reason": reason,
        "prev_hash": prev_hash,
    }
    event["hash"] = compute_hash(event)
    # Moving the head first makes concurrent writers conflict (and retry) right away.
    await db[HEAD_COLLECTION].update_one(
        {"_id": HEAD_ID},
        {"$set": {"seq": event["seq"], "hash": event["hash"], "at": event["at"]}},
        upsert=True,
        session=session,
    )
    await db[AUDIT_COLLECTION].insert_one(event, session=session)
    return event


async def audited_transaction[T](
    client: AsyncMongoClient[Document],
    work: Callable[[AsyncClientSession], Awaitable[T]],
) -> T:
    """Run `work` in a transaction with majority read/write concern, retrying transient
    errors. `work` must call `record_event` for every change it makes."""
    async with client.start_session() as session:
        return await session.with_transaction(
            work,
            read_concern=ReadConcern("snapshot"),
            write_concern=WriteConcern("majority"),
        )
