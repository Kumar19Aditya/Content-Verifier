"""FastAPI dependencies for authentication, role checks, and CSRF.

Every route under /api must declare either `Depends(require(Action.X))` or
`Depends(public_endpoint)`. A test walks all routes and fails if one declares neither.
"""

from __future__ import annotations

import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated, Any

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, Request

from app.audit.chain import Actor
from app.auth.permissions import Action, Role, can
from app.auth.sessions import CSRF_HEADER, SESSION_COOKIE, Session, load_session
from app.errors import AppError
from app.resources import Resources

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
ACCESS_ATTR = "__access_rule__"


@dataclass(frozen=True)
class CurrentUser:
    id: str
    email: str
    name: str
    role: Role
    session: Session

    @property
    def actor(self) -> Actor:
        return Actor(id=self.id, email=self.email, role=self.role.value)


def get_resources(request: Request) -> Resources:
    res: Resources = request.app.state.resources
    return res


def check_origin(request: Request) -> None:
    """Reject state-changing requests sent from another site."""
    if request.method not in UNSAFE_METHODS:
        return
    origin = request.headers.get("origin")
    if origin is None:
        return  # non-browser clients send no Origin; CSRF token and SameSite still apply
    allowed = get_resources(request).settings.allowed_origins
    if origin not in allowed:
        raise AppError(403, "origin_not_allowed", "Requests from this origin are not allowed.")


async def authenticate(request: Request) -> CurrentUser:
    res = get_resources(request)
    session = await load_session(res.db, res.settings, request.cookies.get(SESSION_COOKIE))
    if session is None:
        raise AppError(401, "unauthorized", "Please sign in.")
    try:
        user_oid = ObjectId(session.user_id)
    except InvalidId as exc:
        raise AppError(401, "unauthorized", "Please sign in.") from exc
    user = await res.db["users"].find_one({"_id": user_oid})
    if user is None or not user.get("active", False):
        raise AppError(401, "unauthorized", "Please sign in.")
    if request.method in UNSAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not sent or not secrets.compare_digest(sent, session.csrf_token):
            raise AppError(403, "csrf_failed", "Missing or invalid CSRF token. Reload the page.")
    return CurrentUser(
        id=str(user["_id"]),
        email=user["email"],
        name=user["name"],
        role=Role(user["role"]),
        session=session,
    )


def require(action: Action) -> Callable[[Request], Awaitable[CurrentUser]]:
    """Dependency: the caller must be signed in and their role must allow `action`."""

    async def dependency(request: Request) -> CurrentUser:
        check_origin(request)
        user = await authenticate(request)
        if not can(user.role, action):
            raise AppError(
                403,
                "forbidden",
                "Your role does not allow this action.",
                {"action": action.value, "role": user.role.value},
            )
        return user

    setattr(dependency, ACCESS_ATTR, action.value)
    return dependency


async def authenticated(request: Request) -> CurrentUser:
    """Dependency for endpoints any signed-in user may call (for example /me, logout)."""
    check_origin(request)
    return await authenticate(request)


setattr(authenticated, ACCESS_ATTR, "authenticated")


async def public_endpoint(request: Request) -> None:
    """Dependency marking an endpoint that needs no sign-in (only login)."""
    check_origin(request)


setattr(public_endpoint, ACCESS_ATTR, "public")


def access_rule_of(dependency: Any) -> str | None:
    rule = getattr(dependency, ACCESS_ATTR, None)
    return rule if isinstance(rule, str) else None


SignedIn = Annotated[CurrentUser, Depends(authenticated)]
