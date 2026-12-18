"""User records. Every change is written with its audit event in one transaction."""

from __future__ import annotations

import re
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import DuplicateKeyError

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.auth.passwords import hash_password
from app.auth.permissions import Role, allowed_actions
from app.auth.sessions import delete_user_sessions
from app.db.mongo import Document
from app.errors import AppError
from app.resources import Resources

EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[A-Za-z]{2,24}$")
PUBLIC_FIELDS = ("email", "name", "role", "active")


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if not EMAIL_RE.match(email):
        raise AppError(422, "validation_error", "Enter a valid email address.")
    return email


def to_public(user: Document) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "email": user["email"],
        "name": user["name"],
        "role": user["role"],
        "active": user.get("active", False),
        "pending": user.get("pending", False),
        "requested_at": user.get("requested_at"),
        "created_at": user.get("created_at"),
        "permissions": allowed_actions(user["role"]),
    }


def parse_user_id(user_id: str) -> ObjectId:
    try:
        return ObjectId(user_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "User not found.") from exc


async def create_user(
    res: Resources,
    actor: Actor,
    *,
    email: str,
    name: str,
    role: Role,
    password: str,
    pending: bool = False,
) -> Document:
    email = normalize_email(email)
    name = name.strip()
    if not name:
        raise AppError(422, "validation_error", "Name is required.")
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise AppError(422, "weak_password", str(exc)) from exc
    now = utc_now_ms()
    user: Document = {
        "_id": ObjectId(),
        "email": email,
        "name": name,
        "role": role.value,
        "active": not pending,
        "pending": pending,
        "requested_at": utc_now_ms() if pending else None,
        "password_hash": password_hash,
        "created_at": now,
        "updated_at": now,
    }

    async def work(session: AsyncClientSession) -> None:
        await res.db["users"].insert_one(user, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="user.register" if pending else "user.create",
            entity_type="user",
            entity_id=str(user["_id"]),
            old=None,
            new={k: user[k] for k in PUBLIC_FIELDS},
        )

    try:
        await audited_transaction(res.mongo, work)
    except DuplicateKeyError as exc:
        raise AppError(409, "email_taken", "A user with this email already exists.") from exc
    return user


async def update_user(
    res: Resources, actor: Actor, user_id: str, changes: dict[str, Any], reason: str
) -> Document:
    oid = parse_user_id(user_id)
    allowed = {"name", "role", "active", "pending"}
    changes = {k: v for k, v in changes.items() if k in allowed and v is not None}
    if "role" in changes:
        changes["role"] = Role(changes["role"]).value
    if "name" in changes:
        changes["name"] = str(changes["name"]).strip()
        if not changes["name"]:
            raise AppError(422, "validation_error", "Name is required.")
    if actor.id == user_id and (
        changes.get("active") is False or changes.get("role", Role.ADMIN.value) != "admin"
    ):
        raise AppError(
            409, "self_lockout", "You cannot deactivate yourself or remove your own admin role."
        )

    async def work(session: AsyncClientSession) -> Document:
        current = await res.db["users"].find_one({"_id": oid}, session=session)
        if current is None:
            raise AppError(404, "not_found", "User not found.")
        diff = {k: v for k, v in changes.items() if current.get(k) != v}
        if diff.get("active") is True and current.get("pending"):
            diff["pending"] = False
        if not diff:
            return current
        await res.db["users"].update_one(
            {"_id": oid}, {"$set": {**diff, "updated_at": utc_now_ms()}}, session=session
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="user.update",
            entity_type="user",
            entity_id=user_id,
            old={k: current.get(k) for k in diff},
            new=diff,
            reason=reason,
        )
        if "role" in diff or "active" in diff:
            await delete_user_sessions(res.db, user_id, session=session)
        return {**current, **diff}

    return await audited_transaction(res.mongo, work)


async def set_password(
    res: Resources, actor: Actor, user_id: str, password: str, reason: str
) -> None:
    oid = parse_user_id(user_id)
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise AppError(422, "weak_password", str(exc)) from exc

    async def work(session: AsyncClientSession) -> None:
        result = await res.db["users"].update_one(
            {"_id": oid},
            {"$set": {"password_hash": password_hash, "updated_at": utc_now_ms()}},
            session=session,
        )
        if result.matched_count == 0:
            raise AppError(404, "not_found", "User not found.")
        await record_event(
            res.db,
            session,
            actor=actor,
            action="user.password_set",
            entity_type="user",
            entity_id=user_id,
            old=None,
            new={"password": "changed"},
            reason=reason,
        )
        await delete_user_sessions(res.db, user_id, session=session)

    await audited_transaction(res.mongo, work)
