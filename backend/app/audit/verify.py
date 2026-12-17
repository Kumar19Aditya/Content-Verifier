"""Verify the audit hash chain. Reads only."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase

from app.audit.chain import AUDIT_COLLECTION, GENESIS_HASH, HEAD_COLLECTION, HEAD_ID, compute_hash
from app.db.mongo import Document


@dataclass
class ChainProblem:
    seq: int | None
    problem: str


@dataclass
class VerifyResult:
    ok: bool
    events_checked: int
    head_seq: int
    problems: list[ChainProblem] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


async def verify_chain(db: AsyncDatabase[Document], max_problems: int = 50) -> VerifyResult:
    problems: list[ChainProblem] = []
    expected_seq = 1
    prev_hash = GENESIS_HASH
    checked = 0

    def add(seq: int | None, problem: str) -> None:
        if len(problems) < max_problems:
            problems.append(ChainProblem(seq, problem))

    cursor = db[AUDIT_COLLECTION].find({}, {"_id": 0}).sort("seq", 1)
    async for event in cursor:
        checked += 1
        seq = event.get("seq")
        if seq != expected_seq:
            add(seq, f"sequence gap or reorder: expected {expected_seq}, found {seq}")
            expected_seq = int(seq) if isinstance(seq, int) else expected_seq
        if event.get("prev_hash") != prev_hash:
            add(seq, "prev_hash does not match the previous event's hash")
        recomputed = compute_hash(event)
        if event.get("hash") != recomputed:
            add(seq, "content changed: stored hash does not match the event's content")
        prev_hash = str(event.get("hash"))
        expected_seq += 1

    head = await db[HEAD_COLLECTION].find_one({"_id": HEAD_ID})
    head_seq = int(head["seq"]) if head else 0
    last_seq = expected_seq - 1
    if head is None and checked:
        add(None, "chain head is missing")
    elif head is not None:
        if head_seq != last_seq:
            add(None, f"head says {head_seq} events but the last event is {last_seq}")
        if head.get("hash") != prev_hash:
            add(None, "head hash does not match the last event (events removed from the end?)")

    return VerifyResult(
        ok=not problems, events_checked=checked, head_seq=head_seq, problems=problems
    )
