"""Human labels: an independent check on the automated claim judge.

    cd backend && ../.venv/Scripts/python ../eval/human_agreement.py --sample   # create sheet
    cd backend && ../.venv/Scripts/python ../eval/human_agreement.py            # score it

--sample writes eval/labels/human_sample.csv: a random sample (seed 11) of 20 claims from the
live drafts with the question, the claim, its cited quotes and passages, and the app's
status. Fill in `human_label` (supported / partial / unsupported) by reading the passage.
Without --sample, compares your labels with the app's statuses and writes
eval/reports/human_agreement.md.
"""

from __future__ import annotations

import csv
import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from bson import ObjectId  # noqa: E402
from pymongo import MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402

SHEET = ROOT / "eval" / "labels" / "human_sample.csv"
REPORT = ROOT / "eval" / "reports" / "human_agreement.md"
FIELDS = [
    "sample_id",
    "question_label",
    "question",
    "claim",
    "cited_quotes",
    "cited_passages",
    "app_status",
    "human_label",
    "notes",
]
APP_TO_HUMAN = {"supported": "supported", "needs_review": "partial", "unsupported": "unsupported"}


def sample() -> int:
    settings = get_settings()
    db = MongoClient(settings.mongodb_uri)[settings.mongodb_db]
    results = json.loads((ROOT / "eval/results/drafts_live.json").read_text("utf-8"))
    rows = []
    for label, r in results.items():
        if label == "injection" or not r.get("draft_id"):
            continue
        draft = db.drafts.find_one({"_id": ObjectId(r["draft_id"])})
        for claim in (draft or {}).get("claims", []):
            ids = [x["chunk_id"] for x in claim["citations"]]
            passages = " || ".join(c["text"] for c in db.chunks.find({"_id": {"$in": ids}}))
            rows.append(
                {
                    "question_label": label,
                    "question": r["question"],
                    "claim": claim["text"],
                    "cited_quotes": " || ".join(x["quote"] for x in claim["citations"]),
                    "cited_passages": passages,
                    "app_status": claim["status"],
                    "human_label": "",
                    "notes": "",
                }
            )
    random.Random(11).shuffle(rows)
    chosen = rows[:20]
    SHEET.parent.mkdir(parents=True, exist_ok=True)
    if SHEET.exists() and any(
        r.get("human_label") for r in csv.DictReader(SHEET.open(encoding="utf-8"))
    ):
        print(f"{SHEET} already has labels; not overwriting.")
        return 1
    with SHEET.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        writer.writeheader()
        for i, row in enumerate(chosen, start=1):
            writer.writerow({"sample_id": i, **row})
    print(f"Wrote {len(chosen)} claims to {SHEET}. Fill in human_label for each row.")
    return 0


def score() -> int:
    rows = list(csv.DictReader(SHEET.open(encoding="utf-8")))
    labelled = [r for r in rows if r["human_label"].strip()]
    if not labelled:
        print("No human labels yet.")
        return 1
    pairs = [
        (APP_TO_HUMAN.get(r["app_status"], r["app_status"]), r["human_label"].strip().lower())
        for r in labelled
    ]
    agree = sum(a == h for a, h in pairs)
    over = [
        r
        for r, (a, h) in zip(labelled, pairs, strict=True)
        if a == "supported" and h != "supported"
    ]
    lines = [
        f"Human labels: {len(labelled)} of {len(rows)} sampled claims labelled. "
        f"Agreement with the app: {agree}/{len(labelled)} ({agree / len(labelled):.0%}). "
        f"Human label counts: {dict(Counter(h for _, h in pairs))}. "
        f"Claims the app called supported but the human did not: {len(over)}.\n"
    ]
    lines += [
        f"- #{r['sample_id']} ({r['question_label']}): {r['claim'][:120]} - "
        f"human: {r['human_label']}"
        for r in over
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(sample() if "--sample" in sys.argv else score())
