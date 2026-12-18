from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field
from pymongo.asynchronous.client_session import AsyncClientSession

from app.audit.chain import Actor, audited_transaction, record_event
from app.auth.deps import SignedIn, get_resources, public_endpoint
from app.auth.passwords import hash_password, needs_rehash, verify_password
from app.auth.permissions import Role
from app.auth.ratelimit import check_allowed
from app.auth.ratelimit import clear as clear_failures
from app.auth.ratelimit import record_failure as record_login_failure
from app.auth.sessions import (
    clear_session_cookies,
    create_session,
    delete_session,
    set_session_cookies,
)
from app.errors import AppError
from app.users import create_user, normalize_email, to_public

router = APIRouter(prefix="/api/auth", tags=["auth"])

BAD_LOGIN = "Email or password is incorrect."


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=1024)


@router.post("/login", dependencies=[Depends(public_endpoint)])
async def login(body: LoginRequest, request: Request, response: Response) -> dict[str, Any]:
    res = get_resources(request)
    email = body.email.strip().lower()
    ip = request.client.host if request.client else "unknown"
    s = res.settings
    await check_allowed(res.db, email, ip, s.login_max_failures, s.login_window_minutes)
    user = await res.db["users"].find_one({"email": email})
    password_ok = verify_password(user.get("password_hash") if user else None, body.password)

    if user is not None and password_ok and user.get("pending"):
        raise AppError(
            403,
            "account_pending",
            "Your account request is waiting for an administrator to approve it.",
        )

    if user is None or not password_ok or not user.get("active", False):
        reason = (
            "unknown_email" if user is None else "inactive" if password_ok else "wrong_password"
        )

        async def record_failure(session: AsyncClientSession) -> None:
            await record_event(
                res.db,
                session,
                actor=Actor(id=None, email=email),
                action="auth.login_failed",
                entity_type="user",
                entity_id=str(user["_id"]) if user else None,
                old=None,
                new={"email": email},
                reason=reason,
            )

        await audited_transaction(res.mongo, record_failure)
        await record_login_failure(res.db, email, ip, s.login_window_minutes)
        raise AppError(401, "invalid_credentials", BAD_LOGIN)

    user_id = str(user["_id"])
    actor = Actor(id=user_id, email=user["email"], role=user["role"])

    async def start(session: AsyncClientSession) -> tuple[str, Any]:
        token, record = await create_session(res.db, res.settings, user_id, session=session)
        if needs_rehash(user["password_hash"]):
            await res.db["users"].update_one(
                {"_id": user["_id"]},
                {"$set": {"password_hash": hash_password(body.password)}},
                session=session,
            )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="auth.login",
            entity_type="user",
            entity_id=user_id,
            old=None,
            new=None,
        )
        return token, record

    token, record = await audited_transaction(res.mongo, start)
    await clear_failures(res.db, email)
    set_session_cookies(response, res.settings, token, record)
    return {"user": to_public(user), "csrf_token": record.csrf_token}


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=12, max_length=1024)


REGISTER_DONE = (
    "Request received. An administrator will review it; you can sign in once "
    "your account is approved."
)


@router.post("/register", status_code=202, dependencies=[Depends(public_endpoint)])
async def register(body: RegisterRequest, request: Request) -> dict[str, str]:
    """Request an account. It stays inactive until an admin approves it and picks the role.
    The answer is the same whether or not the email is already registered."""
    res = get_resources(request)
    ip = request.client.host if request.client else "unknown"
    s = res.settings
    await check_allowed(
        res.db, f"register:{ip}", f"register:{ip}", s.login_max_failures, s.login_window_minutes
    )
    await record_login_failure(
        res.db, f"register:{ip}", f"register:{ip}", s.login_window_minutes
    )  # counts requests, not failures
    email = normalize_email(body.email)
    if await res.db["users"].find_one({"email": email}) is None:
        try:
            await create_user(
                res,
                Actor(id=None, email=email),
                email=email,
                name=body.name,
                role=Role.EXPERT,
                password=body.password,
                pending=True,
            )
        except AppError as exc:
            if exc.code != "email_taken":
                raise
    return {"status": "requested", "message": REGISTER_DONE}


@router.post("/logout")
async def logout(request: Request, response: Response, user: SignedIn) -> dict[str, str]:
    res = get_resources(request)

    async def end(session: AsyncClientSession) -> None:
        await delete_session(res.db, user.session.token_hash, session=session)
        await record_event(
            res.db,
            session,
            actor=user.actor,
            action="auth.logout",
            entity_type="user",
            entity_id=user.id,
            old=None,
            new=None,
        )

    await audited_transaction(res.mongo, end)
    clear_session_cookies(response, res.settings)
    return {"status": "signed_out"}


@router.get("/me")
async def me(request: Request, user: SignedIn) -> dict[str, Any]:
    res = get_resources(request)
    doc = await res.db["users"].find_one({"email": user.email})
    if doc is None:
        raise AppError(401, "unauthorized", "Please sign in.")
    return {"user": to_public(doc), "csrf_token": user.session.csrf_token}
