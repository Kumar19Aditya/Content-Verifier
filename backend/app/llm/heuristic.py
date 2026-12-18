"""A deterministic, offline stand-in for Groq, used only when LLM_MODE=fake (end-to-end
tests and offline demos). It never calls the network. Its answers follow simple rules so the
whole workflow can run: numbered requests in a letter become questions, drafts quote the
best passage, every claim is "supported", and no facts are extracted."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

from app.documents.model import count_tokens
from app.llm.client import TransportResponse

_NUMBERED = re.compile(r"^\s*(\d{1,3})\.\s+(.+)$")


def _data(messages: list[dict[str, str]], name: str) -> str:
    content = messages[1]["content"]
    match = re.search(rf'<data name="{name}">\n(.*?)\n</data>', content, re.DOTALL)
    return match.group(1) if match else ""


def _split(messages: list[dict[str, str]]) -> dict[str, Any]:
    questions, page = [], 1
    for line in _data(messages, "letter_section").splitlines():
        marker = re.match(r"\[Page (\d+)\]", line)
        if marker:
            page = int(marker.group(1))
            continue
        numbered = _NUMBERED.match(line)
        if numbered:
            questions.append(
                {
                    "text": numbered.group(2).strip(),
                    "page": page,
                    "topic": "safety",
                    "deadline": None,
                }
            )
    return {"questions": questions, "response_due_date": None}


def _draft(messages: list[dict[str, str]]) -> dict[str, Any]:
    passages = _data(messages, "passages")
    match = re.search(r"\[chunk_id: ([^\]]+)\][^\n]*\n([^\n]+)", passages)
    if not match:
        return {
            "answer_status": "insufficient_evidence",
            "claims": [],
            "missing_information": ["No passages were provided."],
        }
    chunk_id, text = match.group(1), match.group(2)
    words = text.split()
    quote = " ".join(words[: min(len(words), 14)])
    return {
        "answer_status": "answered",
        "missing_information": [],
        "claims": [{"text": f"{quote}.", "citations": [{"chunk_id": chunk_id, "quote": quote}]}],
    }


def _support(messages: list[dict[str, str]]) -> dict[str, Any]:
    ids = re.findall(r"Claim (c\d+):", messages[1]["content"])
    return {"verdicts": [{"claim_id": i, "verdict": "supported", "note": None} for i in ids]}


class HeuristicTransport:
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
        answers: dict[str, Callable[[list[dict[str, str]]], dict[str, Any]]] = {
            "SplitOutput": _split,
            "DraftOutput": _draft,
            "SupportOutput": _support,
            "FactsOutput": lambda _m: {"facts": []},
            "Judgement": lambda _m: {
                "conflict": False,
                "severity": "minor",
                "reason": "Offline mode.",
            },
            "PingOutput": lambda _m: {
                "status": "ok",
                "model_family": None,
                "definition": "Offline mode answer.",
            },
        }
        if schema_name not in answers:
            raise ValueError(f"Offline mode has no rule for {schema_name}")
        content = json.dumps(answers[schema_name](messages))
        return TransportResponse(
            content=content,
            prompt_tokens=sum(count_tokens(m["content"]) for m in messages),
            completion_tokens=count_tokens(content),
            reasoning_tokens=0,
        )
