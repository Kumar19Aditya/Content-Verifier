from __future__ import annotations

from typing import Any

from app.auth.permissions import Role
from app.llm.fake import FakeTransport
from app.resources import Resources
from tests.conftest import ClientFactory
from tests.test_drafting import fake_model, run_jobs, setup  # noqa: F401  (fixture)


async def test_dashboard_counts_and_stage_times(
    setup: dict[str, Any], resources: Resources, client_for: ClientFactory
) -> None:
    c, h, qid = setup["expert"], {"x-csrf-token": setup["csrf"]}, setup["question_id"]
    await c.post(f"/api/questions/{qid}/drafts/generate", headers=h)
    await run_jobs(resources, FakeTransport(default=fake_model))
    await c.post(f"/api/questions/{qid}/transition", json={"to": "in_review"}, headers=h)
    viewer, _, _ = await client_for(Role.APPROVER)
    body = (await viewer.get("/api/dashboard")).json()
    statuses = {s["status"]: s["count"] for s in body["by_status"]}
    assert statuses["in_review"] >= 1
    assert body["totals"]["questions"] >= 1
    drafting = next(s for s in body["stage_time"] if s["status"] == "drafting")
    assert drafting["n"] >= 1 and drafting["median_hours"] >= 0
    assert any(t["topic"] == "safety" for t in body["by_topic"])
    mine = (await c.get("/api/dashboard")).json()["totals"]["assigned_to_me"]
    assert mine >= 1
