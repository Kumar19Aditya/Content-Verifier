"""Letter splitting: sections with overlap, LLM extraction, duplicate merging, and checks in
code that every question's text really appears in the letter."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.documents.model import count_tokens
from app.letters.topics import Topic

SECTION_TOKENS = 1_400
OVERLAP_TOKENS = 200
FUZZY_ACCEPT = 0.92
_NUMBERING = re.compile(r"^\s*(?:\(?[0-9]{1,3}[.)]|\(?[a-zA-Z][.)]|[ivxIVX]{1,4}[.)]|[•●▪\-–])\s+")  # noqa: RUF001
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class ExtractedQuestion(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: str = Field(description="The question copied exactly from the letter")
    page: int = Field(description="Page number from the nearest [Page N] marker")
    topic: Topic
    deadline: str | None = Field(description="YYYY-MM-DD if a date is stated for this question")


class SplitOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    questions: list[ExtractedQuestion]
    response_due_date: str | None = Field(description="Overall response date, YYYY-MM-DD")


@dataclass
class Page:
    number: int
    text: str


@dataclass
class Section:
    index: int
    text: str
    pages: list[int]


def normalize(text: str) -> str:
    """Whitespace-insensitive form used for matching. Also joins words hyphenated across
    lines and unifies typographic quotes and dashes."""
    text = text.replace("­", "")
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)
    text = text.translate(
        str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-"})  # noqa: RUF001
    )
    return " ".join(text.split())


def strip_numbering(text: str) -> str:
    return _NUMBERING.sub("", text.strip(), count=1)


def build_sections(
    pages: list[Page], budget: int = SECTION_TOKENS, overlap: int = OVERLAP_TOKENS
) -> list[Section]:
    """Pack paragraphs into sections of at most `budget` tokens, each starting with the
    last ~`overlap` tokens of the previous one. Page markers are kept in the text."""
    units: list[tuple[int, str]] = []
    for page in pages:
        for para in re.split(r"\n\s*\n|(?<=[.:;?])\n", page.text):
            para = " ".join(para.split())
            if para:
                units.append((page.number, para))
    sections: list[Section] = []
    current: list[tuple[int, str]] = []

    def render(chunk: list[tuple[int, str]]) -> str:
        lines, last_page = [], None
        for page_no, para in chunk:
            if page_no != last_page:
                lines.append(f"[Page {page_no}]")
                last_page = page_no
            lines.append(para)
        return "\n".join(lines)

    def size(chunk: list[tuple[int, str]]) -> int:
        return count_tokens(render(chunk))

    fresh = 0
    for unit in units:
        if fresh and size([*current, unit]) > budget:
            sections.append(
                Section(len(sections), render(current), sorted({p for p, _ in current}))
            )
            carry: list[tuple[int, str]] = []
            for item in reversed(current):
                if size([item, *carry]) > overlap:
                    break
                carry.insert(0, item)
            current, fresh = carry, 0
        current.append(unit)
        fresh += 1
    if fresh:
        sections.append(Section(len(sections), render(current), sorted({p for p, _ in current})))
    return sections


@dataclass
class Located:
    text: str
    page: int
    offset: int
    verification: Literal["exact", "corrected", "not_found"]
    similarity: float


@dataclass
class LetterIndex:
    """Normalised letter text with a map from character offset to page number."""

    pages: list[Page]
    text: str = ""
    page_starts: list[tuple[int, int]] = field(default_factory=list)

    def __post_init__(self) -> None:
        parts = []
        position = 0
        for page in self.pages:
            norm = normalize(page.text)
            self.page_starts.append((position, page.number))
            parts.append(norm)
            position += len(norm) + 1
        self.text = " ".join(parts)
        self.words = self.text.split(" ")
        self.word_offsets = []
        offset = 0
        for word in self.words:
            self.word_offsets.append(offset)
            offset += len(word) + 1

    def page_at(self, offset: int) -> int:
        page = self.pages[0].number if self.pages else 1
        for start, number in self.page_starts:
            if start <= offset:
                page = number
        return page

    def locate(self, question: str) -> Located:
        target = normalize(strip_numbering(question))
        if not target:
            return Located(question, self.page_at(0), 0, "not_found", 0.0)
        found = self.text.find(target)
        if found >= 0:
            return Located(target, self.page_at(found), found, "exact", 1.0)
        # Fuzzy: compare word windows of similar length around likely anchors.
        q_words = target.split(" ")
        n = len(q_words)
        best = (0.0, 0, 0)
        anchors = {i for i, w in enumerate(self.words) if w == q_words[0]}
        anchors |= {max(i - n + 1, 0) for i, w in enumerate(self.words) if w == q_words[-1]}
        matcher = difflib.SequenceMatcher(autojunk=False)
        matcher.set_seq2(target)
        for start in anchors:
            for length in range(max(n - 3, 1), n + 4):
                end = min(start + length, len(self.words))
                candidate = " ".join(self.words[start:end])
                matcher.set_seq1(candidate)
                if matcher.real_quick_ratio() < best[0]:
                    continue
                ratio = matcher.ratio()
                if ratio > best[0]:
                    best = (ratio, start, end)
        ratio, start, end = best
        if ratio >= FUZZY_ACCEPT:
            span = " ".join(self.words[start:end])
            offset = self.word_offsets[start]
            return Located(span, self.page_at(offset), offset, "corrected", round(ratio, 3))
        offset = self.word_offsets[start] if ratio > 0 else 0
        return Located(target, self.page_at(offset), offset, "not_found", round(ratio, 3))


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def is_duplicate(a: str, b: str) -> bool:
    na, nb = normalize(a).lower(), normalize(b).lower()
    if na == nb or na in nb or nb in na:
        return True
    ta, tb = _tokens(na), _tokens(nb)
    if not ta or not tb:
        return False
    return len(ta & tb) / len(ta | tb) >= 0.85


@dataclass
class Candidate:
    text: str
    page: int
    topic: str
    deadline: str | None
    offset: int
    verification: str
    similarity: float
    section: int


def merge_candidates(candidates: list[Candidate]) -> tuple[list[Candidate], int]:
    """Drop duplicates from overlapping sections, keeping the better-verified, longer text.
    Returns the kept questions in letter order and how many duplicates were merged."""
    rank = {"exact": 2, "corrected": 1, "not_found": 0}
    kept: list[Candidate] = []
    merged = 0
    for cand in sorted(candidates, key=lambda c: (c.offset, -len(c.text))):
        twin = next((k for k in kept if is_duplicate(k.text, cand.text)), None)
        if twin is None:
            kept.append(cand)
            continue
        merged += 1
        better = (rank[cand.verification], len(cand.text)) > (
            rank[twin.verification],
            len(twin.text),
        )
        if better:
            kept[kept.index(twin)] = cand
    kept.sort(key=lambda c: c.offset)
    return kept, merged


def clean_date(value: str | None) -> str | None:
    return value if value and _DATE.match(value) else None
