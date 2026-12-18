"""Sign-in rate limit, stored in MongoDB so it holds across restarts.

After `max_failures` failed attempts within `window` for the same email or the same client
address, further attempts are refused with 429 until the oldest failure leaves the window.
Failed signature passwords count too. A successful sign-in clears that email's failures."""

from __future__ import annotations

from datetime import timedelta

from pymongo.asynchronous.database import AsyncDatabase

from app.audit.chain import utc_now_ms
from app.db.mongo import Document
from app.errors import AppError

COLLECTION = "login_attempts"


async def check_allowed(
    db: AsyncDatabase[Document], email: str, ip: str, max_failures: int, window_minutes: int
) -> None:
    since = utc_now_ms() - timedelta(minutes=window_minutes)
    for field, value in (("email", email), ("ip", ip)):
        recent = (
            await db[COLLECTION]
            .find({field: value, "at": {"$gte": since}})
            .sort("at", 1)
            .to_list(length=max_failures)
        )
        if len(recent) >= max_failures:
            retry = recent[0]["at"] + timedelta(minutes=window_minutes) - utc_now_ms()
            minutes = max(int(retry.total_seconds() // 60) + 1, 1)
            raise AppError(
                429,
                "too_many_attempts",
                f"Too many failed attempts. Try again in {minutes} minute"
                f"{'s' if minutes != 1 else ''}.",
                {"retry_after_seconds": int(retry.total_seconds())},
            )


async def record_failure(
    db: AsyncDatabase[Document], email: str, ip: str, window_minutes: int
) -> None:
    now = utc_now_ms()
    await db[COLLECTION].insert_one(
        {"email": email, "ip": ip, "at": now, "expires_at": now + timedelta(minutes=window_minutes)}
    )


async def clear(db: AsyncDatabase[Document], email: str) -> None:
    await db[COLLECTION].delete_many({"email": email})
