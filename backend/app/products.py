"""Products (medicines). Changes are audited in the same transaction."""

from __future__ import annotations

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import DuplicateKeyError

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.db.mongo import Document
from app.errors import AppError
from app.resources import Resources


def to_public(product: Document) -> dict[str, Any]:
    return {
        "id": str(product["_id"]),
        "name": product["name"],
        "description": product.get("description", ""),
        "created_at": product.get("created_at"),
    }


def parse_product_id(product_id: str) -> ObjectId:
    try:
        return ObjectId(product_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Product not found.") from exc


async def get_product(res: Resources, product_id: str) -> Document:
    product = await res.db["products"].find_one({"_id": parse_product_id(product_id)})
    if product is None:
        raise AppError(404, "not_found", "Product not found.")
    return product


async def create_product(res: Resources, actor: Actor, name: str, description: str) -> Document:
    name = " ".join(name.split())
    if not name:
        raise AppError(422, "validation_error", "Name is required.")
    product: Document = {
        "_id": ObjectId(),
        "name": name,
        "description": description.strip(),
        "created_at": utc_now_ms(),
    }

    async def work(session: AsyncClientSession) -> None:
        await res.db["products"].insert_one(product, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="product.create",
            entity_type="product",
            entity_id=str(product["_id"]),
            new={"name": name, "description": product["description"]},
        )

    try:
        await audited_transaction(res.mongo, work)
    except DuplicateKeyError as exc:
        raise AppError(409, "product_exists", "A product with this name already exists.") from exc
    return product
