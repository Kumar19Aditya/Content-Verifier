"""A scripted stand-in for Groq. Automated tests use it, so they never spend the quota.

Each scripted step is either a dict/str (returned as the model's JSON content), a callable
receiving the request and returning one of those, or an exception instance to raise."""

from __future__ import annotations

import json
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from app.documents.model import count_tokens
from app.llm.client import TransportResponse

Step = dict[str, Any] | str | Exception | Callable[[dict[str, Any]], Any]


@dataclass
class FakeTransport:
    steps: deque[Step] = field(default_factory=deque)
    default: Callable[[dict[str, Any]], Any] | None = None
    calls: list[dict[str, Any]] = field(default_factory=list)
    completion_tokens: int = 50

    def script(self, *steps: Step) -> FakeTransport:
        self.steps.extend(steps)
        return self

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
        request = {
            "model": model,
            "messages": messages,
            "schema_name": schema_name,
            "schema": schema,
            "effort": effort,
            "max_output_tokens": max_output_tokens,
        }
        self.calls.append(request)
        if self.steps:
            step: Any = self.steps.popleft()
        elif self.default is not None:
            step = self.default
        else:
            raise AssertionError(f"FakeTransport has no scripted answer for {schema_name}")
        if callable(step) and not isinstance(step, Exception):
            step = step(request)
        if isinstance(step, Exception):
            raise step
        content = step if isinstance(step, str) else json.dumps(step)
        return TransportResponse(
            content=content,
            prompt_tokens=sum(count_tokens(m["content"]) for m in messages),
            completion_tokens=self.completion_tokens,
            reasoning_tokens=10,
            headers={},
        )
