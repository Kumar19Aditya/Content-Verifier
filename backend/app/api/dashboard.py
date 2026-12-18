"""Dashboard numbers. All computed from MongoDB; nothing here calls an LLM."""

from __future__ import annotations

import statistics
from datetime import date, timedelta
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request

from app.audit.chain import utc_now_ms
from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.letters.topics import TOPIC_LABELS
from app.workflow import STATUSES

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
ACTIVE = {"$nin": ["merged", "split"]}


@router.get("")
async def dashboard(request: Request, user: Reader) -> dict[str, Any]:
    db = get_resources(request).db
    questions = (
        await db["questions"]
        .find(
            {"status": ACTIVE},
            {
                "status": 1,
                "topic": 1,
                "deadline": 1,
                "regulator": 1,
                "number": 1,
                "text": 1,
                "assignee_name": 1,
                "assignee_id": 1,
                "letter_id": 1,
            },
        )
        .to_list(length=None)
    )
    by_status = {s: 0 for s in STATUSES}
    by_topic = {t: 0 for t in TOPIC_LABELS}
    for q in questions:
        by_status[q["status"]] = by_status.get(q["status"], 0) + 1
        if q.get("topic") in by_topic:
            by_topic[q["topic"]] += 1

    today = date.today()
    horizon = (today + timedelta(days=30)).isoformat()
    upcoming = sorted(
        (
            q
            for q in questions
            if q.get("deadline") and q["status"] != "approved" and q["deadline"] <= horizon
        ),
        key=lambda q: q["deadline"],
    )[:12]

    # Time in each stage, from the audit trail of status changes.
    events = (
        await db["audit_events"]
        .find({"action": "question.status"}, {"entity_id": 1, "at": 1, "old": 1, "new": 1})
        .sort("seq", 1)
        .to_list(length=None)
    )
    created = {str(q["_id"]): q for q in questions}
    last_change: dict[str, tuple[str | None, Any]] = {}
    durations: dict[str, list[float]] = {s: [] for s in STATUSES}
    for e in events:
        qid = e["entity_id"]
        old_status = (e.get("old") or {}).get("status")
        if old_status and qid in last_change and last_change[qid][0] == old_status:
            hours = (e["at"] - last_change[qid][1]).total_seconds() / 3600
            durations.setdefault(old_status, []).append(hours)
        last_change[qid] = ((e.get("new") or {}).get("status"), e["at"])
    stage_time = [
        {"status": s, "median_hours": round(statistics.median(v), 2) if v else None, "n": len(v)}
        for s, v in durations.items()
        if s != "approved"
    ]
    letters = await db["letters"].count_documents({})
    open_conflicts = await db["conflicts"].count_documents(
        {"status": "open", "severity": {"$in": ["critical", "major"]}}
    )
    mine = sum(
        1 for q in questions if q.get("assignee_id") == user.id and q["status"] != "approved"
    )
    return {
        "generated_at": utc_now_ms(),
        "totals": {
            "letters": letters,
            "questions": len(questions),
            "approved": by_status.get("approved", 0),
            "open_serious_conflicts": open_conflicts,
            "assigned_to_me": mine,
        },
        "by_status": [{"status": s, "count": c} for s, c in by_status.items()],
        "by_topic": sorted(
            ({"topic": t, "label": TOPIC_LABELS[t], "count": c} for t, c in by_topic.items() if c),
            key=lambda x: -x["count"],
        ),
        "upcoming_deadlines": [
            {
                "id": str(q["_id"]),
                "regulator": q["regulator"],
                "number": q["number"],
                "text": q["text"][:160],
                "deadline": q["deadline"],
                "status": q["status"],
                "assignee_name": q.get("assignee_name"),
            }
            for q in upcoming
        ],
        "stage_time": stage_time,
        "questions_without_history": len(created) - len(last_change),
    }
