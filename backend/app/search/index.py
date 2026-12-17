"""Write chunks to Qdrant. Point IDs are derived from (document, position), so indexing the
same document again overwrites its points instead of adding duplicates."""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from typing import Any

from qdrant_client import AsyncQdrantClient, models

from app.db.qdrant import DENSE_VECTOR, SPARSE_VECTOR
from app.search.embeddings import SparseVec

POINT_NAMESPACE = uuid.UUID("6f1c7a52-3b8e-4d7e-9a43-2a7f0c9d5e11")


def point_id(kind: str, entity_id: str, position: int) -> str:
    return str(uuid.uuid5(POINT_NAMESPACE, f"{kind}:{entity_id}:{position}"))


def chunk_point_id(document_id: str, position: int) -> str:
    return point_id("chunk", document_id, position)


async def upsert_points(
    client: AsyncQdrantClient,
    collection: str,
    ids: Sequence[str],
    dense: Sequence[list[float]],
    sparse: Sequence[SparseVec],
    payloads: Sequence[dict[str, Any]],
) -> None:
    points = [
        models.PointStruct(
            id=pid,
            vector={
                DENSE_VECTOR: d,
                SPARSE_VECTOR: models.SparseVector(indices=s.indices, values=s.values),
            },
            payload=p,
        )
        for pid, d, s, p in zip(ids, dense, sparse, payloads, strict=True)
    ]
    await client.upsert(collection_name=collection, points=points, wait=True)


def _document_filter(document_id: str, min_position: int | None = None) -> models.Filter:
    must: list[models.Condition] = [
        models.FieldCondition(key="document_id", match=models.MatchValue(value=document_id))
    ]
    if min_position is not None:
        must.append(models.FieldCondition(key="position", range=models.Range(gte=min_position)))
    return models.Filter(must=must)


async def delete_document_points(
    client: AsyncQdrantClient, collection: str, document_id: str, min_position: int = 0
) -> None:
    """Delete a document's points at or after `min_position` (stale chunks from a longer
    earlier run)."""
    await client.delete(
        collection_name=collection,
        points_selector=models.FilterSelector(filter=_document_filter(document_id, min_position)),
        wait=True,
    )


async def set_document_current(
    client: AsyncQdrantClient, collection: str, document_id: str, is_current: bool
) -> None:
    await client.set_payload(
        collection_name=collection,
        payload={"is_current": is_current},
        points=models.FilterSelector(filter=_document_filter(document_id)),
        wait=True,
    )


async def count_document_points(
    client: AsyncQdrantClient, collection: str, document_id: str
) -> int:
    result = await client.count(
        collection_name=collection, count_filter=_document_filter(document_id), exact=True
    )
    return int(result.count)
