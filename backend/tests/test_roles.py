"""Each role is blocked from actions it should not have."""

from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.routing import APIRoute, iter_route_contexts

from app.auth.deps import access_rule_of
from app.auth.permissions import PERMISSIONS, Action, Role, can
from tests.conftest import ClientFactory

# The intended policy, written out independently of app/auth/permissions.py.
# If either side changes, this test forces a deliberate update.
EXPECTED: dict[Action, set[Role]] = {
    Action.WORKSPACE_READ: {Role.COORDINATOR, Role.EXPERT, Role.APPROVER, Role.ADMIN},
    Action.PRODUCT_MANAGE: {Role.COORDINATOR},
    Action.DOCUMENT_UPLOAD: {Role.COORDINATOR},
    Action.LETTER_UPLOAD: {Role.COORDINATOR},
    Action.QUESTION_EDIT: {Role.COORDINATOR},
    Action.QUESTION_ASSIGN: {Role.COORDINATOR},
    Action.EXPORT_LETTER: {Role.COORDINATOR, Role.APPROVER},
    Action.DRAFT_GENERATE: {Role.EXPERT},
    Action.DRAFT_EDIT: {Role.EXPERT},
    Action.DRAFT_SUBMIT: {Role.EXPERT},
    Action.CONFLICT_RESOLVE: {Role.EXPERT, Role.APPROVER},
    Action.COMMENT: {Role.EXPERT, Role.APPROVER},
    Action.DRAFT_APPROVE: {Role.APPROVER},
    Action.DRAFT_REJECT: {Role.APPROVER},
    Action.DRAFT_SIGN: {Role.APPROVER},
    Action.USERS_MANAGE: {Role.ADMIN},
    Action.AUDIT_READ: {Role.ADMIN},
}


@pytest.mark.parametrize("action", list(Action))
@pytest.mark.parametrize("role", list(Role))
def test_permission_matrix(role: Role, action: Action) -> None:
    assert can(role, action) is (role in EXPECTED[action])


def test_matrix_covers_every_action() -> None:
    assert set(PERMISSIONS) == set(Action) == set(EXPECTED)


def test_only_approvers_can_approve_or_sign_and_admins_cannot() -> None:
    for action in (Action.DRAFT_APPROVE, Action.DRAFT_SIGN):
        assert [r for r in Role if can(r, action)] == [Role.APPROVER]


def test_unknown_role_has_no_permissions() -> None:
    assert not any(can("superuser", a) for a in Action)
    assert not any(can(None, a) for a in Action)


def _api_routes(app: FastAPI) -> list[APIRoute]:
    """All /api routes, including those in included routers. FastAPI 0.168 stores included
    routers lazily, so `app.routes` alone does not list them."""
    routes = []
    for ctx in iter_route_contexts(app.routes):
        route = getattr(ctx, "starlette_route", None) or getattr(ctx, "original_route", None)
        if isinstance(route, APIRoute) and route.path.startswith("/api"):
            routes.append(route)
    return routes


def _rules(route: APIRoute) -> list[str | None]:
    return [access_rule_of(dep.call) for dep in route.dependant.dependencies]


def test_route_walker_finds_the_api(app: FastAPI) -> None:
    # Guards against this test file passing vacuously if route discovery breaks.
    paths = {r.path for r in _api_routes(app)}
    assert {"/api/auth/login", "/api/users", "/api/audit/verify"} <= paths
    assert len(_api_routes(app)) >= 9


def test_every_api_route_declares_an_access_rule(app: FastAPI) -> None:
    missing = [
        f"{sorted(route.methods or [])} {route.path}"
        for route in _api_routes(app)
        if not any(_rules(route))
    ]
    assert missing == [], f"Routes without a role check: {missing}"


def test_only_sign_in_and_sign_up_are_public(app: FastAPI) -> None:
    public = sorted(route.path for route in _api_routes(app) if "public" in _rules(route))
    assert public == ["/api/auth/login", "/api/auth/register"]


# Endpoint-level checks: (method, path, json body, action required)
ENDPOINTS: list[tuple[str, str, dict[str, Any] | None, Action]] = [
    ("GET", "/api/users", None, Action.USERS_MANAGE),
    (
        "POST",
        "/api/users",
        {
            "email": "new-{n}@example.test",
            "name": "N",
            "role": "expert",
            "password": "a-long-enough-password",
        },
        Action.USERS_MANAGE,
    ),
    ("PATCH", "/api/users/{self_id}", {"name": "Renamed", "reason": "test"}, Action.USERS_MANAGE),
    (
        "POST",
        "/api/users/{self_id}/password",
        {"password": "another-long-password", "reason": "test"},
        Action.USERS_MANAGE,
    ),
    ("GET", "/api/audit", None, Action.AUDIT_READ),
    ("GET", "/api/audit/verify", None, Action.AUDIT_READ),
]


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize(("method", "path", "body", "action"), ENDPOINTS)
async def test_endpoint_role_enforcement(
    client_for: ClientFactory,
    role: Role,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    action: Action,
) -> None:
    c, csrf, user = await client_for(role)
    url = path.format(self_id=user["id"])
    payload = None
    if body is not None:
        payload = {
            k: (v.format(n=user["id"]) if isinstance(v, str) else v) for k, v in body.items()
        }
    response = await c.request(method, url, json=payload, headers={"x-csrf-token": csrf})
    if can(role, action):
        assert response.status_code < 400, response.text
    else:
        assert response.status_code == 403, response.text
        error = response.json()["error"]
        assert error["code"] == "forbidden"
        assert error["details"] == {"action": action.value, "role": role.value}


@pytest.mark.parametrize(("method", "path", "body", "action"), ENDPOINTS)
async def test_anonymous_is_rejected_everywhere(
    client: httpx.AsyncClient,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    action: Action,
) -> None:
    url = path.format(self_id="000000000000000000000000")
    response = await client.request(method, url, json=body)
    assert response.status_code == 401


async def test_forbidden_attempt_changes_nothing(client_for: ClientFactory) -> None:
    expert, csrf, user = await client_for(Role.EXPERT)
    response = await expert.patch(
        f"/api/users/{user['id']}",
        json={"role": "admin", "reason": "self-promotion"},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 403
    me = await expert.get("/api/auth/me")
    assert me.json()["user"]["role"] == "expert"


async def test_admin_cannot_lock_themselves_out(client_for: ClientFactory) -> None:
    admin, csrf, user = await client_for(Role.ADMIN)
    for change in ({"active": False}, {"role": "expert"}):
        response = await admin.patch(
            f"/api/users/{user['id']}",
            json={**change, "reason": "oops"},
            headers={"x-csrf-token": csrf},
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "self_lockout"
