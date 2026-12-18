"""Structured outputs for drafting and checking."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Citation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    chunk_id: str = Field(description="The chunk_id of the cited passage")
    quote: str = Field(description="Exact words copied from that passage")


class DraftClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str
    citations: list[Citation]


class DraftOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer_status: Literal["answered", "insufficient_evidence"]
    claims: list[DraftClaim]
    missing_information: list[str]


class SupportVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claim_id: str
    verdict: Literal["supported", "partial", "not_supported"]
    note: str | None


class SupportOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    verdicts: list[SupportVerdict]
