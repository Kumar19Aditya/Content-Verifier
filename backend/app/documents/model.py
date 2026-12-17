"""Shared types for document extraction and chunking."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Literal

BlockKind = Literal["heading", "paragraph", "table"]

_WORD = re.compile(r"\S+")


def count_tokens(text: str) -> int:
    """Approximate token count. A deliberately conservative estimate (it over-counts a
    little) that needs no tokenizer: the larger of words x 4/3 and characters / 4."""
    words = len(_WORD.findall(text))
    return max(math.ceil(words * 4 / 3), math.ceil(len(text) / 4))


@dataclass
class Block:
    kind: BlockKind
    text: str
    page: int
    level: int = 0  # heading level (1 = top); 0 for non-headings


@dataclass
class PageReport:
    page: int
    has_text: bool
    has_images: bool


@dataclass
class Extraction:
    blocks: list[Block]
    page_count: int
    pages: list[PageReport] = field(default_factory=list)
    page_numbers_estimated: bool = False
    warnings: list[str] = field(default_factory=list)

    @property
    def pages_without_text(self) -> list[int]:
        return [p.page for p in self.pages if not p.has_text]


class ExtractionError(Exception):
    """The file cannot be read (corrupt, encrypted, or has no text at all)."""


def table_to_text(rows: list[list[str | None]]) -> str:
    """Render table rows as pipe-separated lines; the first row is the header."""
    lines = []
    for row in rows:
        cells = [" ".join((c or "").split()) for c in row]
        deduped: list[str] = []
        for cell in cells:  # merged cells repeat their text; keep one copy
            if not deduped or cell != deduped[-1] or not cell:
                deduped.append(cell)
        if any(deduped):
            lines.append("| " + " | ".join(deduped) + " |")
    return "\n".join(lines)
