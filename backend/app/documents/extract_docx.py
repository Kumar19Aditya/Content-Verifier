"""DOCX text extraction with python-docx: headings (by style), paragraphs, and tables, in
document order. DOCX files have no fixed pages, so page numbers are estimated from explicit
page breaks and are marked as estimated."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any

import docx
from docx.document import Document as DocxDocument
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from app.documents.model import Block, Extraction, ExtractionError, PageReport, table_to_text


def _heading_level(paragraph: Paragraph) -> int:
    style = (paragraph.style.name if paragraph.style is not None else "") or ""
    if style == "Title":
        return 1
    if style.startswith("Heading"):
        suffix = style.removeprefix("Heading").strip()
        return int(suffix) if suffix.isdigit() else 1
    return 0


def _page_breaks(element: Any) -> int:
    """Count explicit page breaks inside a paragraph element (an lxml element)."""
    breaks = 0
    for br in element.iter(qn("w:br")):
        if br.get(qn("w:type")) == "page":
            breaks += 1
    for _ in element.iter(qn("w:lastRenderedPageBreak")):
        breaks += 1
    return breaks


def extract_docx(path: Path) -> Extraction:
    try:
        document: DocxDocument = docx.Document(str(path))
    except (PackageNotFoundError, zipfile.BadZipFile, KeyError, ValueError) as exc:
        raise ExtractionError(f"The DOCX cannot be read: {exc}") from exc

    blocks: list[Block] = []
    page = 1
    pages_with_text: set[int] = set()
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            paragraph = Paragraph(child, document)
            text = " ".join(paragraph.text.split())
            breaks = _page_breaks(child)
            if text:
                level = _heading_level(paragraph)
                if level:
                    blocks.append(Block("heading", text, page, level))
                else:
                    blocks.append(Block("paragraph", text, page))
                pages_with_text.add(page)
            page += breaks
        elif child.tag == qn("w:tbl"):
            table = Table(child, document)
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            text = table_to_text(rows)
            if text:
                blocks.append(Block("table", text, page))
                pages_with_text.add(page)

    if not blocks:
        raise ExtractionError("The DOCX contains no text.")
    page_count = page
    reports = [
        PageReport(page=p, has_text=p in pages_with_text, has_images=False)
        for p in range(1, page_count + 1)
    ]
    extraction = Extraction(
        blocks=blocks, page_count=page_count, pages=reports, page_numbers_estimated=True
    )
    extraction.warnings.append(
        "Page numbers are estimated from page breaks; Word may paginate differently."
    )
    return extraction
