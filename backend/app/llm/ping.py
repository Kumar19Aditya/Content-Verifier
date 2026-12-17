"""A tiny structured call used to check that each model works end to end."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PingOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ok"]
    model_family: str | None = Field(description="Model family, or null if unknown")
    definition: str = Field(description="One sentence")
