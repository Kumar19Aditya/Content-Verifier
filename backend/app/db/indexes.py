"""MongoDB index definitions. `ensure_indexes` only creates indexes in this app's database;
it never drops or changes an index or collection."""

from __future__ import annotations

import logging

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.asynchronous.database import AsyncDatabase

from app.db.mongo import Document

logger = logging.getLogger(__name__)

INDEXES: dict[str, list[IndexModel]] = {
    "users": [
        IndexModel([("email", ASCENDING)], unique=True, name="email_unique"),
    ],
    "sessions": [
        IndexModel([("token_hash", ASCENDING)], unique=True, name="token_hash_unique"),
        IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="expires_ttl"),
        IndexModel([("user_id", ASCENDING)], name="user"),
    ],
    "login_attempts": [
        IndexModel([("email", ASCENDING), ("at", ASCENDING)], name="email_at"),
        IndexModel([("ip", ASCENDING), ("at", ASCENDING)], name="ip_at"),
        IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="expires_ttl"),
    ],
    "products": [
        IndexModel([("name", ASCENDING)], unique=True, name="name_unique"),
    ],
    "documents": [
        IndexModel(
            [("product_id", ASCENDING), ("file_hash", ASCENDING)],
            unique=True,
            name="product_file_hash_unique",
        ),
        IndexModel([("product_id", ASCENDING), ("status", ASCENDING)], name="product_status"),
        IndexModel(
            [("product_id", ASCENDING), ("title_key", ASCENDING), ("version", ASCENDING)],
            unique=True,
            name="product_title_version_unique",
        ),
    ],
    "chunks": [
        IndexModel(
            [("document_id", ASCENDING), ("position", ASCENDING)],
            unique=True,
            name="document_position_unique",
        ),
        IndexModel([("product_id", ASCENDING)], name="product"),
    ],
    "letters": [
        IndexModel(
            [("product_id", ASCENDING), ("file_hash", ASCENDING)],
            unique=True,
            name="product_file_hash_unique",
        ),
        IndexModel([("status", ASCENDING), ("deadline", ASCENDING)], name="status_deadline"),
        IndexModel([("product_id", ASCENDING)], name="product"),
    ],
    "questions": [
        IndexModel([("letter_id", ASCENDING), ("position", ASCENDING)], name="letter_position"),
        IndexModel([("status", ASCENDING), ("deadline", ASCENDING)], name="status_deadline"),
        IndexModel([("assignee_id", ASCENDING), ("status", ASCENDING)], name="assignee_status"),
    ],
    "drafts": [
        IndexModel(
            [("question_id", ASCENDING), ("version", DESCENDING)],
            unique=True,
            name="question_version_unique",
        ),
    ],
    "facts": [
        IndexModel(
            [("product_id", ASCENDING), ("metric", ASCENDING), ("unit", ASCENDING)],
            name="product_metric_unit",
        ),
        IndexModel([("source_id", ASCENDING)], name="source"),
    ],
    "conflicts": [
        IndexModel([("key", ASCENDING)], unique=True, name="key_unique"),
        IndexModel(
            [("question_ids", ASCENDING), ("status", ASCENDING)], name="question_ids_status"
        ),
        IndexModel([("product_id", ASCENDING), ("status", ASCENDING)], name="product_status"),
    ],
    "fact_scans": [
        IndexModel(
            [("product_id", ASCENDING), ("source_id", ASCENDING)],
            unique=True,
            name="product_source_unique",
        ),
    ],
    "precedents": [
        IndexModel([("product_id", ASCENDING), ("country", ASCENDING)], name="product_country"),
    ],
    "signatures": [
        IndexModel([("draft_id", ASCENDING)], name="draft"),
        IndexModel([("question_id", ASCENDING)], name="question"),
    ],
    "comments": [
        IndexModel([("question_id", ASCENDING), ("created_at", ASCENDING)], name="question_time"),
    ],
    "jobs": [
        IndexModel(
            [("status", ASCENDING), ("run_after", ASCENDING), ("created_at", ASCENDING)],
            name="queue_order",
        ),
        IndexModel([("lease_expires_at", ASCENDING)], name="lease_expiry"),
        IndexModel([("ref_type", ASCENDING), ("ref_id", ASCENDING)], name="ref"),
    ],
    "llm_usage": [
        IndexModel(
            [("model", ASCENDING), ("window", ASCENDING), ("window_start", ASCENDING)],
            unique=True,
            name="model_window_unique",
        ),
        IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="expires_ttl"),
    ],
    "llm_calls": [
        IndexModel([("at", DESCENDING)], name="at"),
        IndexModel([("task", ASCENDING), ("at", DESCENDING)], name="task_at"),
    ],
    "llm_cache": [
        IndexModel([("key", ASCENDING)], unique=True, name="key_unique"),
    ],
    "audit_events": [
        IndexModel([("seq", ASCENDING)], unique=True, name="seq_unique"),
        IndexModel(
            [("entity_type", ASCENDING), ("entity_id", ASCENDING), ("at", ASCENDING)],
            name="entity_time",
        ),
        IndexModel([("action", ASCENDING), ("seq", DESCENDING)], name="action_seq"),
    ],
}


async def ensure_indexes(db: AsyncDatabase[Document]) -> list[str]:
    """Create missing indexes. Returns the names of the collections handled."""
    for collection, models in INDEXES.items():
        await db[collection].create_indexes(models)
    logger.info("mongo_indexes_ready", extra={"collections": len(INDEXES)})
    return list(INDEXES)
