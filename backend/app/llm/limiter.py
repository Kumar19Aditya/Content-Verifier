"""A rate limiter shared by every process through MongoDB (`llm_usage`).

Before a call, `reserve` takes one request and the estimated tokens from the current minute
and the current UTC day for that model, atomically and only if both stay within the limits.
After the call, `settle` corrects the token count with the actual usage. A 429 that reports a
daily limit is recorded as a block, so every process stops calling that model until then.

Windows are fixed (calendar minute, UTC day). Groq's own windows may roll; a 429 from Groq
is still handled, so the local limiter only has to be close, not exact.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.audit.chain import utc_now_ms
from app.config import ModelLimits
from app.db.mongo import Document
from app.llm.errors import PromptTooLargeError, QuotaExhaustedError

USAGE = "llm_usage"
BLOCK_START = datetime(2000, 1, 1, tzinfo=UTC)


@dataclass(frozen=True)
class Reservation:
    model: str
    minute_start: datetime
    day_start: datetime
    tokens: int


class MinuteLimitError(Exception):
    """The per-minute budget is used; wait until `retry_at` (seconds away)."""

    def __init__(self, retry_at: datetime) -> None:
        super().__init__(f"per-minute limit reached; retry at {retry_at.isoformat()}")
        self.retry_at = retry_at


def minute_start(now: datetime) -> datetime:
    return now.replace(second=0, microsecond=0)


def day_start(now: datetime) -> datetime:
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


class Limiter:
    def __init__(self, db: AsyncDatabase[Document], limits: dict[str, ModelLimits]) -> None:
        self.db = db
        self.limits = limits

    def _limits(self, model: str) -> ModelLimits:
        try:
            return self.limits[model]
        except KeyError as exc:
            raise ValueError(f"No limits configured for model {model!r}") from exc

    async def _take(
        self,
        model: str,
        window: str,
        start: datetime,
        max_requests: int,
        max_tokens: int,
        tokens: int,
        ttl: timedelta,
    ) -> bool:
        key = {"model": model, "window": window, "window_start": start}
        try:
            await self.db[USAGE].update_one(
                key,
                {"$setOnInsert": {"requests": 0, "tokens": 0, "expires_at": start + ttl}},
                upsert=True,
            )
        except DuplicateKeyError:
            pass  # another process created it at the same moment
        result = await self.db[USAGE].update_one(
            {
                **key,
                "requests": {"$lt": max_requests},
                "$expr": {"$lte": [{"$add": ["$tokens", tokens]}, max_tokens]},
            },
            {"$inc": {"requests": 1, "tokens": tokens}},
        )
        return result.modified_count == 1

    async def _give_back(self, model: str, window: str, start: datetime, tokens: int) -> None:
        await self.db[USAGE].update_one(
            {"model": model, "window": window, "window_start": start},
            {"$inc": {"requests": -1, "tokens": -tokens}},
        )

    async def blocked_until(self, model: str) -> tuple[datetime, str] | None:
        doc = await self.db[USAGE].find_one(
            {"model": model, "window": "block", "window_start": BLOCK_START}
        )
        if doc and doc["until"] > utc_now_ms():
            return doc["until"], doc.get("reason", "daily limit")
        return None

    async def block(self, model: str, until: datetime, reason: str) -> None:
        await self.db[USAGE].update_one(
            {"model": model, "window": "block", "window_start": BLOCK_START},
            {
                "$max": {"until": until},
                "$set": {"reason": reason, "expires_at": until + timedelta(days=1)},
            },
            upsert=True,
        )

    async def reserve(self, model: str, tokens: int) -> Reservation:
        limits = self._limits(model)
        if tokens > limits.tokens_per_minute:
            raise PromptTooLargeError(
                f"{tokens} tokens exceed the per-minute limit of {limits.tokens_per_minute}"
            )
        blocked = await self.blocked_until(model)
        if blocked:
            raise QuotaExhaustedError(model, blocked[0], blocked[1])
        now = utc_now_ms()
        d_start, m_start = day_start(now), minute_start(now)
        if not await self._take(
            model,
            "day",
            d_start,
            limits.requests_per_day,
            limits.tokens_per_day,
            tokens,
            timedelta(days=2),
        ):
            raise QuotaExhaustedError(model, d_start + timedelta(days=1), "local daily budget")
        if not await self._take(
            model,
            "minute",
            m_start,
            limits.requests_per_minute,
            limits.tokens_per_minute,
            tokens,
            timedelta(minutes=5),
        ):
            await self._give_back(model, "day", d_start, tokens)
            raise MinuteLimitError(m_start + timedelta(minutes=1))
        return Reservation(model=model, minute_start=m_start, day_start=d_start, tokens=tokens)

    async def settle(self, reservation: Reservation, actual_tokens: int) -> None:
        delta = actual_tokens - reservation.tokens
        if delta == 0:
            return
        for window, start in (("minute", reservation.minute_start), ("day", reservation.day_start)):
            await self.db[USAGE].update_one(
                {"model": reservation.model, "window": window, "window_start": start},
                {"$inc": {"tokens": delta}},
            )

    async def cancel(self, reservation: Reservation) -> None:
        """Return a reservation whose request never reached the API."""
        await self._give_back(
            reservation.model, "minute", reservation.minute_start, reservation.tokens
        )
        await self._give_back(reservation.model, "day", reservation.day_start, reservation.tokens)

    async def usage(self) -> list[dict[str, Any]]:
        now = utc_now_ms()
        out = []
        for model, limits in self.limits.items():
            day = (
                await self.db[USAGE].find_one(
                    {"model": model, "window": "day", "window_start": day_start(now)}
                )
                or {}
            )
            minute = (
                await self.db[USAGE].find_one(
                    {"model": model, "window": "minute", "window_start": minute_start(now)}
                )
                or {}
            )
            blocked = await self.blocked_until(model)
            out.append(
                {
                    "model": model,
                    "limits": limits.model_dump(),
                    "today": {
                        "requests": int(day.get("requests", 0)),
                        "tokens": int(day.get("tokens", 0)),
                        "requests_left": max(
                            limits.requests_per_day - int(day.get("requests", 0)), 0
                        ),
                        "tokens_left": max(limits.tokens_per_day - int(day.get("tokens", 0)), 0),
                        "resets_at": day_start(now) + timedelta(days=1),
                    },
                    "this_minute": {
                        "requests": int(minute.get("requests", 0)),
                        "tokens": int(minute.get("tokens", 0)),
                    },
                    "blocked_until": blocked[0] if blocked else None,
                    "blocked_reason": blocked[1] if blocked else None,
                }
            )
        return out


def seconds_until(moment: datetime) -> float:
    return max(math.ceil((moment - utc_now_ms()).total_seconds()), 0)
