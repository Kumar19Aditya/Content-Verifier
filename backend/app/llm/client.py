"""LLMClient: the only way this app talks to an LLM, and the only module that imports the
Groq SDK.

Every call:
1. renders a versioned prompt, with uploaded text wrapped in <data> blocks;
2. checks that prompt plus maximum output stays under the per-call budget (6,000 tokens);
3. returns a cached result if the same model, prompt version, schema version and input were
   seen before;
4. reserves requests and tokens in the shared MongoDB limiter, waiting for the next minute
   if the per-minute budget is used, and raising QuotaExhaustedError if the day's is;
5. calls Groq with strict Structured Outputs (no streaming, no tools);
6. validates the answer again with Pydantic, retrying once if it is invalid;
7. corrects the reservation with actual usage, logs metadata (never document text), and
   caches the result.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from enum import StrEnum
from typing import Any, Protocol

import groq
from pydantic import BaseModel, ValidationError
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.audit.chain import utc_now_ms
from app.config import Settings
from app.db.mongo import Document
from app.documents.model import count_tokens
from app.llm.errors import (
    LLMOutputInvalidError,
    LLMTransportError,
    OutputRejectedError,
    PromptTooLargeError,
    QuotaExhaustedError,
    RateLimitedError,
)
from app.llm.limiter import Limiter, MinuteLimitError, seconds_until
from app.llm.prompts import Prompt
from app.llm.schema import schema_version, strict_schema

logger = logging.getLogger("app.llm")

MAX_RATE_LIMIT_RETRIES = 3
MAX_MINUTE_WAITS = 5
DAILY_RETRY_THRESHOLD_S = 120


class Task(StrEnum):
    SPLIT_LETTER = "split_letter"
    CHECK_SUPPORT = "check_support"
    EXTRACT_FACTS = "extract_facts"
    DRAFT_ANSWER = "draft_answer"
    JUDGE_CONFLICT = "judge_conflict"
    CLASSIFY_TOPICS = "classify_topics"
    PING = "ping"
    PING_LARGE = "ping_large"


@dataclass(frozen=True)
class TaskConfig:
    size: str  # "small" (gpt-oss-20b) or "large" (gpt-oss-120b)
    effort: str
    max_output_tokens: int


TASKS: dict[Task, TaskConfig] = {
    Task.SPLIT_LETTER: TaskConfig("small", "low", 3_000),
    Task.CHECK_SUPPORT: TaskConfig("small", "low", 1_500),
    Task.EXTRACT_FACTS: TaskConfig("small", "low", 2_000),
    Task.DRAFT_ANSWER: TaskConfig("large", "medium", 3_000),
    Task.JUDGE_CONFLICT: TaskConfig("large", "medium", 1_200),
    Task.CLASSIFY_TOPICS: TaskConfig("small", "low", 1_500),
    Task.PING: TaskConfig("small", "low", 400),
    Task.PING_LARGE: TaskConfig("large", "low", 400),
}


@dataclass(frozen=True)
class TransportResponse:
    content: str
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int | None
    headers: dict[str, str] = field(default_factory=dict)


class Transport(Protocol):
    async def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        schema_name: str,
        schema: dict[str, Any],
        effort: str,
        max_output_tokens: int,
    ) -> TransportResponse: ...


class GroqTransport:
    def __init__(self, api_key: str, timeout_s: float = 60) -> None:
        self._client = groq.AsyncGroq(api_key=api_key, timeout=timeout_s, max_retries=0)

    async def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        schema_name: str,
        schema: dict[str, Any],
        effort: str,
        max_output_tokens: int,
    ) -> TransportResponse:
        try:
            request: dict[str, Any] = {
                "model": model,
                "messages": messages,
                "response_format": {
                    "type": "json_schema",
                    "json_schema": {"name": schema_name, "strict": True, "schema": schema},
                },
                "reasoning_effort": effort,
                "include_reasoning": False,
                "max_completion_tokens": max_output_tokens,
                "temperature": 0,
            }
            raw = await self._client.chat.completions.with_raw_response.create(**request)
        except groq.RateLimitError as exc:
            retry = exc.response.headers.get("retry-after")
            text = str(exc)
            daily = "per day" in text.lower() or "(rpd)" in text.lower() or "(tpd)" in text.lower()
            raise RateLimitedError(text[:300], float(retry) if retry else None, daily) from exc
        except (groq.APIConnectionError, groq.APITimeoutError, groq.InternalServerError) as exc:
            raise LLMTransportError(f"Groq unavailable: {type(exc).__name__}") from exc
        except groq.BadRequestError as exc:
            if "json_validate_failed" in str(exc):
                # Strict mode could not produce valid JSON (often: output hit the token limit).
                raise OutputRejectedError(str(exc)[:300]) from exc
            raise LLMTransportError(f"Groq returned 400: {str(exc)[:300]}") from exc
        except groq.APIStatusError as exc:
            raise LLMTransportError(f"Groq returned {exc.status_code}: {str(exc)[:300]}") from exc
        completion = await raw.parse()
        usage = completion.usage
        details = getattr(usage, "completion_tokens_details", None) if usage else None
        return TransportResponse(
            content=completion.choices[0].message.content or "",
            prompt_tokens=int(usage.prompt_tokens) if usage else 0,
            completion_tokens=int(usage.completion_tokens) if usage else 0,
            reasoning_tokens=getattr(details, "reasoning_tokens", None) if details else None,
            headers={k: v for k, v in raw.headers.items() if k.startswith("x-ratelimit")},
        )


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    output: T
    model: str
    prompt_id: str
    cached: bool
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int


class LLMClient:
    def __init__(
        self,
        db: AsyncDatabase[Document],
        settings: Settings,
        transport: Transport,
        sleep: Callable[[float], Any] = asyncio.sleep,
    ) -> None:
        self.db = db
        self.settings = settings
        self.transport = transport
        self.limiter = Limiter(
            db,
            {
                settings.llm_model_small: settings.groq_limits_small,
                settings.llm_model_large: settings.groq_limits_large,
            },
        )
        self._sleep = sleep

    def model_for(self, task: Task) -> str:
        size = TASKS[task].size
        return self.settings.llm_model_small if size == "small" else self.settings.llm_model_large

    def estimate(self, messages: list[dict[str, str]], task: Task) -> int:
        prompt = sum(count_tokens(m["content"]) + 4 for m in messages)
        return prompt + TASKS[task].max_output_tokens

    async def run[T: BaseModel](
        self,
        task: Task,
        prompt: Prompt,
        output: type[T],
        values: dict[str, str] | None = None,
        data: dict[str, str] | None = None,
        context: dict[str, Any] | None = None,
    ) -> LLMResult[T]:
        config = TASKS[task]
        model = self.model_for(task)
        messages = prompt.render(values or {}, data or {})
        estimate = self.estimate(messages, task)
        if estimate > self.settings.llm_max_call_tokens:
            raise PromptTooLargeError(
                f"{task.value}: estimated {estimate} tokens (prompt + max output) exceeds the "
                f"per-call budget of {self.settings.llm_max_call_tokens}"
            )
        schema = strict_schema(output)
        key = self._cache_key(model, prompt.id, schema_version(output), messages)
        cached = await self.db["llm_cache"].find_one({"key": key})
        if cached is not None:
            try:
                result = output.model_validate(cached["output"])
            except ValidationError:
                await self.db["llm_cache"].delete_one({"key": key})
            else:
                await self._log(task, model, prompt.id, "cache_hit", 0, 0, 0, None, context)
                return LLMResult(result, model, prompt.id, True, 0, 0, 0)

        last_error = ""
        for attempt in (1, 2):  # one retry on invalid output
            started = time.perf_counter()
            response = await self._call_with_limits(
                model,
                messages,
                output.__name__,
                schema,
                config,
                estimate,
                task,
                prompt.id,
                context,
            )
            latency = int((time.perf_counter() - started) * 1000)
            if response is None:  # the API rejected its own output as invalid JSON
                last_error = "Groq json_validate_failed"
                await self._log(
                    task,
                    model,
                    prompt.id,
                    f"json_validate_failed_attempt_{attempt}",
                    0,
                    0,
                    latency,
                    None,
                    context,
                )
                continue
            try:
                parsed = output.model_validate(json.loads(response.content))
            except (json.JSONDecodeError, ValidationError) as exc:
                last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
                await self._log(
                    task,
                    model,
                    prompt.id,
                    f"invalid_output_attempt_{attempt}",
                    response.prompt_tokens,
                    response.completion_tokens,
                    latency,
                    response.reasoning_tokens,
                    context,
                )
                continue
            await self._log(
                task,
                model,
                prompt.id,
                "ok",
                response.prompt_tokens,
                response.completion_tokens,
                latency,
                response.reasoning_tokens,
                context,
            )
            try:
                await self.db["llm_cache"].insert_one(
                    {
                        "key": key,
                        "task": task.value,
                        "model": model,
                        "prompt": prompt.id,
                        "schema_version": schema_version(output),
                        "output": parsed.model_dump(mode="json"),
                        "created_at": utc_now_ms(),
                    }
                )
            except DuplicateKeyError:
                pass
            return LLMResult(
                parsed,
                model,
                prompt.id,
                False,
                response.prompt_tokens,
                response.completion_tokens,
                latency,
            )
        raise LLMOutputInvalidError(
            f"{task.value}: the model's answer did not match the expected format twice "
            f"({last_error})"
        )

    async def _call_with_limits(
        self,
        model: str,
        messages: list[dict[str, str]],
        schema_name: str,
        schema: dict[str, Any],
        config: TaskConfig,
        estimate: int,
        task: Task,
        prompt_id: str,
        context: dict[str, Any] | None,
    ) -> TransportResponse | None:
        """Returns None if the API rejected the model's output as invalid JSON."""
        rate_retries = 0
        minute_waits = 0
        while True:
            try:
                reservation = await self.limiter.reserve(model, estimate)
            except MinuteLimitError as wait:
                minute_waits += 1
                if minute_waits > MAX_MINUTE_WAITS:
                    raise LLMTransportError("Per-minute budget stayed full; try later.") from wait
                await self._sleep(seconds_until(wait.retry_at) + 1)
                continue
            try:
                response = await self.transport.complete(
                    model=model,
                    messages=messages,
                    schema_name=schema_name,
                    schema=schema,
                    effort=config.effort,
                    max_output_tokens=config.max_output_tokens,
                )
            except RateLimitedError as exc:
                await self.limiter.settle(reservation, 0)
                retry_after = exc.retry_after if exc.retry_after is not None else 10.0
                await self._log(
                    task,
                    model,
                    prompt_id,
                    "rate_limited_429",
                    0,
                    0,
                    0,
                    None,
                    {**(context or {}), "retry_after": retry_after, "daily": exc.daily},
                )
                if exc.daily or retry_after > DAILY_RETRY_THRESHOLD_S:
                    until = utc_now_ms() + timedelta(seconds=retry_after)
                    await self.limiter.block(model, until, "Groq daily limit (HTTP 429)")
                    raise QuotaExhaustedError(model, until, "Groq daily limit") from exc
                rate_retries += 1
                if rate_retries > MAX_RATE_LIMIT_RETRIES:
                    raise LLMTransportError("Groq kept answering 429 Too Many Requests.") from exc
                await self._sleep(retry_after)
                continue
            except OutputRejectedError:
                return None  # the request was made and counts against the quota
            except LLMTransportError:
                await self.limiter.cancel(reservation)
                raise
            await self.limiter.settle(
                reservation, response.prompt_tokens + response.completion_tokens
            )
            return response

    @staticmethod
    def _cache_key(
        model: str, prompt_id: str, schema_ver: str, messages: list[dict[str, str]]
    ) -> str:
        material = json.dumps(
            {"model": model, "prompt": prompt_id, "schema": schema_ver, "input": messages},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(material.encode("utf-8")).hexdigest()

    async def _log(
        self,
        task: Task,
        model: str,
        prompt_id: str,
        outcome: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        reasoning_tokens: int | None,
        context: dict[str, Any] | None,
    ) -> None:
        record = {
            "task": task.value,
            "model": model,
            "prompt": prompt_id,
            "outcome": outcome,
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "reasoning_tokens": reasoning_tokens,
            "latency_ms": latency_ms,
            "context": context or {},
            "at": utc_now_ms(),
        }
        logger.info("llm_call", extra={k: v for k, v in record.items() if k != "at"})
        await self.db["llm_calls"].insert_one(record)


def build_llm_client(
    db: AsyncDatabase[Document], settings: Settings, transport: Transport | None = None
) -> LLMClient:
    if transport is None and settings.llm_mode == "fake":
        from app.llm.heuristic import HeuristicTransport

        transport = HeuristicTransport()
    if transport is None:
        if settings.groq_api_key is None:
            raise LLMTransportError("GROQ_API_KEY is not set. Add it to .env.")
        transport = GroqTransport(settings.groq_api_key.get_secret_value())
    return LLMClient(db, settings, transport)
