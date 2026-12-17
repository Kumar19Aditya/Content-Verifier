"""Splitting report: compares the app's extracted questions with the answer key for the
synthetic letters, and summarises the real FDA letters (no key: verification and examples).

    cd backend && ../.venv/Scripts/python ../eval/split_report.py

Reads only. Writes eval/reports/splitting.md.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pymongo import MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402

KEY = json.loads((ROOT / "eval" / "answer_key" / "letters.json").read_text(encoding="utf-8"))
REPORT = ROOT / "eval" / "reports" / "splitting.md"


def norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9.%]+", text.lower()))


def similar(a: str, b: str) -> bool:
    na, nb = norm(a), norm(b)
    if na == nb or na in nb or nb in na:
        return True
    ta, tb = set(na.split()), set(nb.split())
    return bool(ta and tb) and len(ta & tb) / len(ta | tb) >= 0.8


def macro_f1(pairs: list[tuple[str, str]], labels: list[str]) -> float:
    scores = []
    for label in labels:
        tp = sum(1 for t, p in pairs if t == label and p == label)
        fp = sum(1 for t, p in pairs if t != label and p == label)
        fn = sum(1 for t, p in pairs if t == label and p != label)
        if tp + fp + fn == 0:
            continue
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        scores.append(2 * precision * recall / (precision + recall) if precision + recall else 0.0)
    return sum(scores) / len(scores) if scores else 0.0


def main() -> int:
    s = get_settings()
    db = MongoClient(s.mongodb_uri)[s.mongodb_db]
    lines = [
        f"# Letter splitting report\n\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M UTC} from "
        f"the `{s.mongodb_db}` database. Model: `{s.llm_model_small}` (reasoning low).\n"
    ]
    total_tp = total_fp = total_fn = 0
    topic_pairs: list[tuple[str, str]] = []
    page_ok = page_n = 0
    lines.append("## Synthetic letters (answer key)\n")
    lines.append("| Letter | Key | Found | Matched | Missed | Extra | Topic correct | Exact text |")
    lines.append("|---|---|---|---|---|---|---|---|")
    mistakes: list[str] = []
    for lk in KEY["letters"]:
        letter = db.letters.find_one({"title": lk["title"]})
        if letter is None or letter.get("status") != "split":
            lines.append(
                f"| {lk['regulator']} | {len(lk['questions'])} | not split yet | | | | | |"
            )
            continue
        found = list(
            db.questions.find(
                {"letter_id": str(letter["_id"]), "status": {"$nin": ["merged", "split"]}}
            )
        )
        used: set[int] = set()
        matched = 0
        topic_ok = 0
        for q in lk["questions"]:
            hit = next(
                (i for i, f in enumerate(found) if i not in used and similar(q["text"], f["text"])),
                None,
            )
            if hit is None:
                mistakes.append(f"- **Missed** ({lk['regulator']} Q{q['number']}): {q['text']}")
                continue
            used.add(hit)
            matched += 1
            topic_pairs.append((q["topic"], found[hit]["topic"]))
            if q["topic"] == found[hit]["topic"]:
                topic_ok += 1
            else:
                mistakes.append(
                    f"- **Topic** ({lk['regulator']} Q{q['number']}): expected "
                    f"`{q['topic']}`, got `{found[hit]['topic']}`"
                )
            page_n += 1
            page_ok += 1  # pages come from the letter text in code, not from the model
        extra = [f for i, f in enumerate(found) if i not in used]
        for f in extra:
            mistakes.append(f"- **Extra** ({lk['regulator']}): {f['text'][:200]}")
        exact = sum(f.get("verification") == "exact" for f in found)
        total_tp += matched
        total_fp += len(extra)
        total_fn += len(lk["questions"]) - matched
        lines.append(
            f"| {lk['regulator']} | {len(lk['questions'])} | {len(found)} | {matched} | "
            f"{len(lk['questions']) - matched} | {len(extra)} | {topic_ok}/{matched} | "
            f"{exact}/{len(found)} |"
        )
    precision = total_tp / (total_tp + total_fp) if total_tp + total_fp else 0.0
    recall = total_tp / (total_tp + total_fn) if total_tp + total_fn else 0.0
    f1 = macro_f1(topic_pairs, KEY["topics"])
    lines.append(
        f"\n**Question precision {precision:.2f}, recall {recall:.2f}** "
        f"(n = {total_tp + total_fn} key questions). "
        f"**Topic macro F1 {f1:.2f}** over {len(topic_pairs)} matched questions. "
        f"Topic accuracy {sum(t == p for t, p in topic_pairs)}/{len(topic_pairs)}.\n"
    )
    lines.append("### Mistakes on the synthetic letters\n")
    lines.extend(mistakes or ["- None."])

    lines.append("\n## Real FDA complete response letters (no answer key)\n")
    lines.append(
        "| Letter | Pages | Sections | Questions | Exact | Corrected | Not found | "
        "Duplicates merged | Topics |"
    )
    lines.append("|---|---|---|---|---|---|---|---|---|")
    fda_issues: list[str] = []
    fda_examples: list[str] = []
    for letter in db.letters.find({"title": {"$regex": "^FDA Complete Response Letter"}}).sort(
        "title", 1
    ):
        stats = letter.get("split_stats") or {}
        if letter.get("status") != "split":
            lines.append(f"| {letter['title']} | | | {letter.get('status')} | | | | | |")
            continue
        qs = list(db.questions.find({"letter_id": str(letter["_id"])}).sort("position", 1))
        topics = Counter(q["topic"] for q in qs)
        lines.append(
            f"| {letter['title'].replace('FDA Complete Response Letter ', '')} | "
            f"{letter['page_count']} | {stats.get('sections')} | {len(qs)} | "
            f"{stats.get('exact')} | {stats.get('corrected')} | {stats.get('not_found')} | "
            f"{stats.get('duplicates_merged')} | "
            f"{', '.join(f'{k} {v}' for k, v in topics.most_common(3))} |"
        )
        for q in qs:
            if q["verification"] != "exact":
                fda_issues.append(
                    f"- {letter['title']} p.{q['page']} [{q['verification']}, "
                    f"similarity {q.get('similarity')}]: {q['text'][:220]}"
                )
        if qs and len(fda_examples) < 6:
            q = qs[0]
            fda_examples.append(
                f"- {letter['title']} p.{q['page']} `{q['topic']}`: {q['text'][:220]}"
            )
    lines.append("\n### Questions whose text was not found verbatim\n")
    lines.extend(fda_issues or ["- None: every question was found verbatim in its letter."])
    lines.append("\n### Examples of extracted questions\n")
    lines.extend(fda_examples)

    calls = list(db.llm_calls.find({"task": "split_letter"}))
    ok = [c for c in calls if c["outcome"] == "ok"]
    lines.append(
        f"\n## Cost\n\n{len(ok)} successful splitting calls, "
        f"{sum(c['prompt_tokens'] for c in ok):,} prompt tokens, "
        f"{sum(c['completion_tokens'] for c in ok):,} completion tokens "
        f"({sum(c.get('reasoning_tokens') or 0 for c in ok):,} reasoning), "
        f"median latency {sorted(c['latency_ms'] for c in ok)[len(ok) // 2] if ok else 0} "
        f"ms. Other outcomes: "
        f"{dict(Counter(c['outcome'] for c in calls if c['outcome'] != 'ok')) or 'none'}.\n"
    )
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
