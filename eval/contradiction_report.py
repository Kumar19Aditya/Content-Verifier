"""Contradiction report: planted contradictions found, missed, and falsely flagged.

    cd backend && ../.venv/Scripts/python ../eval/contradiction_report.py

Reads only. Writes eval/reports/contradictions.md.

A detected conflict counts toward a planted contradiction when its metric matches and its two
values are the planted pair (for example 42.0% vs 44.0%). Several detected conflicts can
point to one planted problem (the same wrong value seen from two sources); those are listed
as "also detected", not as false alarms. A detected conflict whose value pair matches no
planted contradiction is a false alarm.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pymongo import MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402

KEY_DIR = ROOT / "eval" / "answer_key"
REPORT = ROOT / "eval" / "reports" / "contradictions.md"
METRIC = {
    "C-DOC-1": "orr",
    "C-DOC-2": "dose_regimen",
    "C-DOC-3": "grade3_hepatotoxicity_rate",
    "C-DOC-4": "shelf_life",
    "C-DOC-5": "batch_size",
    "C-CTRY-1": "orr",
    "C-CTRY-2": "grade3_hepatotoxicity_rate",
    "C-CTRY-3": "shelf_life",
    "C-CTRY-4": "median_pfs",
}


def signature(value: str) -> str:
    text = value.lower()
    if "twice" in text:
        return "twice"
    if "once" in text:
        return "once"
    nums = re.findall(r"\d+(?:\.\d+)?", text.replace(",", ""))
    return str(float(nums[0])) if nums else text


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]
    s = get_settings()
    db = MongoClient(s.mongodb_uri)[s.mongodb_db]
    planted = (
        json.loads((KEY_DIR / "document_contradictions.json").read_text("utf-8"))["contradictions"]
        + json.loads((KEY_DIR / "country_contradictions.json").read_text("utf-8"))["contradictions"]
    )
    targets = {
        p["id"]: (METRIC[p["id"]], frozenset(signature(x["value"]) for x in p["statements"]))
        for p in planted
    }
    product = db.products.find_one({"name": "Examplinib"})
    conflicts = list(db.conflicts.find({"product_id": str(product["_id"])})) if product else []
    found: dict[str, list[dict]] = {k: [] for k in targets}
    false_alarms = []
    for c in conflicts:
        pair = frozenset(
            {signature(c["statement_a"]["value"]), signature(c["statement_b"]["value"])}
        )
        hits = [
            pid
            for pid, (metric, values) in targets.items()
            if metric == c["metric"] and values == pair
        ]
        if hits:
            for pid in hits:
                found[pid].append(c)
        else:
            false_alarms.append(c)
    detected = [pid for pid, cs in found.items() if cs]
    missed = [pid for pid, cs in found.items() if not cs]
    true_conflicts = len(conflicts) - len(false_alarms)
    precision = true_conflicts / len(conflicts) if conflicts else 0.0
    recall = len(detected) / len(targets)
    facts = db.facts.count_documents({"product_id": str(product["_id"])}) if product else 0
    calls = list(
        db.llm_calls.find({"task": {"$in": ["extract_facts", "judge_conflict"]}, "outcome": "ok"})
    )
    lines = [
        f"# Contradiction report\n\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M UTC}. "
        f"{facts} verified facts extracted. {len(conflicts)} conflicts detected "
        f"({sum(c['detected_by'] == 'code' for c in conflicts)} by code comparison, "
        f"{sum(c['detected_by'] == 'llm' for c in conflicts)} judged by "
        f"`{s.llm_model_large}`). {len(calls)} LLM calls.\n",
        f"- **Planted contradictions found: {len(detected)}/{len(targets)}** (recall {recall:.2f})",
        f"- Missed: {len(missed)} {missed or ''}",
        f"- Falsely flagged: {len(false_alarms)} of {len(conflicts)} detected "
        f"(precision {precision:.2f})\n",
        "## Planted contradictions\n",
        "| ID | Metric | Planted values | Found | Detected as |",
        "|---|---|---|---|---|",
    ]
    for p in planted:
        cs = found[p["id"]]
        values = " vs ".join(x["value"] for x in p["statements"])
        how = "; ".join(
            f"{c['statement_a']['label']} vs {c['statement_b']['label']} "
            f"({c['detected_by']}, {c['severity']})"
            for c in cs[:3]
        )
        lines.append(
            f"| {p['id']} | {METRIC[p['id']]} | {values} | {'yes' if cs else '**no**'} | {how} |"
        )
    lines.append("\n## False alarms\n")
    lines.extend(
        f"- {c['metric']}: {c['statement_a']['label']} `{c['statement_a']['value']}` vs "
        f"{c['statement_b']['label']} `{c['statement_b']['value']}` ({c['detected_by']}): "
        f"{c['reason']}"
        for c in false_alarms
    ) if false_alarms else lines.append("- None.")
    nc = [c for c in conflicts if "43.1" in (c["statement_a"]["value"] + c["statement_b"]["value"])]
    lines.append(
        f"\nThe planted non-conflict (MHRA 43.1% at a later data cutoff) was "
        f"{'**flagged**' if nc else 'correctly not flagged'}.\n"
    )
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
