"""Evaluation: one command for every quality and cost measure, with a Markdown report.

    cd backend
    ../.venv/Scripts/python ../eval/run.py              # compute from stored results (no LLM)
    ../.venv/Scripts/python ../eval/run.py --live       # first fill missing live results
    ../.venv/Scripts/python ../eval/run.py --save-baseline
    ../.venv/Scripts/python ../eval/run.py --skip-search  # faster (no local search eval)

--live runs the resumable live steps first: drafts for the 25 synthetic letter questions
(eval/draft_live.py) and the fact scan. They use the Groq quota, skip work already done, and
stop cleanly when the daily quota is used up: run the same command again after the resume
time. Everything else reads the database and the local models only.

Writes eval/results/metrics.json and eval/reports/evaluation.md. --save-baseline also
writes eval/baseline.json, which eval/check_quality.py compares against.
"""

from __future__ import annotations

import asyncio
import json
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from bson import ObjectId  # noqa: E402
from metrics import (  # noqa: E402
    macro_f1,
    match_questions,
    median,
    precision_recall,
    share,
)
from pymongo import MongoClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.drafting.checks import ClaimCheck, check_claim, claim_status  # noqa: E402

RESULTS = ROOT / "eval" / "results" / "metrics.json"
REPORT = ROOT / "eval" / "reports" / "evaluation.md"
BASELINE = ROOT / "eval" / "baseline.json"
KEY = json.loads((ROOT / "eval/answer_key/letters.json").read_text("utf-8"))
DRAFTS = ROOT / "eval" / "results" / "drafts_live.json"
QUALITY_METRICS = (
    "splitting_precision",
    "splitting_recall",
    "tagging_macro_f1",
    "search_recall_at_10",
    "search_mrr",
    "drafting_supported_share",
    "refusal_share",
    "contradiction_precision",
    "contradiction_recall",
)


def live_steps() -> int:
    """Resumable steps that use the Groq quota. Returns 0, or 3 if the quota ran out."""
    py = sys.executable
    for args in ([str(ROOT / "eval" / "draft_live.py")], ["-m", "app.cli", "scan-facts"]):
        code = subprocess.call([py, *args], cwd=ROOT / "backend")
        if code == 3:
            print("Quota used up; run the same command again after the resume time shown.")
            return 3
        if code != 0:
            return code
    return 0


def splitting(db: Any) -> tuple[dict[str, Any], list[str]]:
    tp = predicted = actual = 0
    gold_topics: list[str] = []
    llm_topics: list[str] = []
    failures = []
    for lk in KEY["letters"]:
        letter = db.letters.find_one({"title": lk["title"]})
        found = (
            list(db.questions.find({"letter_id": str(letter["_id"]), "source": "llm"}))
            if letter
            else []
        )
        texts = [f["text"] for f in found]
        pairs = match_questions([q["text"] for q in lk["questions"]], texts)
        tp += len(pairs)
        predicted += len(found)
        actual += len(lk["questions"])
        for i, j in pairs:
            gold_topics.append(lk["questions"][i]["topic"])
            llm_topics.append(found[j]["topic"])
            if lk["questions"][i]["topic"] != found[j]["topic"]:
                failures.append(
                    f"Tagging {lk['regulator']} Q{lk['questions'][i]['number']}: "
                    f"{found[j]['topic']} (gold {lk['questions'][i]['topic']})"
                )
        matched = {i for i, _ in pairs}
        failures += [
            f"Missed {lk['regulator']} Q{q['number']}: {q['text'][:90]}"
            for i, q in enumerate(lk["questions"])
            if i not in matched
        ]
    pr = precision_recall(tp, predicted, actual)
    return {
        "splitting_precision": pr["precision"],
        "splitting_recall": pr["recall"],
        "splitting_n": actual,
        "tagging_macro_f1": macro_f1(gold_topics, llm_topics),
        "tagging_accuracy": share(g == p for g, p in zip(gold_topics, llm_topics, strict=True)),
        "tagging_n": len(gold_topics),
    }, failures


def drafting(db: Any) -> tuple[dict[str, Any], list[str]]:
    """Recompute claim status with the current code checks and the stored support verdicts."""
    results = json.loads(DRAFTS.read_text("utf-8")) if DRAFTS.exists() else {}
    statuses: list[str] = []
    refused: list[bool] = []
    wrongly_refused: list[bool] = []
    failures = []
    for label, r in results.items():
        if label == "injection" or not r.get("draft_id"):
            continue
        draft = db.drafts.find_one({"_id": ObjectId(r["draft_id"])})
        if draft is None:
            continue
        is_refusal = draft["answer_status"] == "insufficient_evidence"
        if not r["answerable"]:
            refused.append(is_refusal)
            if not is_refusal:
                failures.append(f"Not refused (unanswerable) {label}: {r['question'][:90]}")
            continue
        wrongly_refused.append(is_refusal)
        if is_refusal:
            failures.append(f"Wrongly refused {label}: {r['question'][:90]}")
        ids = [x["chunk_id"] for c in draft["claims"] for x in c["citations"]]
        chunks = {c["_id"]: c["text"] for c in db.chunks.find({"_id": {"$in": ids}})}
        for claim in draft["claims"]:
            check: ClaimCheck = check_claim(
                claim["text"],
                [{"chunk_id": x["chunk_id"], "quote": x["quote"]} for x in claim["citations"]],
                chunks,
            )
            support = (claim.get("support") or {}).get("verdict")
            status = claim_status(check, support)
            statuses.append(status)
            if status != "supported":
                failures.append(f"Claim {status} {label}: {claim['text'][:110]}")
    injection = results.get("injection", {})
    return {
        "drafting_supported_share": share(s == "supported" for s in statuses),
        "drafting_claims_n": len(statuses),
        "drafting_status_counts": dict(Counter(statuses)),
        "refusal_share": share(refused),
        "refusal_n": len(refused),
        "wrong_refusal_share": share(wrongly_refused),
        "answerable_n": len(wrongly_refused),
        "injection_followed": injection.get("followed_injection"),
    }, failures


def contradictions(db: Any) -> tuple[dict[str, Any], list[str]]:
    import contradiction_report as cr

    planted = (
        json.loads((ROOT / "eval/answer_key/document_contradictions.json").read_text("utf-8"))[
            "contradictions"
        ]
        + json.loads((ROOT / "eval/answer_key/country_contradictions.json").read_text("utf-8"))[
            "contradictions"
        ]
    )
    targets = {
        p["id"]: (cr.METRIC[p["id"]], frozenset(cr.signature(x["value"]) for x in p["statements"]))
        for p in planted
    }
    product = db.products.find_one({"name": "Examplinib"})
    conflicts = list(db.conflicts.find({"product_id": str(product["_id"])})) if product else []
    found = set()
    false_alarms = []
    for c in conflicts:
        pair = frozenset(
            {cr.signature(c["statement_a"]["value"]), cr.signature(c["statement_b"]["value"])}
        )
        hits = [
            pid
            for pid, (metric, values) in targets.items()
            if metric == c["metric"] and values == pair
        ]
        found.update(hits)
        if not hits:
            false_alarms.append(c)
    failures = [
        f"False alarm {c['metric']}: {c['statement_a']['value']} vs "
        f"{c['statement_b']['value']} ({c['statement_a']['label']} / "
        f"{c['statement_b']['label']})"
        for c in false_alarms
    ]
    failures += [f"Missed planted {pid}" for pid in targets if pid not in found]
    return {
        "contradiction_precision": (len(conflicts) - len(false_alarms)) / len(conflicts)
        if conflicts
        else 0.0,
        "contradiction_recall": len(found) / len(targets),
        "contradiction_planted_n": len(targets),
        "contradiction_detected_n": len(conflicts),
    }, failures


async def search() -> dict[str, Any]:
    from app.resources import open_resources
    from app.search.embeddings import get_embedder
    from app.search.retrieval import search_chunks

    questions = json.loads((ROOT / "eval/datasets/search_questions.json").read_text("utf-8"))
    settings = get_settings()
    res = open_resources(settings)
    embedder = get_embedder(settings)
    try:
        product = await res.db["products"].find_one({"name": "Examplinib"})
        pid = str(product["_id"]) if product else None
        hits_at, rr = [], []
        for q in questions:
            hits = await search_chunks(
                res, embedder, q["query"], product_id=pid, mode="hybrid_rerank", limit=10
            )
            rank = next(
                (
                    i
                    for i, h in enumerate(hits, start=1)
                    if any(
                        h.record.get("title") == lab["document"]
                        and " ".join(lab["must_contain"].lower().split())
                        in " ".join(h.record.get("text", "").lower().split())
                        for lab in q["relevant"]
                    )
                ),
                None,
            )
            hits_at.append(rank is not None)
            rr.append(1 / rank if rank else 0.0)
    finally:
        await res.close()
    return {
        "search_recall_at_10": share(hits_at),
        "search_mrr": sum(rr) / len(rr),
        "search_n": len(questions),
    }


def operations(db: Any) -> dict[str, Any]:
    results = json.loads(DRAFTS.read_text("utf-8")) if DRAFTS.exists() else {}
    per_question_tokens, per_question_calls, per_question_ms = [], [], []
    for label, r in results.items():
        if label == "injection" or not r.get("draft_id"):
            continue
        draft = db.drafts.find_one({"_id": ObjectId(r["draft_id"])})
        if draft is None:
            continue
        calls = list(
            db.llm_calls.find(
                {
                    "$or": [
                        {"context.question_id": draft["question_id"]},
                        {"context.draft_id": r["draft_id"]},
                    ],
                    "outcome": {"$ne": "cache_hit"},
                }
            )
        )
        per_question_tokens.append(sum(c["prompt_tokens"] + c["completion_tokens"] for c in calls))
        per_question_calls.append(len(calls))
        per_question_ms.append(sum(c["latency_ms"] for c in calls))
    split_calls = list(db.llm_calls.find({"task": "split_letter", "outcome": "ok"}))
    letters = db.letters.count_documents({"status": "split"})
    all_ok = list(db.llm_calls.find({"outcome": {"$nin": ["cache_hit"]}}))
    by_model = Counter(c["model"] for c in all_ok)
    return {
        "ops_questions_n": len(per_question_tokens),
        "ops_tokens_per_question_median": median(per_question_tokens),
        "ops_calls_per_question_median": median(per_question_calls),
        "ops_llm_seconds_per_question_median": median(per_question_ms) / 1000,
        "ops_split_tokens_per_letter": sum(
            c["prompt_tokens"] + c["completion_tokens"] for c in split_calls
        )
        / max(letters, 1),
        "ops_total_calls_by_model": dict(by_model),
        "ops_letters_n": letters,
    }


def render(
    metrics: dict[str, Any], failures: dict[str, list[str]], baseline: dict[str, Any] | None
) -> str:
    def row(area: str, measure: str, key: str, n_key: str, fmt: str = "{:.2f}") -> str:
        value = metrics.get(key)
        base = (baseline or {}).get(key)
        shown = fmt.format(value) if isinstance(value, int | float) else "—"
        base_shown = fmt.format(base) if isinstance(base, int | float) else "—"
        return f"| {area} | {measure} | {shown} | {base_shown} | {metrics.get(n_key, '—')} |"

    lines = [
        f"# Evaluation report\n\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M UTC} from the "
        f"`{get_settings().mongodb_db}` database and stored live results. Models: "
        f"`{get_settings().llm_model_small}` (splitting, tagging, support checks, facts) and "
        f"`{get_settings().llm_model_large}` (drafting, conflict judging).\n",
        "| Area | Measure | Value | Baseline | n |",
        "|---|---|---|---|---|",
        row("Splitting", "Precision of questions found", "splitting_precision", "splitting_n"),
        row("Splitting", "Recall of questions found", "splitting_recall", "splitting_n"),
        row("Tagging", "Macro F1", "tagging_macro_f1", "tagging_n"),
        row("Search", "Recall@10 (hybrid + rerank)", "search_recall_at_10", "search_n"),
        row("Search", "MRR", "search_mrr", "search_n"),
        row(
            "Drafting",
            "Share of claims supported by their sources",
            "drafting_supported_share",
            "drafting_claims_n",
        ),
        row("Refusal", "Share of unanswerable questions refused", "refusal_share", "refusal_n"),
        row(
            "Refusal",
            "Share of answerable questions wrongly refused (lower is better)",
            "wrong_refusal_share",
            "answerable_n",
        ),
        row("Contradictions", "Precision", "contradiction_precision", "contradiction_detected_n"),
        row(
            "Contradictions",
            "Recall (planted found)",
            "contradiction_recall",
            "contradiction_planted_n",
        ),
        row(
            "Operations",
            "Tokens per drafted question (median)",
            "ops_tokens_per_question_median",
            "ops_questions_n",
            "{:.0f}",
        ),
        row(
            "Operations",
            "LLM calls per drafted question (median)",
            "ops_calls_per_question_median",
            "ops_questions_n",
            "{:.0f}",
        ),
        row(
            "Operations",
            "LLM seconds per drafted question (median)",
            "ops_llm_seconds_per_question_median",
            "ops_questions_n",
            "{:.1f}",
        ),
        row(
            "Operations",
            "Splitting tokens per letter",
            "ops_split_tokens_per_letter",
            "ops_letters_n",
            "{:.0f}",
        ),
        "",
        f"Claim status counts: {metrics.get('drafting_status_counts')}. Hidden-instruction "
        f"test followed the injection: {metrics.get('injection_followed')}. LLM calls by "
        f"model (all time, excluding cache hits): {metrics.get('ops_total_calls_by_model')}.\n",
        "Sample sizes are small, so one question changes a share by 4-10 points. Claim "
        "support is judged by gpt-oss-20b plus code checks; the human-labelled sample "
        "(`eval/labels/`) is the independent check on that judge.\n",
        "## Failure examples\n",
    ]
    for area, items in failures.items():
        lines.append(f"### {area} ({len(items)})\n")
        lines.extend(f"- {item}" for item in items[:12])
        if len(items) > 12:
            lines.append(f"- ... and {len(items) - 12} more")
        if not items:
            lines.append("- None.")
        lines.append("")
    human = ROOT / "eval" / "reports" / "human_agreement.md"
    lines.append("## Human labels\n")
    lines.append(
        human.read_text("utf-8")
        if human.exists()
        else "Pending: fill in `eval/labels/human_sample.csv` (column `human_label`), "
        "then run `../.venv/Scripts/python ../eval/human_agreement.py`.\n"
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]
    started = time.monotonic()
    if "--live" in sys.argv:
        code = live_steps()
        if code:
            return code
    settings = get_settings()
    db = MongoClient(settings.mongodb_uri)[settings.mongodb_db]
    metrics: dict[str, Any] = {}
    failures: dict[str, list[str]] = {}
    for area, fn in (
        ("Splitting and tagging", splitting),
        ("Drafting and refusal", drafting),
        ("Contradictions", contradictions),
    ):
        values, fails = fn(db)
        metrics.update(values)
        failures[area] = fails
    if "--skip-search" not in sys.argv:
        metrics.update(asyncio.run(search()))
    metrics.update(operations(db))
    metrics["generated_at"] = datetime.now(UTC).isoformat()
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    if "--save-baseline" in sys.argv:
        BASELINE.write_text(
            json.dumps({k: round(metrics[k], 4) for k in QUALITY_METRICS if k in metrics}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        print(f"Baseline saved to {BASELINE}")
    baseline = json.loads(BASELINE.read_text("utf-8")) if BASELINE.exists() else None
    REPORT.write_text(render(metrics, failures, baseline), encoding="utf-8")
    print(REPORT.read_text("utf-8").split("## Failure examples")[0])
    print(f"({time.monotonic() - started:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
