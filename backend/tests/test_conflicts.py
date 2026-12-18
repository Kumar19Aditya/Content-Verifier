"""Contradictions: code comparison rules, fact verification, scan, draft checks, and
resolution. Uses a fake LLM."""

from __future__ import annotations

import re
import uuid
from typing import Any

import pytest
from bson import ObjectId

from app.audit.chain import Actor, utc_now_ms
from app.auth.permissions import Role
from app.conflicts.service import check_draft, comparable, norm_dose, scan_product
from app.llm.client import LLMClient
from app.llm.fake import FakeTransport
from app.precedents import import_precedents
from app.resources import Resources
from app.search.embeddings import FakeEmbedder
from tests.conftest import ClientFactory


def fact(**kw: Any) -> dict[str, Any]:
    base = {
        "source_id": "a",
        "source_type": "precedent",
        "metric": "orr",
        "value": "42.0%",
        "value_num": 42.0,
        "unit": "%",
        "population_norm": "exm 301 itt",
        "data_cutoff": "2025-03-31",
        "product_id": "p",
    }
    return {**base, **kw}


def test_comparison_rules() -> None:
    a = fact()
    assert comparable(a, fact(source_id="b", value="44.0%", value_num=44.0)) == "code"
    assert comparable(a, fact(source_id="b")) == "equal"
    assert comparable(a, fact(source_id="b", value_num=43.1, data_cutoff="2025-09-30")) == "skip"
    assert comparable(a, fact(source_id="b", value_num=40.0, population_norm="exm 201")) == "skip"
    assert comparable(a, fact(source_id="b", value_num=44.0, data_cutoff=None)) == "judge"
    assert comparable(a, fact(source_id="b", metric="median_pfs", value_num=9.2)) == "skip"
    assert comparable(a, fact(source_id="b", value_num=44.0, unit="months")) == "skip"
    assert comparable(a, a) == "skip"
    dose_a = fact(metric="dose_regimen", value="150 mg once daily", value_num=150.0)
    dose_b = fact(source_id="b", metric="dose_regimen", value="150 mg twice daily", value_num=150.0)
    assert comparable(dose_a, dose_b) == "judge"
    assert norm_dose("150 mg orally once daily") == norm_dose("150 mg daily")


def fake(request: dict[str, Any]) -> dict[str, Any]:
    content = request["messages"][1]["content"]
    if request["schema_name"] == "FactsOutput":
        facts = []
        for source_id, text in re.findall(r"\[source_id: ([^\]]+)\]\n([^\n]+)", content):
            m = re.search(r"response rate (?:was|of) (\d+\.\d%)", text)
            if m:
                facts.append(
                    {
                        "source_id": source_id,
                        "metric": "orr",
                        "value": m.group(1),
                        "unit": "%",
                        "population": "EXM-301 ITT",
                        "data_cutoff": "2025-03-31",
                        "quote": text[max(text.find("response"), 0) :][:60],
                    }
                )
            d = re.search(r"(\d+ mg (?:once|twice) daily)", text)
            if d:
                facts.append(
                    {
                        "source_id": source_id,
                        "metric": "dose_regimen",
                        "value": d.group(1),
                        "unit": None,
                        "population": None,
                        "data_cutoff": None,
                        "quote": text[d.start() : d.end()],
                    }
                )
            if "fabricated" in text:
                facts.append(
                    {
                        "source_id": source_id,
                        "metric": "half_life",
                        "value": "99 hours",
                        "unit": "hours",
                        "population": None,
                        "data_cutoff": None,
                        "quote": "the half-life was 99 hours",
                    }
                )
        return {"facts": facts}
    return {"conflict": True, "severity": "critical", "reason": "Different dosing frequency."}


@pytest.fixture
async def product(resources: Resources) -> str:
    pid = str(ObjectId())
    entries = [
        {
            "id": f"A-{uuid.uuid4().hex[:6]}",
            "regulator": "FDA",
            "country": "US",
            "question": "ORR?",
            "answer": "The objective response rate was 42.0% in the ITT.",
        },
        {
            "id": f"B-{uuid.uuid4().hex[:6]}",
            "regulator": "EMA",
            "country": "EU",
            "question": "ORR?",
            "answer": "The objective response rate was 44.0% in the ITT.",
        },
        {
            "id": f"C-{uuid.uuid4().hex[:6]}",
            "regulator": "TGA",
            "country": "AU",
            "question": "Dose?",
            "answer": "The dose is 150 mg twice daily with food.",
        },
        {
            "id": f"D-{uuid.uuid4().hex[:6]}",
            "regulator": "MHRA",
            "country": "UK",
            "question": "Dose?",
            "answer": "The dose is 150 mg once daily. fabricated claim",
        },
    ]
    await import_precedents(resources, FakeEmbedder(), pid, entries, Actor.system("test"))
    return pid


def client(resources: Resources, transport: FakeTransport) -> LLMClient:
    return LLMClient(resources.db, resources.settings, transport)


async def test_scan_finds_code_and_judged_conflicts(product: str, resources: Resources) -> None:
    transport = FakeTransport(default=fake)
    result = await scan_product(resources, client(resources, transport), product)
    assert result["sources_scanned"] == 4
    conflicts = await resources.db["conflicts"].find({"product_id": product}).to_list(None)
    by_metric = {c["metric"]: c for c in conflicts}
    assert by_metric["orr"]["detected_by"] == "code"
    assert {by_metric["orr"]["statement_a"]["value"], by_metric["orr"]["statement_b"]["value"]} == {
        "42.0%",
        "44.0%",
    }
    assert by_metric["dose_regimen"]["detected_by"] == "llm"
    assert by_metric["dose_regimen"]["severity"] == "critical"
    facts = await resources.db["facts"].find({"product_id": product}).to_list(None)
    assert all(f["metric"] != "half_life" for f in facts)  # quote not in source: dropped
    again = await scan_product(resources, client(resources, transport), product)
    assert again == {"sources_scanned": 0, "facts": 0, "conflicts": 0}


async def test_draft_conflict_links_question_and_can_be_resolved(
    product: str, resources: Resources, client_for: ClientFactory
) -> None:
    await scan_product(resources, client(resources, FakeTransport(default=fake)), product)
    qid = str(ObjectId())
    draft = {
        "_id": ObjectId(),
        "question_id": qid,
        "product_id": product,
        "version": 1,
        "answer_status": "answered",
        "created_at": utc_now_ms(),
        "claims": [{"text": "The objective response rate was 44.0% in the ITT."}],
    }
    await resources.db["drafts"].insert_one(draft)
    result = await check_draft(
        resources, client(resources, FakeTransport(default=fake)), str(draft["_id"])
    )
    assert result["conflicts"] >= 1
    linked = await resources.db["conflicts"].find({"question_ids": qid}).to_list(None)
    assert linked and linked[0]["severity"] == "major"

    coord, ccsrf, _ = await client_for(Role.COORDINATOR)
    cid = str(linked[0]["_id"])
    denied = await coord.post(
        f"/api/conflicts/{cid}/resolve",
        json={"resolution": "corrected", "reason": "Fixed draft"},
        headers={"x-csrf-token": ccsrf},
    )
    assert denied.status_code == 403
    expert, ecsrf, _ = await client_for(Role.EXPERT)
    ok = await expert.post(
        f"/api/conflicts/{cid}/resolve",
        json={"resolution": "accepted_difference", "reason": "EMA value used an earlier analysis"},
        headers={"x-csrf-token": ecsrf},
    )
    assert ok.status_code == 200
    assert ok.json()["conflict"]["status"] == "resolved"
    listed = (await expert.get("/api/conflicts", params={"question_id": qid})).json()
    assert listed["conflicts"][0]["resolution_reason"].startswith("EMA value")
