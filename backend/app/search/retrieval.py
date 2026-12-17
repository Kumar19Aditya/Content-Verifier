"""Evidence search.

- Dense search (bge-small) and BM25 search run separately in Qdrant, filtered to the product
  and, by default, to current document versions.
- Reciprocal rank fusion combines them in code: score = sum over lists of 1 / (k + rank).
- A local cross-encoder reranks the fused candidates; the best `evidence_keep` are kept.
- Past answers (precedents) are searched the same way in their own collection.

Modes `dense`, `bm25`, `hybrid` and `hybrid_rerank` exist so they can be compared.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Literal

from qdrant_client import models

from app.db.mongo import Document
from app.db.qdrant import DENSE_VECTOR, SPARSE_VECTOR
from app.resources import Resources
from app.search.embeddings import Embedder

Mode = Literal["dense", "bm25", "hybrid", "hybrid_rerank"]
MODES: tuple[Mode, ...] = ("dense", "bm25", "hybrid", "hybrid_rerank")


@dataclass
class Hit:
    point_id: str
    payload: dict[str, Any]
    score: float
    dense_rank: int | None = None
    bm25_rank: int | None = None
    rerank_score: float | None = None
    record: Document = field(default_factory=dict)


def rrf(ranked_lists: list[list[str]], k: int) -> dict[str, float]:
    """Reciprocal rank fusion. Ranks start at 1."""
    scores: dict[str, float] = {}
    for ranking in ranked_lists:
        for rank, point_id in enumerate(ranking, start=1):
            scores[point_id] = scores.get(point_id, 0.0) + 1.0 / (k + rank)
    return scores


def chunk_filter(product_id: str | None, current_only: bool) -> models.Filter | None:
    must: list[models.Condition] = []
    if product_id:
        must.append(
            models.FieldCondition(key="product_id", match=models.MatchValue(value=product_id))
        )
    if current_only:
        must.append(models.FieldCondition(key="is_current", match=models.MatchValue(value=True)))
    return models.Filter(must=must) if must else None


async def _query(
    res: Resources,
    collection: str,
    query: Any,
    using: str,
    flt: models.Filter | None,
    limit: int,
) -> list[models.ScoredPoint]:
    response = await res.qdrant.query_points(
        collection_name=collection,
        query=query,
        using=using,
        query_filter=flt,
        limit=limit,
        with_payload=True,
    )
    return list(response.points)


async def hybrid_candidates(
    res: Resources,
    embedder: Embedder,
    collection: str,
    text: str,
    flt: models.Filter | None,
    mode: Mode,
    limit: int,
) -> list[Hit]:
    dense_vec, sparse_vec = await asyncio.gather(
        asyncio.to_thread(embedder.query_dense, text),
        asyncio.to_thread(embedder.query_sparse, text),
    )
    sparse = models.SparseVector(indices=sparse_vec.indices, values=sparse_vec.values)
    dense_points: list[models.ScoredPoint] = []
    sparse_points: list[models.ScoredPoint] = []
    if mode in ("dense", "hybrid", "hybrid_rerank"):
        dense_points = await _query(res, collection, dense_vec, DENSE_VECTOR, flt, limit)
    if mode in ("bm25", "hybrid", "hybrid_rerank"):
        sparse_points = await _query(res, collection, sparse, SPARSE_VECTOR, flt, limit)
    payloads = {str(p.id): p.payload or {} for p in [*dense_points, *sparse_points]}
    dense_rank = {str(p.id): i for i, p in enumerate(dense_points, start=1)}
    bm25_rank = {str(p.id): i for i, p in enumerate(sparse_points, start=1)}
    if mode == "dense":
        scores = {str(p.id): float(p.score) for p in dense_points}
    elif mode == "bm25":
        scores = {str(p.id): float(p.score) for p in sparse_points}
    else:
        scores = rrf(
            [[str(p.id) for p in dense_points], [str(p.id) for p in sparse_points]],
            res.settings.rrf_k,
        )
    ordered = sorted(scores, key=lambda pid: scores[pid], reverse=True)
    return [
        Hit(
            point_id=pid,
            payload=payloads[pid],
            score=scores[pid],
            dense_rank=dense_rank.get(pid),
            bm25_rank=bm25_rank.get(pid),
        )
        for pid in ordered
    ]


async def _attach_chunks(res: Resources, hits: list[Hit]) -> list[Hit]:
    ids = [h.payload.get("chunk_id") for h in hits if h.payload.get("chunk_id")]
    records = {c["_id"]: c async for c in res.db["chunks"].find({"_id": {"$in": ids}})}
    kept = []
    for hit in hits:
        record = records.get(hit.payload.get("chunk_id", ""))
        if record is not None:  # Qdrant and MongoDB disagree only before a rebuild
            hit.record = record
            kept.append(hit)
    return kept


async def rerank_hits(embedder: Embedder, query: str, hits: list[Hit], text_of: Any) -> list[Hit]:
    if not hits:
        return hits
    scores = await asyncio.to_thread(embedder.rerank, query, [text_of(h) for h in hits])
    for hit, score in zip(hits, scores, strict=True):
        hit.rerank_score = float(score)
    return sorted(hits, key=lambda h: h.rerank_score or 0.0, reverse=True)


def passage_text(hit: Hit) -> str:
    record = hit.record
    path = " > ".join([record.get("title", ""), *record.get("section_path", [])])
    return f"{path}\n{record.get('text', '')}"


async def search_chunks(
    res: Resources,
    embedder: Embedder,
    query: str,
    *,
    product_id: str | None,
    mode: Mode = "hybrid_rerank",
    limit: int = 10,
    current_only: bool = True,
) -> list[Hit]:
    flt = chunk_filter(product_id, current_only)
    hits = await hybrid_candidates(
        res,
        embedder,
        res.settings.qdrant_chunks_collection,
        query,
        flt,
        mode,
        res.settings.search_candidates,
    )
    hits = await _attach_chunks(res, hits)
    if mode == "hybrid_rerank":
        hits = await rerank_hits(embedder, query, hits, passage_text)
    return hits[:limit]


async def search_precedents(
    res: Resources,
    embedder: Embedder,
    query: str,
    *,
    product_id: str | None,
    limit: int = 3,
) -> list[Hit]:
    flt = chunk_filter(product_id, current_only=False)
    hits = await hybrid_candidates(
        res,
        embedder,
        res.settings.qdrant_precedents_collection,
        query,
        flt,
        "hybrid",
        res.settings.search_candidates,
    )
    ids = [h.payload.get("precedent_id") for h in hits]
    records = {str(p["_id"]): p async for p in res.db["precedents"].find({"_id": {"$in": ids}})}
    found = []
    for hit in hits:
        record = records.get(str(hit.payload.get("precedent_id")))
        if record is not None:
            hit.record = record
            found.append(hit)
    found = await rerank_hits(
        embedder, query, found, lambda h: f"{h.record['question']}\n{h.record['answer']}"
    )
    return found[:limit]


@dataclass
class Evidence:
    passages: list[Hit]
    precedents: list[Hit]
    best_score: float | None
    weak: bool
    timings_ms: dict[str, int]


async def gather_evidence(
    res: Resources, embedder: Embedder, question: str, product_id: str
) -> Evidence:
    started = time.perf_counter()
    passages = await search_chunks(
        res,
        embedder,
        question,
        product_id=product_id,
        mode="hybrid_rerank",
        limit=res.settings.evidence_keep,
    )
    t_passages = time.perf_counter()
    precedents = await search_precedents(
        res, embedder, question, product_id=product_id, limit=res.settings.precedents_keep
    )
    t_done = time.perf_counter()
    best = passages[0].rerank_score if passages else None
    return Evidence(
        passages=passages,
        precedents=precedents,
        best_score=best,
        weak=best is None or best < res.settings.evidence_min_score,
        timings_ms={
            "passages": int((t_passages - started) * 1000),
            "precedents": int((t_done - t_passages) * 1000),
        },
    )


def passage_public(hit: Hit) -> dict[str, Any]:
    r = hit.record
    return {
        "chunk_id": r["_id"],
        "document_id": r["document_id"],
        "title": r["title"],
        "doc_type": r["doc_type"],
        "version": r["version"],
        "page_start": r["page_start"],
        "page_end": r["page_end"],
        "section_path": r.get("section_path", []),
        "kind": r.get("kind"),
        "text": r["text"],
        "fused_score": round(hit.score, 5),
        "rerank_score": round(hit.rerank_score, 4) if hit.rerank_score is not None else None,
        "dense_rank": hit.dense_rank,
        "bm25_rank": hit.bm25_rank,
    }


def precedent_public(hit: Hit) -> dict[str, Any]:
    r = hit.record
    return {
        "id": str(r["_id"]),
        "regulator": r["regulator"],
        "country": r["country"],
        "answered_on": r.get("answered_on"),
        "topic": r.get("topic"),
        "question": r["question"],
        "answer": r["answer"],
        "source": r.get("source"),
        "rerank_score": round(hit.rerank_score, 4) if hit.rerank_score is not None else None,
    }
