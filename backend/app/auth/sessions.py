"""Short-lived server-side sessions.

The browser holds a random token in an HttpOnly, SameSite=Strict cookie. MongoDB stores only
the token's SHA-256 hash, the user, a CSRF token, and two expiry times: an idle timeout that
slides with activity, and an absolute limit that does not.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from fastapi import Response
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.asynchronous.database import AsyncDatabase

from app.audit.chain import utc_now_ms
from app.config import Settings
from app.db.mongo import Document

SESSION_COOKIE = "ha_session"
CSRF_COOKIE = "ha_csrf"
CSRF_HEADER = "x-csrf-token"
TOUCH_INTERVAL = timedelta(seconds=60)


@dataclass(frozen=True)
class Session:
    token_hash: str
    user_id: str
    csrf_token: str
    created_at: datetime
    expires_at: datetime
    absolute_expires_at: datetime


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_session(
    db: AsyncDatabase[Document],
    settings: Settings,
    user_id: str,
    session: AsyncClientSession | None = None,
) -> tuple[str, Session]:
    token = secrets.token_urlsafe(32)
    now = utc_now_ms()
    absolute = now + timedelta(hours=settings.session_absolute_hours)
    record = Session(
        token_hash=hash_token(token),
        user_id=user_id,
        csrf_token=secrets.token_urlsafe(32),
        created_at=now,
        expires_at=min(now + timedelta(minutes=settings.session_idle_minutes), absolute),
        absolute_expires_at=absolute,
    )
    await db["sessions"].insert_one({**record.__dict__, "last_seen_at": now}, session=session)
    return token, record


async def load_session(
    db: AsyncDatabase[Document], settings: Settings, token: str | None
) -> Session | None:
    """Return the live session for this token, extending its idle timeout; None if invalid."""
    if not token or len(token) > 200:
        return None
    doc = await db["sessions"].find_one({"token_hash": hash_token(token)})
    if doc is None:
        return None
    now = utc_now_ms()
    if doc["expires_at"] <= now or doc["absolute_expires_at"] <= now:
        await db["sessions"].delete_one({"_id": doc["_id"]})
        return None
    expires_at = doc["expires_at"]
    last_seen = doc.get("last_seen_at") or doc["created_at"]
    if now - last_seen >= TOUCH_INTERVAL:
        expires_at = min(
            now + timedelta(minutes=settings.session_idle_minutes), doc["absolute_expires_at"]
        )
        await db["sessions"].update_one(
            {"_id": doc["_id"]}, {"$set": {"expires_at": expires_at, "last_seen_at": now}}
        )
    return Session(
        token_hash=doc["token_hash"],
        user_id=doc["user_id"],
        csrf_token=doc["csrf_token"],
        created_at=doc["created_at"],
        expires_at=expires_at,
        absolute_expires_at=doc["absolute_expires_at"],
    )


async def delete_session(
    db: AsyncDatabase[Document], token_hash: str, session: AsyncClientSession | None = None
) -> None:
    await db["sessions"].delete_one({"token_hash": token_hash}, session=session)


async def delete_user_sessions(
    db: AsyncDatabase[Document], user_id: str, session: AsyncClientSession | None = None
) -> None:
    await db["sessions"].delete_many({"user_id": user_id}, session=session)


def set_session_cookies(
    response: Response, settings: Settings, token: str, record: Session
) -> None:
    max_age = int((record.absolute_expires_at - record.created_at).total_seconds())
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    # Readable by the frontend's JavaScript, which echoes it in the X-CSRF-Token header.
    response.set_cookie(
        CSRF_COOKIE,
        record.csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )


def clear_session_cookies(response: Response, settings: Settings) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name,
            path="/",
            secure=settings.cookie_secure,
            samesite="strict",
            httponly=name == SESSION_COOKIE,
        )
