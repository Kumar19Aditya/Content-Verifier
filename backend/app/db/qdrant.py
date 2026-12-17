"""Qdrant access. This app only creates or touches collections whose names start with
`settings.qdrant_prefix`. Existing collections are verified, never altered."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from qdrant_client import AsyncQdrantClient, models

logger = logging.getLogger(__name__)

DENSE_VECTOR = "dense"
SPARSE_VECTOR = "bm25"
PAYLOAD_INDEXES: dict[str, models.PayloadSchemaType] = {
    "product_id": models.PayloadSchemaType.KEYWORD,
    "document_id": models.PayloadSchemaType.KEYWORD,
    "version": models.PayloadSchemaType.INTEGER,
    "position": models.PayloadSchemaType.INTEGER,
    "is_current": models.PayloadSchemaType.BOOL,
    "doc_type": models.PayloadSchemaType.KEYWORD,
    "topic": models.PayloadSchemaType.KEYWORD,
    "country": models.PayloadSchemaType.KEYWORD,
}


class QdrantConfigError(RuntimeError):
    """An existing collection does not have the layout this app needs."""


@dataclass(frozen=True)
class CollectionSpec:
    name: str
    dense_dim: int


def create_qdrant_client(url: str, api_key: str | None) -> AsyncQdrantClient:
    return AsyncQdrantClient(url=url, api_key=api_key or None, timeout=5, prefer_grpc=False)


def _assert_owned(name: str, prefix: str) -> None:
    if not prefix or not name.startswith(prefix):
        raise ValueError(f"Refusing to touch Qdrant collection outside prefix {prefix!r}")


async def ensure_collection(client: AsyncQdrantClient, spec: CollectionSpec, prefix: str) -> str:
    """Create the collection if missing, otherwise check its layout. Returns 'created' or
    'exists'. Raises QdrantConfigError if an existing collection has a different layout."""
    _assert_owned(spec.name, prefix)
    if await client.collection_exists(spec.name):
        await _verify_layout(client, spec)
        status = "exists"
    else:
        await client.create_collection(
            collection_name=spec.name,
            vectors_config={
                DENSE_VECTOR: models.VectorParams(
                    size=spec.dense_dim, distance=models.Distance.COSINE
                )
            },
            sparse_vectors_config={
                SPARSE_VECTOR: models.SparseVectorParams(modifier=models.Modifier.IDF)
            },
        )
        status = "created"
    existing = (await client.get_collection(spec.name)).payload_schema or {}
    for field, schema in PAYLOAD_INDEXES.items():
        current = existing.get(field)
        if current is not None and current.data_type == schema:
            continue
        # Missing, or created with another type by an earlier version of this app (the
        # collection is this app's own, inside the prefix).
        await client.create_payload_index(
            collection_name=spec.name, field_name=field, field_schema=schema, wait=True
        )
    logger.info("qdrant_collection_ready", extra={"collection": spec.name, "status": status})
    return status


async def _verify_layout(client: AsyncQdrantClient, spec: CollectionSpec) -> None:
    info = await client.get_collection(spec.name)
    params = info.config.params
    vectors = params.vectors
    dense = vectors.get(DENSE_VECTOR) if isinstance(vectors, dict) else None
    if dense is None or dense.size != spec.dense_dim or dense.distance != models.Distance.COSINE:
        raise QdrantConfigError(
            f"Collection {spec.name} exists but its '{DENSE_VECTOR}' vector is not "
            f"{spec.dense_dim}-dim cosine."
        )
    sparse = params.sparse_vectors or {}
    if SPARSE_VECTOR not in sparse:
        raise QdrantConfigError(
            f"Collection {spec.name} exists but has no '{SPARSE_VECTOR}' sparse vector."
        )
