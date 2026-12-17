"""Download FDA complete response letters (CRLs) from openFDA and prepare 10 as letters.

    python scripts/fetch_fda_crl.py

Source: https://api.fda.gov/transparency/crl.json (public). The live response (inspected
17 December 2026) has `meta.results.total` and `results[]` with: letter_date (MM/DD/YYYY),
letter_type, file_name, company_name, application_number (list), approval_status, and
`text` (OCR text; page breaks appear as a line "Page N").

Writes (git-ignored):
  data/raw/fda_crl/crl_all.json        every letter, as downloaded
  data/raw/fda_crl/letters/*.pdf       10 selected letters rendered as PDFs, one PDF page per
                                       original page, marked PUBLIC FDA LETTER
  data/raw/fda_crl/letters/manifest.json

Selection (deterministic): letter_type COMPLETE RESPONSE, text between 2,500 and 9,000
characters (so splitting stays within the free Groq budget), newest first, one letter per
application number.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "raw" / "fda_crl"
API = "https://api.fda.gov/transparency/crl.json"
PAGE_SIZE = 100
SELECT = 10
PAGE_MARK = re.compile(r"^\s*Page\s+(\d+)\s*$", re.MULTILINE)


def fetch_all() -> list[dict]:
    results: list[dict] = []
    skip = 0
    total = None
    while total is None or skip < total:
        url = f"{API}?{urllib.parse.urlencode({'limit': PAGE_SIZE, 'skip': skip})}"
        # Fixed https URL to the public openFDA API.
        request = urllib.request.Request(  # noqa: S310
            url, headers={"User-Agent": "ha-copilot-local/0.1"}
        )
        with urllib.request.urlopen(request, timeout=60) as response:  # noqa: S310
            data = json.loads(response.read())
        total = int(data["meta"]["results"]["total"])
        results.extend(data["results"])
        skip += PAGE_SIZE
        print(f"  fetched {len(results)}/{total}")
        time.sleep(1.0)  # be polite to the public API
    return results


def parse_date(value: str) -> datetime:
    return datetime.strptime(value, "%m/%d/%Y")


def select(letters: list[dict]) -> list[dict]:
    candidates = [
        r
        for r in letters
        if r.get("letter_type") == "COMPLETE RESPONSE"
        and 2_500 <= len(r.get("text") or "") <= 9_000
        and r.get("letter_date")
    ]
    candidates.sort(key=lambda r: parse_date(r["letter_date"]), reverse=True)
    chosen, seen = [], set()
    for r in candidates:
        app = (r.get("application_number") or ["?"])[0]
        if app in seen:
            continue
        seen.add(app)
        chosen.append(r)
        if len(chosen) == SELECT:
            break
    return chosen


def split_pages(text: str) -> list[str]:
    """Split OCR text at the 'Page N' marker lines into pages."""
    pages, last = [], 0
    for match in PAGE_MARK.finditer(text):
        # The header line just before "Page N" (e.g. "NDA 218607") belongs to the new page.
        start = text.rfind("\n", 0, max(match.start() - 1, 0))
        start = last if start < last else start
        pages.append(text[last:start])
        last = start
    pages.append(text[last:])
    return [p.strip() for p in pages if p.strip()]


def render_pdf(letter: dict, path: Path) -> int:
    from reportlab.lib.pagesizes import letter as LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate

    body = ParagraphStyle("b", fontName="Helvetica", fontSize=10, leading=13.5, spaceAfter=6)
    banner = f"PUBLIC FDA LETTER (openFDA) - {letter.get('file_name', '')}"

    def on_page(canvas, document):  # type: ignore[no-untyped-def]
        canvas.saveState()
        canvas.setFont("Helvetica-Bold", 8)
        canvas.drawString(20 * mm, LETTER[1] - 12 * mm, banner)
        canvas.restoreState()

    story = []
    pages = split_pages(letter["text"])
    for index, page in enumerate(pages):
        if index:
            story.append(PageBreak())
        for block in re.split(r"\n\s*\n", page):
            text = " ".join(block.split())
            if text:
                story.append(Paragraph(escape(text), body))
    SimpleDocTemplate(
        str(path), pagesize=LETTER, topMargin=22 * mm, invariant=1, title=banner
    ).build(story, onFirstPage=on_page, onLaterPages=on_page)
    return len(pages)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    cache = OUT / "crl_all.json"
    if cache.exists() and "--refresh" not in sys.argv:
        letters = json.loads(cache.read_text(encoding="utf-8"))
        print(f"  using {len(letters)} letters from {cache} (pass --refresh to download again)")
    else:
        letters = fetch_all()
        cache.write_text(json.dumps(letters, indent=1), encoding="utf-8")
    chosen = select(letters)
    out_dir = OUT / "letters"
    out_dir.mkdir(exist_ok=True)
    manifest = []
    for r in chosen:
        app = re.sub(r"[^A-Za-z0-9-]+", "_", (r.get("application_number") or ["unknown"])[0])
        app = app.strip("_")
        date = parse_date(r["letter_date"]).date().isoformat()
        file = f"FDA_CRL_{app}_{date}.pdf"
        pages = render_pdf(r, out_dir / file)
        manifest.append(
            {
                "file": file,
                "regulator": "FDA",
                "country": "US",
                "received_date": date,
                "deadline": None,
                "title": "FDA Complete Response Letter "
                + (r.get("application_number") or [app])[0],
                "company": r.get("company_name"),
                "source_file": r.get("file_name"),
                "pages": pages,
                "characters": len(r["text"]),
            }
        )
        print(f"  {file}: {pages} pages, {len(r['text'])} characters")
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Saved {len(letters)} letters; prepared {len(manifest)} in {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
