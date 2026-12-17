"""Build small test PDFs and DOCX files with the synthetic-dossier writers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from make_synthetic import Doc, p, write_docx, write_pdf  # type: ignore[import-not-found]

Item = tuple[Any, ...]


def make_pdf(path: Path, items: list[Item], title: str = "Test Document") -> Path:
    write_pdf(Doc(path.name, title, "clinical", items), path)
    return path


def make_docx(path: Path, items: list[Item], title: str = "Test Document") -> Path:
    write_docx(Doc(path.name, title, "clinical", items), path)
    return path


def sample_items(marker: str = "alpha") -> list[Item]:
    return [
        ("h1", f"Study {marker.upper()} Report"),
        ("h2", "1. Efficacy"),
        p(
            f"The {marker} study showed a response rate of 42.0% in 212 patients. Median "
            "progression-free survival was 9.2 months."
        ),
        (
            "table",
            "Table 1. Results",
            [
                ["Endpoint", "Value"],
                ["ORR", "42.0%"],
                ["Median PFS", "9.2 months"],
            ],
        ),
        ("pagebreak",),
        ("h2", "2. Safety"),
        p(f"In the {marker} study, grade 3 hepatotoxicity occurred in 6.1% of patients."),
    ]


def long_items(sections: int, paragraphs: int) -> list[Item]:
    items: list[Item] = [("h1", "Long Test Document")]
    for s in range(sections):
        items.append(("h2", f"Section {s + 1}"))
        for n in range(paragraphs):
            items.append(
                p(
                    f"Paragraph {n + 1} of section {s + 1} describes observation number "
                    f"{s * 100 + n} in enough words to make the chunker work across several "
                    "chunks for this section, including numbers such as 12.5 mg and 37 percent "
                    "for realism."
                )
            )
    return items
