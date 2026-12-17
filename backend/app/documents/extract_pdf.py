"""PDF text extraction with pdfplumber: page numbers, headings (by font size or bold),
paragraphs, and tables. Repeated page headers and footers are dropped. Pages without
extractable text are reported, not skipped silently."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pdfplumber
from pdfminer.pdfdocument import PDFPasswordIncorrect
from pdfminer.pdfparser import PDFSyntaxError
from pdfplumber.utils.exceptions import PdfminerException

from app.documents.model import Block, Extraction, ExtractionError, PageReport, table_to_text

MIN_PAGE_CHARS = 20
EDGE_FRACTION = 0.08
LINE_TOLERANCE = 3.0


@dataclass
class _Line:
    top: float
    bottom: float
    text: str
    size: float
    bold: bool


def _inside(word: dict[str, Any], bbox: tuple[float, float, float, float]) -> bool:
    x0, top, x1, bottom = bbox
    cx = (float(word["x0"]) + float(word["x1"])) / 2
    cy = (float(word["top"]) + float(word["bottom"])) / 2
    return bool(x0 <= cx <= x1 and top <= cy <= bottom)


def _lines(words: list[dict[str, Any]]) -> list[_Line]:
    words = sorted(words, key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[list[dict[str, Any]]] = []
    for word in words:
        if lines and abs(word["top"] - lines[-1][0]["top"]) <= LINE_TOLERANCE:
            lines[-1].append(word)
        else:
            lines.append([word])
    out = []
    for group in lines:
        group.sort(key=lambda w: w["x0"])
        out.append(
            _Line(
                top=min(w["top"] for w in group),
                bottom=max(w["bottom"] for w in group),
                text=" ".join(w["text"] for w in group),
                size=max(float(w.get("size", 0)) for w in group),
                bold=all("bold" in str(w.get("fontname", "")).lower() for w in group),
            )
        )
    return out


def _page_blocks(
    number: int,
    content: list[_Line],
    tables: list[tuple[float, str]],
    heading_level: Callable[[_Line], int],
) -> list[Block]:
    """Turn one page's lines and tables, in reading order, into blocks."""
    items: list[tuple[float, _Line | str]] = [(ln.top, ln) for ln in content]
    items += [(top, text) for top, text in tables if text]
    items.sort(key=lambda item: item[0])

    blocks: list[Block] = []
    paragraph: list[str] = []
    last_bottom: float | None = None
    last_height = 12.0

    def flush() -> None:
        if paragraph:
            blocks.append(Block("paragraph", " ".join(paragraph), number))
            paragraph.clear()

    for _, item in items:
        if isinstance(item, str):  # a rendered table
            flush()
            blocks.append(Block("table", item, number))
            last_bottom = None
            continue
        level = heading_level(item)
        if level:
            flush()
            prev = blocks[-1] if blocks else None
            close = last_bottom is not None and item.top - last_bottom < (item.bottom - item.top)
            if prev is not None and prev.kind == "heading" and prev.level == level and close:
                prev.text = f"{prev.text} {item.text}"  # a heading wrapped onto two lines
            else:
                blocks.append(Block("heading", item.text, number, level))
            last_bottom = item.bottom
            continue
        gap = item.top - last_bottom if last_bottom is not None else 0.0
        if paragraph and gap > last_height * 0.9:
            flush()
        paragraph.append(item.text)
        last_height = max(item.bottom - item.top, 1.0)
        last_bottom = item.bottom
    flush()
    return blocks


def _boilerplate_key(text: str) -> str:
    return re.sub(r"\d+", "#", " ".join(text.lower().split()))


def extract_pdf(path: Path) -> Extraction:
    try:
        pdf = pdfplumber.open(path)
    except (PdfminerException, PDFPasswordIncorrect, PDFSyntaxError, ValueError, OSError) as exc:
        # pdfplumber wraps pdfminer errors; look at the original cause.
        cause = exc.args[0] if isinstance(exc, PdfminerException) and exc.args else exc
        if isinstance(cause, PDFPasswordIncorrect) or "PDFPasswordIncorrect" in repr(cause):
            raise ExtractionError("The PDF is encrypted. Upload an unencrypted copy.") from exc
        raise ExtractionError(f"The PDF cannot be read: {cause}") from exc

    with pdf:
        if pdf.doc.encryption is not None:
            raise ExtractionError("The PDF is encrypted. Upload an unencrypted copy.")
        page_items: list[tuple[int, float, list[_Line], list[tuple[float, str]], bool]] = []
        for number, page in enumerate(pdf.pages, start=1):
            try:
                found = page.find_tables()
                table_bboxes = [t.bbox for t in found]
                table_texts = [(float(t.bbox[1]), table_to_text(t.extract())) for t in found]
                words = page.extract_words(extra_attrs=["size", "fontname"])
            except Exception as exc:  # pdfminer raises many types on damaged pages
                raise ExtractionError(f"Page {number} cannot be read: {exc}") from exc
            words = [w for w in words if not any(_inside(w, b) for b in table_bboxes)]
            page_items.append(
                (number, float(page.height), _lines(words), table_texts, bool(page.images))
            )

    page_count = len(page_items)
    if page_count == 0:
        raise ExtractionError("The PDF has no pages.")

    # Lines near the top or bottom edge that repeat on at least half the pages are page
    # headers and footers (for example the SYNTHETIC banner and page numbers).
    edge_counts: Counter[str] = Counter()
    for _, height, lines, _, _ in page_items:
        seen = set()
        for line in lines:
            if line.top < height * EDGE_FRACTION or line.bottom > height * (1 - EDGE_FRACTION):
                seen.add(_boilerplate_key(line.text))
        edge_counts.update(seen)
    repeat_threshold = max(2, page_count // 2)
    boilerplate = {k for k, n in edge_counts.items() if n >= repeat_threshold}

    size_weights: Counter[float] = Counter()
    for _, _, lines, _, _ in page_items:
        for line in lines:
            if _boilerplate_key(line.text) not in boilerplate:
                size_weights[round(line.size, 1)] += len(line.text)
    body_size = size_weights.most_common(1)[0][0] if size_weights else 10.0
    heading_sizes = sorted({s for s in size_weights if s >= body_size * 1.15}, reverse=True)

    def heading_level(ln: _Line) -> int:
        size = round(ln.size, 1)
        if size in heading_sizes:
            return heading_sizes.index(size) + 1
        if ln.bold and len(ln.text) <= 100 and not ln.text.rstrip().endswith("."):
            return len(heading_sizes) + 1
        return 0

    blocks: list[Block] = []
    reports: list[PageReport] = []
    for number, _, lines, tables, has_images in page_items:
        content = [ln for ln in lines if _boilerplate_key(ln.text) not in boilerplate]
        chars = sum(len(ln.text) for ln in content) + sum(len(text) for _, text in tables)
        reports.append(
            PageReport(page=number, has_text=chars >= MIN_PAGE_CHARS, has_images=has_images)
        )
        blocks.extend(_page_blocks(number, content, tables, heading_level))

    extraction = Extraction(blocks=blocks, page_count=page_count, pages=reports)
    missing = extraction.pages_without_text
    if len(missing) == page_count:
        raise ExtractionError(
            "No text could be extracted from any page. The PDF may be scanned images; "
            "run OCR on it first."
        )
    if missing:
        scanned = [p.page for p in reports if not p.has_text and p.has_images]
        extraction.warnings.append(
            f"No extractable text on page(s) {', '.join(map(str, missing))}"
            + (
                f" (page(s) {', '.join(map(str, scanned))} contain only images, likely scanned)"
                if scanned
                else ""
            )
            + ". Their content is not searchable."
        )
    return extraction
