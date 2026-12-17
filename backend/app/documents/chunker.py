"""Split extracted blocks into chunks for search.

Rules:
- A chunk never crosses a section heading. Each chunk records its heading path.
- Text chunks aim for `target` tokens, with about `overlap` tokens carried over from the
  previous chunk in the same section. Text is split between paragraphs or sentences, never
  inside a word.
- A table stays whole, together with its heading (and its caption, if one comes right
  before it). A table larger than `max_table` is split by rows, and every part repeats the
  header row.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from app.documents.model import Block, count_tokens

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9(\"'])")
_CAPTION = re.compile(r"^(table|figure)\s+[\w.-]+", re.IGNORECASE)


@dataclass
class Chunk:
    position: int
    text: str
    section_path: list[str]
    page_start: int
    page_end: int
    kind: Literal["text", "table"]
    token_count: int

    @property
    def heading(self) -> str | None:
        return self.section_path[-1] if self.section_path else None

    def embedding_text(self, title: str) -> str:
        """Text sent to the embedding models: document title and heading path add context."""
        path = " > ".join([title, *self.section_path])
        return f"{path}\n{self.text}"


@dataclass
class _Unit:
    text: str
    page: int
    tokens: int


@dataclass
class _Builder:
    target: int
    overlap: int
    max_table: int
    chunks: list[Chunk] = field(default_factory=list)
    path: list[tuple[int, str]] = field(default_factory=list)
    buffer: list[_Unit] = field(default_factory=list)
    fresh: int = 0  # how many units at the end of `buffer` are new (not overlap)

    @property
    def section_path(self) -> list[str]:
        return [text for _, text in self.path]

    def _emit(self, units: list[_Unit], kind: Literal["text", "table"]) -> None:
        text = (
            "\n".join(u.text for u in units) if kind == "table" else " ".join(u.text for u in units)
        )
        self.chunks.append(
            Chunk(
                position=len(self.chunks),
                text=text,
                section_path=self.section_path,
                page_start=min(u.page for u in units),
                page_end=max(u.page for u in units),
                kind=kind,
                token_count=count_tokens(text),
            )
        )

    def flush(self, keep_overlap: bool = False) -> None:
        if self.buffer and self.fresh > 0:
            self._emit(self.buffer, "text")
        if keep_overlap and self.overlap > 0:
            carry: list[_Unit] = []
            total = 0
            for unit in reversed(self.buffer):
                if total + unit.tokens > self.overlap:
                    break
                carry.insert(0, unit)
                total += unit.tokens
            self.buffer = carry
        else:
            self.buffer = []
        self.fresh = 0

    def heading(self, block: Block) -> None:
        self.flush()
        level = max(block.level, 1)
        while self.path and self.path[-1][0] >= level:
            self.path.pop()
        self.path.append((level, block.text))

    def add_text(self, block: Block) -> None:
        for unit in _split_units(block.text, block.page, self.target):
            buffered = sum(u.tokens for u in self.buffer)
            if self.fresh > 0 and buffered + unit.tokens > self.target:
                self.flush(keep_overlap=True)
            self.buffer.append(unit)
            self.fresh += 1

    def add_table(self, block: Block) -> None:
        caption: _Unit | None = None
        if self.buffer and self.fresh > 0 and _CAPTION.match(self.buffer[-1].text):
            caption = self.buffer.pop()
            self.fresh -= 1
        self.flush()
        prefix = [u for u in (caption,) if u is not None]
        heading = self.section_path[-1] if self.section_path else None
        if heading and not (caption and heading in caption.text):
            prefix.insert(0, _Unit(heading, block.page, count_tokens(heading)))
        rows = block.text.split("\n")
        whole = [*prefix, _Unit(block.text, block.page, count_tokens(block.text))]
        if sum(u.tokens for u in whole) <= self.max_table or len(rows) <= 2:
            self._emit(whole, "table")
            return
        header, body = rows[0], rows[1:]
        part: list[str] = []
        for row in body:
            candidate = "\n".join([header, *part, row])
            fixed = sum(u.tokens for u in prefix)
            if part and fixed + count_tokens(candidate) > self.max_table:
                self._emit([*prefix, _table_unit(header, part, block.page)], "table")
                part = []
            part.append(row)
        if part:
            self._emit([*prefix, _table_unit(header, part, block.page)], "table")


def _table_unit(header: str, rows: list[str], page: int) -> _Unit:
    text = "\n".join([header, *rows])
    return _Unit(text, page, count_tokens(text))


def _split_units(text: str, page: int, target: int) -> list[_Unit]:
    """A paragraph is one unit if it fits; otherwise it is split into sentences, and an
    over-long sentence into word runs."""
    tokens = count_tokens(text)
    if tokens <= target:
        return [_Unit(text, page, tokens)]
    units: list[_Unit] = []
    for sentence in _SENTENCE_END.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        sentence_tokens = count_tokens(sentence)
        if sentence_tokens <= target:
            units.append(_Unit(sentence, page, sentence_tokens))
            continue
        words = sentence.split()
        run: list[str] = []
        for word in words:
            if run and count_tokens(" ".join([*run, word])) > target:
                piece = " ".join(run)
                units.append(_Unit(piece, page, count_tokens(piece)))
                run = []
            run.append(word)
        if run:
            piece = " ".join(run)
            units.append(_Unit(piece, page, count_tokens(piece)))
    return units


def chunk_blocks(
    blocks: list[Block], target: int = 350, overlap: int = 40, max_table: int = 700
) -> list[Chunk]:
    builder = _Builder(target=target, overlap=overlap, max_table=max_table)
    for block in blocks:
        if block.kind == "heading":
            builder.heading(block)
        elif block.kind == "table":
            builder.add_table(block)
        else:
            builder.add_text(block)
    builder.flush()
    return builder.chunks
