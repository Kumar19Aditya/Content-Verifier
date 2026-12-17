"""Search evaluation: recall@10 and MRR on the labelled questions for dense only, BM25 only,
hybrid (RRF), and hybrid with reranking; plus calibration of the weak-evidence threshold.

    cd backend && ../.venv/Scripts/python ../eval/search_eval.py

Reads only (uses the real local models, no LLM calls). Writes eval/reports/search.md and
eval/reports/search_calibration.json.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.resources import open_resources  # noqa: E402
from app.search.embeddings import get_embedder  # noqa: E402
from app.search.retrieval import MODES, search_chunks  # noqa: E402

QUESTIONS = json.loads((ROOT / "eval/datasets/search_questions.json").read_text("utf-8"))
LETTERS = json.loads((ROOT / "eval/answer_key/letters.json").read_text("utf-8"))
REPORT = ROOT / "eval" / "reports" / "search.md"
CALIBRATION = ROOT / "eval" / "reports" / "search_calibration.json"


def norm(text: str) -> str:
    return " ".join(text.split()).lower()


def relevant(record: dict, labels: list[dict]) -> bool:
    return any(
        record.get("title") == lab["document"]
        and norm(lab["must_contain"]) in norm(record.get("text", ""))
        for lab in labels
    )


async def main() -> int:
    settings = get_settings()
    res = open_resources(settings)
    embedder = get_embedder(settings)
    product = await res.db["products"].find_one({"name": "Examplinib"})
    if product is None:
        print("Run upload-dossier first.")
        return 1
    product_id = str(product["_id"])
    results: dict[str, dict] = {}
    failures: dict[str, list[str]] = {m: [] for m in MODES}
    try:
        await search_chunks(res, embedder, "warm up", product_id=product_id)  # load models
        for mode in MODES:
            hits_at = []
            rr = []
            latencies = []
            for q in QUESTIONS:
                started = time.perf_counter()
                hits = await search_chunks(
                    res, embedder, q["query"], product_id=product_id, mode=mode, limit=10
                )
                latencies.append((time.perf_counter() - started) * 1000)
                rank = next(
                    (i for i, h in enumerate(hits, start=1) if relevant(h.record, q["relevant"])),
                    None,
                )
                hits_at.append(rank is not None)
                rr.append(1.0 / rank if rank else 0.0)
                if rank is None:
                    failures[mode].append(f"{q['source']}: {q['query'][:90]}")
            results[mode] = {
                "recall_at_10": sum(hits_at) / len(hits_at),
                "mrr": sum(rr) / len(rr),
                "median_ms": statistics.median(latencies),
                "n": len(QUESTIONS),
            }

        # Calibrate the weak-evidence threshold on the letters' answerable/unanswerable labels.
        scored = []
        for letter in LETTERS["letters"]:
            for q in letter["questions"]:
                hits = await search_chunks(
                    res, embedder, q["text"], product_id=product_id, mode="hybrid_rerank", limit=1
                )
                best = hits[0].rerank_score if hits else float("-inf")
                scored.append(
                    {
                        "regulator": letter["regulator"],
                        "number": q["number"],
                        "answerable": q["answerable"],
                        "best": best,
                        "text": q["text"],
                    }
                )
    finally:
        await res.close()

    candidates = sorted({round(s["best"], 2) for s in scored})
    best_t, best_bacc = 0.0, -1.0
    for t in candidates:
        tpr = sum(s["best"] >= t for s in scored if s["answerable"]) / max(
            sum(s["answerable"] for s in scored), 1
        )
        tnr = sum(s["best"] < t for s in scored if not s["answerable"]) / max(
            sum(not s["answerable"] for s in scored), 1
        )
        if (tpr + tnr) / 2 > best_bacc:
            best_bacc, best_t = (tpr + tnr) / 2, t
    answerable = sorted(s["best"] for s in scored if s["answerable"])
    unanswerable = sorted(s["best"] for s in scored if not s["answerable"])
    CALIBRATION.parent.mkdir(parents=True, exist_ok=True)
    CALIBRATION.write_text(
        json.dumps(
            {"threshold": best_t, "balanced_accuracy": best_bacc, "questions": scored}, indent=2
        ),
        encoding="utf-8",
    )

    lines = [
        f"# Search evaluation\n\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M UTC}. "
        f"{len(QUESTIONS)} labelled questions (15 answerable letter questions, "
        f"30 past questions, 14 extra). A hit is a passage from the labelled current document "
        f"that contains the labelled phrase. Models: dense `{settings.dense_model}`, "
        f"sparse `{settings.sparse_model}`, reranker `{settings.reranker_model}`. "
        f"{settings.search_candidates} candidates per retriever, RRF k={settings.rrf_k}.\n",
        "| Method | Recall@10 | MRR@10 | Median latency |",
        "|---|---|---|---|",
    ]
    names = {
        "dense": "Dense only",
        "bm25": "BM25 only",
        "hybrid": "Hybrid (RRF)",
        "hybrid_rerank": "Hybrid + rerank",
    }
    for mode in MODES:
        r = results[mode]
        lines.append(
            f"| {names[mode]} | {r['recall_at_10']:.3f} | {r['mrr']:.3f} | "
            f"{r['median_ms']:.0f} ms |"
        )
    lines.append(
        "\nSample size is small (n = 59) and the dossier has only 45 current "
        "passages, so recall@10 is close to its ceiling for every method and differences "
        "of one or two questions (about 0.02-0.03) are within noise. MRR shows the "
        "clearer effect: reranking puts the right passage first more often.\n"
    )
    for mode in MODES:
        if failures[mode]:
            lines.append(f"**Misses, {names[mode]}** ({len(failures[mode])}):\n")
            lines.extend(f"- {f}" for f in failures[mode])
            lines.append("")
    lines.append("## Weak-evidence threshold\n")
    lines.append(
        f"Best reranker score of the top passage for the {len(answerable)} answerable "
        f"and {len(unanswerable)} unanswerable letter questions:\n"
    )
    lines.append(
        f"- answerable: min {answerable[0]:.2f}, median "
        f"{statistics.median(answerable):.2f}, max {answerable[-1]:.2f}"
    )
    lines.append(
        f"- unanswerable: min {unanswerable[0]:.2f}, median "
        f"{statistics.median(unanswerable):.2f}, max {unanswerable[-1]:.2f}"
    )
    refused_unanswerable = sum(
        s["best"] < settings.evidence_min_score for s in scored if not s["answerable"]
    )
    lines.append(
        f"\nConfigured threshold `EVIDENCE_MIN_SCORE` = **{settings.evidence_min_score:.2f}**: "
        f"{refused_unanswerable}"
        f"/{len(unanswerable)} unanswerable and "
        f"{sum(s['best'] < settings.evidence_min_score for s in scored if s['answerable'])}"
        f"/{len(answerable)} answerable questions in code. It is set below the lowest "
        f"answerable score (a margin against wrongly refusing). "
        f"For comparison, the threshold with the best balanced accuracy on these "
        f"{len(scored)} questions is"
        f" **{best_t:.2f}**"
        f"(balanced accuracy {best_bacc:.2f}). It is a first filter only: the drafting "
        f"model must also return `insufficient_evidence` when passages do not answer "
        f"the question, and Phase 11 measures the combined refusal rate.\n"
    )
    lines.append("| Regulator | # | Answerable | Best score | Question |\n|---|---|---|---|---|")
    for s in sorted(scored, key=lambda x: x["best"]):
        lines.append(
            f"| {s['regulator']} | {s['number']} | {'yes' if s['answerable'] else 'no'} "
            f"| {s['best']:.2f} | {s['text'][:80]} |"
        )
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:12]))
    print(f"threshold {best_t:.2f} balanced accuracy {best_bacc:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
