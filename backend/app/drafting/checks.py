"""Checks done in code, not by the LLM: every quote must appear in its cited passage, and
every number in a claim must appear in the cited passages."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.letters.splitting import normalize

_NUMBER = re.compile(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?")
MIN_QUOTE_CHARS = 8


def numbers_in(text: str) -> set[str]:
    """Numbers as written, with thousands separators removed (1,000 -> 1000)."""
    return {m.group(0).replace(",", "") for m in _NUMBER.finditer(text)}


def _flat(text: str) -> str:
    """Whitespace-, case- and table-insensitive form: table cell separators ('|') are
    formatting from extraction, not words, so they are ignored."""
    return normalize(text.replace("|", " ")).lower()


def quote_in(quote: str, passage: str) -> bool:
    q = _flat(quote).strip(" .\"'")
    return len(q) >= MIN_QUOTE_CHARS and q in _flat(passage)


@dataclass
class ClaimCheck:
    quote_ok: bool
    numbers_ok: bool
    missing_numbers: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def check_claim(text: str, citations: list[dict[str, str]], passages: dict[str, str]) -> ClaimCheck:
    problems: list[str] = []
    if not citations:
        problems.append("No citation.")
    quote_ok = bool(citations)
    cited_text = []
    for citation in citations:
        passage = passages.get(citation["chunk_id"])
        if passage is None:
            quote_ok = False
            problems.append(
                f"Cites {citation['chunk_id']}, which is not one of the evidence passages."
            )
            continue
        cited_text.append(passage)
        if not quote_in(citation["quote"], passage):
            quote_ok = False
            problems.append(f"The quote does not appear in {citation['chunk_id']}.")
    available = numbers_in(" ".join(cited_text))
    missing = sorted(numbers_in(text) - available)
    if missing:
        problems.append(f"Numbers not found in the cited passages: {', '.join(missing)}.")
    return ClaimCheck(
        quote_ok=quote_ok, numbers_ok=not missing, missing_numbers=missing, problems=problems
    )


def claim_status(check: ClaimCheck, support: str | None) -> str:
    """supported | needs_review | unsupported."""
    if not check.quote_ok or support == "not_supported":
        return "unsupported"
    if not check.numbers_ok or support in (None, "partial"):
        return "needs_review"
    return "supported"
