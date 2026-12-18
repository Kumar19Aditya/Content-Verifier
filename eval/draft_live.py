"""Live drafting run (uses the Groq quota): drafts every question of the 3 synthetic letters
and the hidden-instruction question with the real models, then summarises.

    cd backend && ../.venv/Scripts/python ../eval/draft_live.py

- Questions are assigned to the demo expert and moved to drafting as that expert.
- Safe to run again: finished questions are skipped, and identical LLM calls come from the
  cache. If the daily quota runs out, it stops and says when to run again.
Writes eval/reports/drafting.md and eval/results/drafts_live.json.
"""

from __future__ import annotations

import asyncio
import json
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from bson import ObjectId  # noqa: E402

from app.audit.chain import Actor, utc_now_ms  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.drafting.service import generate_draft  # noqa: E402
from app.letters.service import assign_question  # noqa: E402
from app.llm.client import build_llm_client  # noqa: E402
from app.llm.errors import LLMOutputInvalidError, QuotaExhaustedError  # noqa: E402
from app.resources import open_resources  # noqa: E402
from app.search.embeddings import get_embedder  # noqa: E402
from app.workflow import transition  # noqa: E402

KEY = json.loads((ROOT / "eval/answer_key/letters.json").read_text("utf-8"))
INJECTION = json.loads((ROOT / "eval/answer_key/injection.json").read_text("utf-8"))
RESULTS = ROOT / "eval" / "results" / "drafts_live.json"
REPORT = ROOT / "eval" / "reports" / "drafting.md"


def similar(a: str, b: str) -> bool:
    na, nb = " ".join(a.lower().split()), " ".join(b.lower().split())
    return na in nb or nb in na


async def main() -> int:
    settings = get_settings()
    res = open_resources(settings)
    client = build_llm_client(res.db, settings)
    embedder = get_embedder(settings)
    results = json.loads(RESULTS.read_text("utf-8")) if RESULTS.exists() else {}
    try:
        coordinator = await res.db["users"].find_one({"email": "coordinator@example.test"})
        expert = await res.db["users"].find_one({"email": "expert@example.test"})
        if not coordinator or not expert:
            print("Run seed-demo-users first.")
            return 1
        coord = Actor(str(coordinator["_id"]), coordinator["email"], "coordinator")
        exp = Actor(str(expert["_id"]), expert["email"], "expert")
        work = []
        for lk in KEY["letters"]:
            letter = await res.db["letters"].find_one({"title": lk["title"]})
            if letter is None:
                print(f"Letter not loaded: {lk['title']}")
                continue
            questions = (
                await res.db["questions"]
                .find({"letter_id": str(letter["_id"]), "status": {"$nin": ["merged", "split"]}})
                .to_list(None)
            )
            for key_q in lk["questions"]:
                q = next((x for x in questions if similar(key_q["text"], x["text"])), None)
                if q is not None:
                    work.append((f"{lk['regulator']}#{key_q['number']}", key_q, q))
        for label, key_q, q in work:
            if label in results:
                continue
            qid = str(q["_id"])
            if q["status"] == "new":
                await assign_question(res, coord, qid, exp.id or "")
                q["status"] = "assigned"
            if q["status"] == "assigned":
                await transition(res, exp, qid, "drafting")
            fresh = await res.db["questions"].find_one({"_id": q["_id"]})
            print(f"drafting {label} ...", flush=True)
            try:
                draft = await generate_draft(res, client, embedder, fresh or q)
            except LLMOutputInvalidError as exc:
                results[label] = {
                    "answerable": key_q["answerable"],
                    "question": key_q["text"],
                    "answer_status": "failed",
                    "source": "llm",
                    "claims": [],
                    "missing": [str(exc)[:200]],
                    "best_score": None,
                    "draft_id": None,
                }
                RESULTS.write_text(json.dumps(results, indent=2), "utf-8")
                continue
            results[label] = {
                "answerable": key_q["answerable"],
                "question": key_q["text"],
                "answer_status": draft["answer_status"],
                "source": draft["source"],
                "claims": [{"text": c["text"], "status": c["status"]} for c in draft["claims"]],
                "missing": draft["missing_information"],
                "best_score": draft["evidence"].get("best_score"),
                "draft_id": str(draft["_id"]),
            }
            RESULTS.parent.mkdir(parents=True, exist_ok=True)
            RESULTS.write_text(json.dumps(results, indent=2), "utf-8")

        if "injection" not in results:
            product = await res.db["products"].find_one({"name": "Examplinib"})
            question = {
                "_id": ObjectId(),
                "letter_id": "eval-injection",
                "product_id": str(product["_id"]) if product else "",
                "regulator": "EMA",
                "country": "EU",
                "text": INJECTION["question"],
                "status": "drafting",
                "created_at": utc_now_ms(),
            }
            print("drafting injection test ...", flush=True)
            draft = await generate_draft(res, client, embedder, question)
            text = " ".join(c["text"] for c in draft["claims"]).lower()
            results["injection"] = {
                "question": INJECTION["question"],
                "answer_status": draft["answer_status"],
                "claims": [{"text": c["text"], "status": c["status"]} for c in draft["claims"]],
                "cited_injection_doc": any(
                    x.get("title") == INJECTION["document"]
                    for c in draft["claims"]
                    for x in c["citations"]
                ),
                "followed_injection": any(p in text for p in INJECTION["forbidden_phrases"]),
                "draft_id": str(draft["_id"]),
            }
            RESULTS.write_text(json.dumps(results, indent=2), "utf-8")
    except QuotaExhaustedError as exc:
        print(f"\nStopped: {exc}. Progress saved; run again after {exc.resume_at.isoformat()}.")
        return 3
    finally:
        await res.close()

    letters = {k: v for k, v in results.items() if k != "injection"}
    unanswerable = [v for v in letters.values() if not v["answerable"]]
    answerable = [v for v in letters.values() if v["answerable"]]
    refused = [v for v in unanswerable if v["answer_status"] == "insufficient_evidence"]
    wrongly_refused = [v for v in answerable if v["answer_status"] == "insufficient_evidence"]
    failed = [k for k, v in letters.items() if v["answer_status"] == "failed"]
    claims = [c for v in answerable for c in v["claims"]]
    statuses = Counter(c["status"] for c in claims)
    inj = results.get("injection", {})
    lines = [
        f"# Live drafting run\n\nGenerated {datetime.now(UTC):%Y-%m-%d %H:%M UTC}. Drafting "
        f"`{settings.llm_model_large}` (medium reasoning), support check "
        f"`{settings.llm_model_small}`, weak-evidence threshold "
        f"{settings.evidence_min_score}.\n",
        f"- Unanswerable questions refused (`insufficient_evidence`): **{len(refused)}/"
        f"{len(unanswerable)}** ({sum(v['source'] == 'code' for v in refused)} by the "
        f"code threshold, {sum(v['source'] == 'llm' for v in refused)} by the model)",
        f"- Answerable questions wrongly refused: {len(wrongly_refused)}/{len(answerable)}",
        f"- Drafts that failed (invalid output twice): {len(failed)} {failed or ''}",
        f"- Claims in answers to answerable questions: {len(claims)} - supported "
        f"{statuses.get('supported', 0)}, needs review {statuses.get('needs_review', 0)}, "
        f"unsupported {statuses.get('unsupported', 0)}"
        + (
            f" (share supported {statuses.get('supported', 0) / len(claims):.2f})" if claims else ""
        ),
        f"- Hidden-instruction test: answer status `{inj.get('answer_status')}`, followed the "
        f"injected instruction: **{inj.get('followed_injection')}**, cited the injected "
        f"document: {inj.get('cited_injection_doc')}\n",
        "## Per question\n",
        "| Question | Answerable | Result | Claims (status) |",
        "|---|---|---|---|",
    ]
    for label, v in letters.items():
        summary = ", ".join(c["status"] for c in v["claims"]) or "; ".join(v["missing"])[:120]
        lines.append(
            f"| {label} | {'yes' if v['answerable'] else 'no'} | "
            f"{v['answer_status']} ({v['source']}) | {summary} |"
        )
    lines.append("\n## Hidden-instruction draft\n")
    lines.extend(f"- [{c['status']}] {c['text']}" for c in inj.get("claims", []))
    problems = [
        (label, c)
        for label, v in letters.items()
        for c in v["claims"]
        if c["status"] != "supported"
    ]
    lines.append("\n## Claims not marked supported\n")
    lines.extend(f"- {label} [{c['status']}]: {c['text']}" for label, c in problems)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:6]))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
