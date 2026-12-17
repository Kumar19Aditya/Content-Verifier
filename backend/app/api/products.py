from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action
from app.products import create_product, to_public

router = APIRouter(prefix="/api/products", tags=["products"])

Reader = Annotated[CurrentUser, Depends(require(Action.WORKSPACE_READ))]
Manager = Annotated[CurrentUser, Depends(require(Action.PRODUCT_MANAGE))]


class CreateProductRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)


@router.get("")
async def list_products(request: Request, _: Reader) -> dict[str, Any]:
    res = get_resources(request)
    products = await res.db["products"].find({}).sort("name", 1).to_list(length=500)
    return {"products": [to_public(p) for p in products]}


@router.post("", status_code=201)
async def create(body: CreateProductRequest, request: Request, user: Manager) -> dict[str, Any]:
    product = await create_product(get_resources(request), user.actor, body.name, body.description)
    return {"product": to_public(product)}
