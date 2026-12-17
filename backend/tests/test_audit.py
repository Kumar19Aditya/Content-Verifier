"""Audit trail: same-transaction writes, hash chain, and tamper detection."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator
from typing import Any

import pytest
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.audit.chain import (
    AUDIT_COLLECTION,
    HEAD_COLLECTION,
    Actor,
    audited_transaction,
    compute_hash,
    record_event,
)
from app.audit.verify import verify_chain
from app.auth.permissions import Role
from app.config import Settings
from app.db.indexes import ensure_indexes
from app.db.mongo import Document
from app.resources import Resources
from tests.conftest import TEST_PREFIX, ClientFactory

ACTOR = Actor(id="u1", email="tester@example.test", role="admin")


@pytest.fixture
async def fresh_db(
    resources: Resources, test_settings: Settings
) -> AsyncIterator[AsyncDatabase[Document]]:
    """A separate throwaway database, so tampering cannot affect other tests."""
    name = f"{test_settings.mongodb_db}_a{uuid.uuid4().hex[:6]}"
    assert name.startswith(TEST_PREFIX)
    db = resources.mongo[name]
    await ensure_indexes(db)
    yield db
    await resources.mongo.drop_database(name)


async def _append(
    resources: Resources, db: AsyncDatabase[Document], n: int, entity: str = "thing"
) -> None:
    for i in range(n):

        async def work(session: AsyncClientSession, i: int = i) -> None:
            await db["things"].insert_one({"n": i}, session=session)
            await record_event(
                db,
                session,
                actor=ACTOR,
                action="thing.create",
                entity_type=entity,
                entity_id=str(i),
                old=None,
                new={"n": i},
                reason=f"test {i}",
            )

        await audited_transaction(resources.mongo, work)


async def test_event_and_change_commit_together(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    await _append(resources, fresh_db, 1)
    assert await fresh_db["things"].count_documents({}) == 1
    event = await fresh_db[AUDIT_COLLECTION].find_one({"seq": 1})
    assert event is not None
    for key in ("at", "actor_id", "actor_email", "action", "old", "new", "reason", "prev_hash"):
        assert key in event
    assert event["at"].tzinfo is not None  # stored and returned as UTC
    assert event["hash"] == compute_hash(event)


async def test_failure_after_audit_rolls_back_both(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def work(session: AsyncClientSession) -> None:
        await fresh_db["things"].insert_one({"n": 1}, session=session)
        await record_event(
            fresh_db,
            session,
            actor=ACTOR,
            action="thing.create",
            entity_type="thing",
            entity_id="1",
            new={"n": 1},
        )
        raise RuntimeError("crash after writing")

    with pytest.raises(RuntimeError, match="crash after writing"):
        await audited_transaction(resources.mongo, work)
    assert await fresh_db["things"].count_documents({}) == 0
    assert await fresh_db[AUDIT_COLLECTION].count_documents({}) == 0
    assert await fresh_db[HEAD_COLLECTION].count_documents({}) == 0


async def test_audit_outside_transaction_is_refused(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async with resources.mongo.start_session() as session:
        with pytest.raises(RuntimeError, match="inside a transaction"):
            await record_event(
                fresh_db, session, actor=ACTOR, action="x", entity_type="x", entity_id=None
            )


async def test_secrets_are_redacted(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def work(session: AsyncClientSession) -> None:
        await record_event(
            fresh_db,
            session,
            actor=ACTOR,
            action="user.create",
            entity_type="user",
            entity_id="1",
            new={"email": "a@b.co", "password_hash": "$argon2id$secret"},
        )

    await audited_transaction(resources.mongo, work)
    event = await fresh_db[AUDIT_COLLECTION].find_one({"seq": 1})
    assert event is not None
    assert event["new"]["password_hash"] == "[redacted]"


async def test_intact_chain_verifies(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    await _append(resources, fresh_db, 5)
    result = await verify_chain(fresh_db)
    assert result.ok, result.problems
    assert result.events_checked == 5
    assert result.head_seq == 5


async def test_empty_chain_verifies(fresh_db: AsyncDatabase[Document]) -> None:
    result = await verify_chain(fresh_db)
    assert result.ok
    assert result.events_checked == 0


async def test_concurrent_writers_keep_a_contiguous_chain(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def one(i: int) -> None:
        async def work(session: AsyncClientSession) -> None:
            await fresh_db["things"].insert_one({"n": i}, session=session)
            await record_event(
                fresh_db,
                session,
                actor=ACTOR,
                action="thing.create",
                entity_type="thing",
                entity_id=str(i),
                new={"n": i},
            )

        await audited_transaction(resources.mongo, work)

    await asyncio.gather(*(one(i) for i in range(20)))
    seqs = [e["seq"] async for e in fresh_db[AUDIT_COLLECTION].find({}).sort("seq", 1)]
    assert seqs == list(range(1, 21))
    assert await fresh_db["things"].count_documents({}) == 20
    assert (await verify_chain(fresh_db)).ok


# ---- Tampering is detected -----------------------------------------------------------


async def _problems_after(
    resources: Resources, db: AsyncDatabase[Document], tamper: Any
) -> list[str]:
    await _append(resources, db, 5)
    assert (await verify_chain(db)).ok
    await tamper(db)
    result = await verify_chain(db)
    assert not result.ok
    return [f"{p.seq}: {p.problem}" for p in result.problems]


async def test_edited_value_is_detected(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def tamper(db: AsyncDatabase[Document]) -> None:
        await db[AUDIT_COLLECTION].update_one({"seq": 3}, {"$set": {"new": {"n": 999}}})

    problems = await _problems_after(resources, fresh_db, tamper)
    assert any(p.startswith("3: content changed") for p in problems)


async def test_edited_reason_or_actor_is_detected(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def tamper(db: AsyncDatabase[Document]) -> None:
        await db[AUDIT_COLLECTION].update_one(
            {"seq": 2}, {"$set": {"actor_email": "someone-else@example.test"}}
        )

    problems = await _problems_after(resources, fresh_db, tamper)
    assert any(p.startswith("2: content changed") for p in problems)


async def test_edit_with_recomputed_hash_is_detected(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    """A careful attacker recomputes the edited event's own hash; the next link breaks."""

    async def tamper(db: AsyncDatabase[Document]) -> None:
        event = await db[AUDIT_COLLECTION].find_one({"seq": 3})
        assert event is not None
        event["new"] = {"n": 999}
        event["hash"] = compute_hash(event)
        await db[AUDIT_COLLECTION].replace_one({"seq": 3}, event)

    problems = await _problems_after(resources, fresh_db, tamper)
    assert any(p.startswith("4: prev_hash") for p in problems)


async def test_deleted_event_is_detected(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def tamper(db: AsyncDatabase[Document]) -> None:
        await db[AUDIT_COLLECTION].delete_one({"seq": 3})

    problems = await _problems_after(resources, fresh_db, tamper)
    assert any("sequence gap" in p for p in problems)


async def test_deleted_last_event_is_detected(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def tamper(db: AsyncDatabase[Document]) -> None:
        await db[AUDIT_COLLECTION].delete_one({"seq": 5})

    problems = await _problems_after(resources, fresh_db, tamper)
    assert any("head" in p for p in problems)


async def test_inserted_event_is_detected(
    resources: Resources, fresh_db: AsyncDatabase[Document]
) -> None:
    async def tamper(db: AsyncDatabase[Document]) -> None:
        # Shift later events and slip a forged event in at seq 3.
        async for e in db[AUDIT_COLLECTION].find({"seq": {"$gte": 3}}).sort("seq", -1):
            await db[AUDIT_COLLECTION].update_one({"_id": e["_id"]}, {"$inc": {"seq": 1}})
        prev = await db[AUDIT_COLLECTION].find_one({"seq": 2})
        assert prev is not None
        forged: Document = {k: v for k, v in prev.items() if k not in ("_id", "hash")} | {
            "seq": 3,
            "prev_hash": prev["hash"],
            "new": {"n": "forged"},
        }
        forged["hash"] = compute_hash(forged)
        await db[AUDIT_COLLECTION].insert_one(forged)

    problems = await _problems_after(resources, fresh_db, tamper)
    assert problems


# ---- Admin audit API ------------------------------------------------------------------


async def test_admin_reads_and_verifies_audit_log(client_for: ClientFactory) -> None:
    admin, _, user = await client_for(Role.ADMIN)
    response = await admin.get("/api/audit", params={"limit": 5})
    assert response.status_code == 200
    events = response.json()["events"]
    assert 1 <= len(events) <= 5
    assert events == sorted(events, key=lambda e: -e["seq"])
    logins = await admin.get("/api/audit", params={"action": "auth.login", "entity_id": user["id"]})
    assert [e["actor_email"] for e in logins.json()["events"]] == [user["email"]]
    verify = await admin.get("/api/audit/verify")
    assert verify.status_code == 200
    assert verify.json()["ok"] is True


async def test_audit_paging(client_for: ClientFactory) -> None:
    admin, _, _ = await client_for(Role.ADMIN)
    first = (await admin.get("/api/audit", params={"limit": 2})).json()
    assert first["next_before_seq"] == first["events"][-1]["seq"]
    second = (
        await admin.get("/api/audit", params={"limit": 2, "before_seq": first["next_before_seq"]})
    ).json()
    assert all(e["seq"] < first["events"][-1]["seq"] for e in second["events"])


async def test_user_changes_and_failed_logins_are_audited(
    client_for: ClientFactory, resources: Resources
) -> None:
    admin, csrf, _ = await client_for(Role.ADMIN)
    created = await admin.post(
        "/api/users",
        json={
            "email": f"new-{uuid.uuid4().hex[:6]}@example.test",
            "name": "New",
            "role": "expert",
            "password": "a-long-enough-password",
        },
        headers={"x-csrf-token": csrf},
    )
    assert created.status_code == 201
    new_id = created.json()["user"]["id"]
    await admin.patch(
        f"/api/users/{new_id}",
        json={"role": "approver", "reason": "promotion"},
        headers={"x-csrf-token": csrf},
    )
    await admin.post(
        "/api/auth/login",
        json={"email": created.json()["user"]["email"], "password": "wrong-password!"},
    )
    events = (
        await resources.db[AUDIT_COLLECTION]
        .find({"entity_id": new_id})
        .sort("seq", 1)
        .to_list(length=10)
    )
    actions = [e["action"] for e in events]
    assert actions == ["user.create", "user.update", "auth.login_failed"]
    update = events[1]
    assert update["old"] == {"role": "expert"}
    assert update["new"] == {"role": "approver"}
    assert update["reason"] == "promotion"
    assert "password_hash" not in str(events[0]["new"])
