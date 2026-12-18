from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.auth.deps import CurrentUser, get_resources, require
from app.auth.permissions import Action, Role
from app.errors import AppError
from app.users import create_user, set_password, to_public, update_user

router = APIRouter(prefix="/api/users", tags=["users"])

Admin = Annotated[CurrentUser, Depends(require(Action.USERS_MANAGE))]


class CreateUserRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    name: str = Field(min_length=1, max_length=200)
    role: Role
    password: str = Field(min_length=12, max_length=1024)


class UpdateUserRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    role: Role | None = None
    active: bool | None = None
    pending: bool | None = None
    reason: str = Field(min_length=3, max_length=1000)


class SetPasswordRequest(BaseModel):
    password: str = Field(min_length=12, max_length=1024)
    reason: str = Field(min_length=3, max_length=1000)


@router.get("")
async def list_users(request: Request, _: Admin) -> dict[str, Any]:
    res = get_resources(request)
    users = await res.db["users"].find({}).sort("email", 1).to_list(length=1000)
    return {"users": [to_public(u) for u in users]}


@router.post("", status_code=201)
async def create(
    body: CreateUserRequest,
    request: Request,
    user: Admin,
) -> dict[str, Any]:
    created = await create_user(
        get_resources(request),
        user.actor,
        email=body.email,
        name=body.name,
        role=body.role,
        password=body.password,
    )
    return {"user": to_public(created)}


@router.patch("/{user_id}")
async def update(
    user_id: str,
    body: UpdateUserRequest,
    request: Request,
    user: Admin,
) -> dict[str, Any]:
    changes = body.model_dump(exclude={"reason"}, exclude_none=True)
    if not changes:
        raise AppError(422, "validation_error", "Nothing to change.")
    updated = await update_user(get_resources(request), user.actor, user_id, changes, body.reason)
    return {"user": to_public(updated)}


@router.post("/{user_id}/password")
async def change_password(
    user_id: str,
    body: SetPasswordRequest,
    request: Request,
    user: Admin,
) -> dict[str, str]:
    await set_password(get_resources(request), user.actor, user_id, body.password, body.reason)
    return {"status": "password_changed"}
