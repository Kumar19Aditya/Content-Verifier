"""Evidence search: fusion, modes, filters (product, current version), reranking, precedents,
the evidence API, and rebuilding Qdrant from MongoDB. Uses the fake embedder."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest
from make_synthetic import p  # type: ignore[import-not-found]

from app.audit.chain import Actor
from app.auth.permissions import Role
from app.precedents import import_precedents
from app.rebuild import rebuild_qdrant
from app.resources import Resources
from app.search.embeddings import FakeEmbedder
from app.search.retrieval import MODES, Mode, rrf, search_chunks, search_precedents
from tests.conftest import ClientFactory
from tests.docs_factory import make_pdf
from tests.test_documents import process_queue, upload


def test_rrf_rewards_agreement() -> None:
    scores = rrf([["a", "b", "c"], ["b", "a", "d"]], k=60)
    assert scores["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert scores["a"] == scores["b"]
    assert scores["a"] > scores["c"] > 0
    assert set(scores) == {"a", "b", "c", "d"}


def _doc(marker: str, sentence: str) -> list[tuple[Any, ...]]:
    return [
        ("h1", f"{marker} Report"),
        ("h2", "1. Results"),
        p(sentence),
        ("h2", "2. Other"),
        p(f"Unrelated filler text about {marker} logistics, shipping and storage cabinets."),
    ]


@pytest.fixture
async def indexed(
    client_for: ClientFactory, resources: Resources, tmp_path: Path
) -> dict[str, Any]:
    """A product with two documents and a superseded version, all indexed."""
    c, csrf, _ = await client_for(Role.COORDINATOR)
    pid = (
        await c.post(
            "/api/products",
            json={"name": f"Search {uuid.uuid4().hex[:6]}"},
            headers={"x-csrf-token": csrf},
        )
    ).json()["product"]["id"]
    files = {
        "hep": _doc("Safety", "Grade 3 hepatotoxicity zebrafinch occurred in 6.1% of patients."),
        "stab": _doc("Stability", "The shelf life is 24 months below 25 degrees quokka."),
    }
    ids = {}
    for key, items in files.items():
        content = make_pdf(tmp_path / f"{key}.pdf", items).read_bytes()
        r = await upload(c, csrf, pid, f"{key}.pdf", content, title=key)
        ids[key] = r.json()["document"]["id"]
    old = make_pdf(tmp_path / "label1.pdf", _doc("Label", "Median PFS was 9.6 months axolotl."))
    ids["label_v1"] = (
        await upload(c, csrf, pid, "l1.pdf", old.read_bytes(), title="Label")
    ).json()["document"]["id"]
    await process_queue(resources)
    new = make_pdf(tmp_path / "label2.pdf", _doc("Label", "Median PFS was 9.2 months axolotl."))
    ids["label_v2"] = (
        await upload(c, csrf, pid, "l2.pdf", new.read_bytes(), title="Label")
    ).json()["document"]["id"]
    await process_queue(resources)
    return {"product_id": pid, "ids": ids, "client": c, "csrf": csrf}


@pytest.mark.parametrize("mode", MODES)
async def test_every_mode_finds_the_relevant_passage(
    indexed: dict[str, Any], resources: Resources, mode: Mode
) -> None:
    hits = await search_chunks(
        resources,
        FakeEmbedder(),
        "zebrafinch hepatotoxicity",
        product_id=indexed["product_id"],
        mode=mode,
        limit=3,
    )
    assert hits, mode
    assert hits[0].record["document_id"] == indexed["ids"]["hep"]
    assert "zebrafinch" in hits[0].record["text"]


async def test_only_current_versions_by_default(
    indexed: dict[str, Any], resources: Resources
) -> None:
    hits = await search_chunks(
        resources, FakeEmbedder(), "axolotl median PFS", product_id=indexed["product_id"], limit=10
    )
    docs = {h.record["document_id"] for h in hits}
    assert indexed["ids"]["label_v2"] in docs
    assert indexed["ids"]["label_v1"] not in docs
    every = await search_chunks(
        resources,
        FakeEmbedder(),
        "axolotl median PFS",
        product_id=indexed["product_id"],
        limit=10,
        current_only=False,
    )
    assert indexed["ids"]["label_v1"] in {h.record["document_id"] for h in every}


async def test_product_filter(indexed: dict[str, Any], resources: Resources) -> None:
    other = await search_chunks(
        resources,
        FakeEmbedder(),
        "zebrafinch hepatotoxicity",
        product_id="000000000000000000000000",
        limit=10,
    )
    assert other == []


async def test_rerank_scores_are_sorted(indexed: dict[str, Any], resources: Resources) -> None:
    hits = await search_chunks(
        resources,
        FakeEmbedder(),
        "shelf life quokka months",
        product_id=indexed["product_id"],
        mode="hybrid_rerank",
        limit=5,
    )
    scores = [h.rerank_score or 0.0 for h in hits]
    assert scores == sorted(scores, reverse=True)
    assert hits[0].record["document_id"] == indexed["ids"]["stab"]


async def test_precedents_import_is_idempotent_and_searchable(
    indexed: dict[str, Any], resources: Resources
) -> None:
    entries = [
        {
            "id": f"T-{uuid.uuid4().hex[:6]}",
            "regulator": "EMA",
            "country": "EU",
            "answered_on": "2025-09-02",
            "topic": "quality",
            "question": "State the shelf life pangolin.",
            "answer": "24 months pangolin.",
        },
        {
            "id": f"T-{uuid.uuid4().hex[:6]}",
            "regulator": "FDA",
            "country": "US",
            "answered_on": "2025-08-14",
            "topic": "safety",
            "question": "Describe hepatotoxicity.",
            "answer": "6.1% grade 3.",
        },
    ]
    actor = Actor.system("test")
    first = await import_precedents(
        resources, FakeEmbedder(), indexed["product_id"], entries, actor
    )
    again = await import_precedents(
        resources, FakeEmbedder(), indexed["product_id"], entries, actor
    )
    assert first == (2, 2) and again == (0, 2)
    hits = await search_precedents(
        resources, FakeEmbedder(), "pangolin shelf life", product_id=indexed["product_id"]
    )
    assert hits[0].record["regulator"] == "EMA"


async def test_evidence_api(indexed: dict[str, Any], resources: Resources) -> None:
    from bson import ObjectId

    from app.audit.chain import utc_now_ms

    question = {
        "_id": ObjectId(),
        "letter_id": "x",
        "product_id": indexed["product_id"],
        "regulator": "FDA",
        "country": "US",
        "number": 1,
        "position": 0,
        "text": "Describe the zebrafinch hepatotoxicity incidence.",
        "page": 1,
        "topic": "safety",
        "deadline": None,
        "status": "new",
        "source": "llm",
        "created_at": utc_now_ms(),
        "updated_at": utc_now_ms(),
    }
    await resources.db["questions"].insert_one(question)
    c: httpx.AsyncClient = indexed["client"]
    body = (await c.get(f"/api/questions/{question['_id']}/evidence")).json()
    assert body["passages"][0]["document_id"] == indexed["ids"]["hep"]
    first = body["passages"][0]
    for key in (
        "chunk_id",
        "title",
        "version",
        "page_start",
        "section_path",
        "rerank_score",
        "dense_rank",
        "bm25_rank",
    ):
        assert key in first
    assert len(body["passages"]) <= resources.settings.evidence_keep
    assert isinstance(body["weak"], bool)


async def test_rebuild_restores_points_from_mongo(
    indexed: dict[str, Any], resources: Resources
) -> None:
    result = await rebuild_qdrant(resources, FakeEmbedder())
    assert result["documents"] >= 4 and result["chunks"] > 0
    hits = await search_chunks(
        resources, FakeEmbedder(), "axolotl median PFS", product_id=indexed["product_id"], limit=10
    )
    docs = {h.record["document_id"] for h in hits}
    assert indexed["ids"]["label_v2"] in docs and indexed["ids"]["label_v1"] not in docs
