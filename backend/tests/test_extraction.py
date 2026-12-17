from __future__ import annotations

from pathlib import Path

import pytest

from app.documents.chunker import chunk_blocks
from app.documents.extract_docx import extract_docx
from app.documents.extract_pdf import extract_pdf
from app.documents.model import Block, ExtractionError, count_tokens
from tests.docs_factory import make_docx, make_pdf, sample_items


def test_pdf_headings_tables_pages_and_no_banner(tmp_path: Path) -> None:
    ex = extract_pdf(make_pdf(tmp_path / "a.pdf", sample_items()))
    assert ex.page_count == 2
    assert ex.pages_without_text == []
    headings = [(b.level, b.text, b.page) for b in ex.blocks if b.kind == "heading"]
    assert headings == [
        (1, "Study ALPHA Report", 1),
        (2, "1. Efficacy", 1),
        (2, "2. Safety", 2),
    ]
    tables = [b for b in ex.blocks if b.kind == "table"]
    assert len(tables) == 1
    assert tables[0].text.splitlines()[0] == "| Endpoint | Value |"
    assert "| ORR | 42.0% |" in tables[0].text
    all_text = " ".join(b.text for b in ex.blocks)
    assert "SYNTHETIC" not in all_text  # repeated page header/footer removed
    assert "hepatotoxicity occurred in 6.1%" in all_text
    safety = next(b for b in ex.blocks if "hepatotoxicity" in b.text)
    assert safety.page == 2


def test_pdf_scanned_page_is_reported(tmp_path: Path) -> None:
    items = [*sample_items(), ("pagebreak",), ("scan", ["SCANNED WORKSHEET", "line two"])]
    ex = extract_pdf(make_pdf(tmp_path / "scan.pdf", items))
    assert ex.page_count == 3
    assert ex.pages_without_text == [3]
    assert ex.pages[2].has_images
    assert any("page(s) 3" in w and "scanned" in w for w in ex.warnings)


def test_pdf_with_only_scanned_pages_fails(tmp_path: Path) -> None:
    # Two pages, so the text banner repeats and is recognised as a page header.
    items = [("scan", ["ONLY AN IMAGE"]), ("pagebreak",), ("scan", ["SECOND IMAGE"])]
    path = make_pdf(tmp_path / "allscan.pdf", items)
    with pytest.raises(ExtractionError, match="No text could be extracted"):
        extract_pdf(path)


def test_corrupt_pdf_fails(tmp_path: Path) -> None:
    path = tmp_path / "bad.pdf"
    path.write_bytes(b"%PDF-1.4\nthis is not really a pdf\n%%EOF")
    with pytest.raises(ExtractionError):
        extract_pdf(path)


def test_encrypted_pdf_fails(tmp_path: Path) -> None:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    path = tmp_path / "enc.pdf"
    # reportlab has no type hints
    c = canvas.Canvas(str(path), pagesize=A4, encrypt="secret-password")
    c.drawString(100, 700, "Confidential text")
    c.save()
    with pytest.raises(ExtractionError, match="encrypted"):
        extract_pdf(path)


def test_docx_headings_tables_and_estimated_pages(tmp_path: Path) -> None:
    ex = extract_docx(make_docx(tmp_path / "a.docx", sample_items("beta")))
    assert ex.page_numbers_estimated
    headings = [(b.level, b.text, b.page) for b in ex.blocks if b.kind == "heading"]
    assert headings == [(1, "Study BETA Report", 1), (2, "1. Efficacy", 1), (2, "2. Safety", 2)]
    table = next(b for b in ex.blocks if b.kind == "table")
    assert "| Median PFS | 9.2 months |" in table.text
    assert "SYNTHETIC" not in " ".join(b.text for b in ex.blocks)  # header part ignored


def test_docx_that_is_not_a_docx_fails(tmp_path: Path) -> None:
    path = tmp_path / "x.docx"
    path.write_bytes(b"not a zip")
    with pytest.raises(ExtractionError):
        extract_docx(path)


# ---- Chunker ------------------------------------------------------------------------


def _para(n: int, words: int = 60) -> Block:
    text = " ".join(f"w{n}x{i}." if i % 12 == 11 else f"w{n}x{i}" for i in range(words))
    return Block("paragraph", text, page=1 + n // 10)


def test_chunks_respect_target_and_never_cross_headings() -> None:
    blocks = [Block("heading", "A", 1, 1)] + [_para(i) for i in range(30)]
    blocks += [Block("heading", "B", 4, 1)] + [_para(100 + i) for i in range(5)]
    chunks = chunk_blocks(blocks, target=350, overlap=40)
    assert len(chunks) > 3
    for c in chunks:
        assert c.token_count <= 350 + 40
        assert c.section_path in (["A"], ["B"])
    b_chunks = [c for c in chunks if c.section_path == ["B"]]
    assert all("w100x0" in c.text or "w10" in c.text for c in b_chunks)
    assert not any("w29x" in c.text for c in b_chunks)  # no overlap across headings


def test_overlap_carries_text_within_a_section() -> None:
    blocks = [Block("heading", "A", 1, 1)] + [_para(i, words=30) for i in range(40)]
    chunks = chunk_blocks(blocks, target=200, overlap=45)
    first_tail = chunks[0].text.split()[-5:]
    assert " ".join(first_tail) in chunks[1].text


def test_no_word_is_split() -> None:
    blocks = [Block("paragraph", "supercalifragilistic " * 500, 1)]
    chunks = chunk_blocks(blocks, target=100, overlap=0)
    for c in chunks:
        assert set(c.text.split()) == {"supercalifragilistic"}


def test_table_stays_whole_with_heading_and_caption() -> None:
    table = "| A | B |\n" + "\n".join(f"| r{i} | v{i} |" for i in range(10))
    blocks = [
        Block("heading", "3. Efficacy", 1, 2),
        Block("paragraph", "Some text before.", 1),
        Block("paragraph", "Table 2. Primary results", 1),
        Block("table", table, 1),
    ]
    chunks = chunk_blocks(blocks)
    table_chunk = next(c for c in chunks if c.kind == "table")
    assert table_chunk.text.startswith("3. Efficacy\nTable 2. Primary results\n| A | B |")
    assert table_chunk.text.endswith("| r9 | v9 |")
    text_chunk = next(c for c in chunks if c.kind == "text")
    assert "Table 2" not in text_chunk.text


def test_large_table_is_split_by_rows_repeating_the_header() -> None:
    header = "| Parameter | Value | Notes |"
    rows = [f"| param{i} | {i}.5 | note text for row {i} with words |" for i in range(200)]
    blocks = [Block("heading", "Big", 1, 1), Block("table", "\n".join([header, *rows]), 1)]
    chunks = chunk_blocks(blocks, max_table=300)
    assert len(chunks) > 3
    seen = []
    for c in chunks:
        assert c.kind == "table"
        assert c.text.splitlines()[1] == header
        assert c.token_count <= 300 + count_tokens(header) + 10
        seen += [ln for ln in c.text.splitlines()[2:]]
    assert seen == rows  # every row exactly once, in order
