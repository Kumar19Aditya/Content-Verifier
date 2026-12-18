from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import httpx
import pytest
from fastapi import FastAPI

from app.auth.passwords import hash_password, verify_password
from app.auth.permissions import Role
from app.auth.sessions import CSRF_COOKIE, SESSION_COOKIE, hash_token
from app.config import Settings
from app.main import create_app
from app.resources import Resources
from tests.conftest import TEST_PASSWORD, ClientFactory, login

MakeUser = Callable[..., Awaitable[dict[str, Any]]]


def _set_cookie_headers(response: httpx.Response) -> dict[str, str]:
    headers = {}
    for raw in response.headers.get_list("set-cookie"):
        name = raw.split("=", 1)[0]
        headers[name] = raw.lower()
    return headers


# ---- Passwords --------------------------------------------------------------------------


def test_argon2_hash_and_verify() -> None:
    hashed = hash_password("a-long-enough-password")
    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "a-long-enough-password")
    assert not verify_password(hashed, "wrong-password-here")
    assert not verify_password(None, "anything-at-all")


def test_short_password_rejected() -> None:
    with pytest.raises(ValueError, match="at least 12"):
        hash_password("short")


# ---- Login, cookies, me, logout --------------------------------------------------------


async def test_login_sets_httponly_samesite_cookies(
    client: httpx.AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user(Role.EXPERT)
    response = await client.post(
        "/api/auth/login", json={"email": user["email"].upper(), "password": TEST_PASSWORD}
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["user"]["role"] == "expert"
    assert "password_hash" not in body["user"]
    assert "draft.edit" in body["user"]["permissions"]
    cookies = _set_cookie_headers(response)
    session_cookie = cookies[SESSION_COOKIE]
    assert "httponly" in session_cookie
    assert "samesite=strict" in session_cookie
    assert "secure" not in session_cookie  # COOKIE_SECURE is off for local http
    csrf_cookie = cookies[CSRF_COOKIE]
    assert "httponly" not in csrf_cookie
    assert body["csrf_token"] in response.headers.get_list("set-cookie")[1]


async def test_secure_flag_follows_setting(test_settings: Settings, make_user: MakeUser) -> None:
    user = await make_user(Role.EXPERT)
    secure_app: FastAPI = create_app(test_settings.model_copy(update={"cookie_secure": True}))
    async with secure_app.router.lifespan_context(secure_app):
        transport = httpx.ASGITransport(app=secure_app)
        async with httpx.AsyncClient(transport=transport, base_url="https://t") as c:
            response = await c.post(
                "/api/auth/login", json={"email": user["email"], "password": TEST_PASSWORD}
            )
    assert response.status_code == 200
    assert "secure" in _set_cookie_headers(response)[SESSION_COOKIE]


async def test_wrong_password_and_unknown_email_look_the_same(
    client: httpx.AsyncClient, make_user: MakeUser
) -> None:
    user = await make_user(Role.EXPERT)
    wrong = await client.post(
        "/api/auth/login", json={"email": user["email"], "password": "not-the-password"}
    )
    unknown = await client.post(
        "/api/auth/login", json={"email": "nobody@example.test", "password": "whatever-pass"}
    )
    for response in (wrong, unknown):
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"
        assert SESSION_COOKIE not in response.cookies
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_inactive_user_cannot_sign_in(
    client: httpx.AsyncClient, make_user: MakeUser, resources: Resources
) -> None:
    user = await make_user(Role.EXPERT)
    await resources.db["users"].update_one({"email": user["email"]}, {"$set": {"active": False}})
    response = await client.post(
        "/api/auth/login", json={"email": user["email"], "password": TEST_PASSWORD}
    )
    assert response.status_code == 401


async def test_me_requires_sign_in(client: httpx.AsyncClient) -> None:
    response = await client.get("/api/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


async def test_me_and_logout(client_for: ClientFactory) -> None:
    c, csrf, user = await client_for(Role.APPROVER)
    me = await c.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["email"] == user["email"]
    assert me.json()["csrf_token"] == csrf
    out = await c.post("/api/auth/logout", headers={"x-csrf-token": csrf})
    assert out.status_code == 200
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_old_session_token_is_useless_after_logout(
    app: FastAPI, client_for: ClientFactory
) -> None:
    c, csrf, _ = await client_for(Role.EXPERT)
    token = c.cookies[SESSION_COOKIE]
    await c.post("/api/auth/logout", headers={"x-csrf-token": csrf})
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://testserver", cookies={SESSION_COOKIE: token}
    ) as replay:
        assert (await replay.get("/api/auth/me")).status_code == 401


async def test_session_token_is_stored_hashed(
    client_for: ClientFactory, resources: Resources
) -> None:
    c, _, _ = await client_for(Role.EXPERT)
    token = c.cookies[SESSION_COOKIE]
    assert await resources.db["sessions"].find_one({"token_hash": token}) is None
    assert await resources.db["sessions"].find_one({"token_hash": hash_token(token)}) is not None


async def test_idle_expired_session_is_rejected(
    client_for: ClientFactory, resources: Resources
) -> None:
    c, _, _ = await client_for(Role.EXPERT)
    token_hash = hash_token(c.cookies[SESSION_COOKIE])
    doc = await resources.db["sessions"].find_one({"token_hash": token_hash})
    assert doc is not None
    await resources.db["sessions"].update_one(
        {"_id": doc["_id"]}, {"$set": {"expires_at": doc["created_at"] - timedelta(seconds=1)}}
    )
    assert (await c.get("/api/auth/me")).status_code == 401
    assert await resources.db["sessions"].find_one({"_id": doc["_id"]}) is None


async def test_absolute_expiry_is_enforced(client_for: ClientFactory, resources: Resources) -> None:
    c, _, _ = await client_for(Role.EXPERT)
    token_hash = hash_token(c.cookies[SESSION_COOKIE])
    doc = await resources.db["sessions"].find_one({"token_hash": token_hash})
    assert doc is not None
    await resources.db["sessions"].update_one(
        {"_id": doc["_id"]},
        {"$set": {"absolute_expires_at": doc["created_at"] - timedelta(seconds=1)}},
    )
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_session_lifetime_matches_settings(
    client_for: ClientFactory, resources: Resources, test_settings: Settings
) -> None:
    c, _, _ = await client_for(Role.EXPERT)
    doc = await resources.db["sessions"].find_one(
        {"token_hash": hash_token(c.cookies[SESSION_COOKIE])}
    )
    assert doc is not None
    assert doc["expires_at"] - doc["created_at"] == timedelta(
        minutes=test_settings.session_idle_minutes
    )
    assert doc["absolute_expires_at"] - doc["created_at"] == timedelta(
        hours=test_settings.session_absolute_hours
    )


async def test_role_change_ends_existing_sessions(
    client_for: ClientFactory, resources: Resources
) -> None:
    admin, admin_csrf, _ = await client_for(Role.ADMIN)
    expert, _, expert_user = await client_for(Role.EXPERT)
    response = await admin.patch(
        f"/api/users/{expert_user['id']}",
        json={"role": "approver", "reason": "Moved to approvals"},
        headers={"x-csrf-token": admin_csrf},
    )
    assert response.status_code == 200, response.text
    assert (await expert.get("/api/auth/me")).status_code == 401


# ---- CSRF and origin -------------------------------------------------------------------


async def test_unsafe_request_without_csrf_token_is_rejected(client_for: ClientFactory) -> None:
    c, _, _ = await client_for(Role.EXPERT)
    response = await c.post("/api/auth/logout")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"
    assert (await c.get("/api/auth/me")).status_code == 200  # still signed in


async def test_unsafe_request_with_wrong_csrf_token_is_rejected(
    client_for: ClientFactory,
) -> None:
    c, _, _ = await client_for(Role.EXPERT)
    response = await c.post("/api/auth/logout", headers={"x-csrf-token": "forged"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "csrf_failed"


async def test_csrf_token_from_another_session_is_rejected(client_for: ClientFactory) -> None:
    c1, _, _ = await client_for(Role.EXPERT)
    _, csrf2, _ = await client_for(Role.EXPERT)
    response = await c1.post("/api/auth/logout", headers={"x-csrf-token": csrf2})
    assert response.status_code == 403


async def test_foreign_origin_is_rejected(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user(Role.EXPERT)
    response = await client.post(
        "/api/auth/login",
        json={"email": user["email"], "password": TEST_PASSWORD},
        headers={"origin": "https://evil.example"},
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "origin_not_allowed"


async def test_allowed_origin_is_accepted(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user(Role.EXPERT)
    response = await client.post(
        "/api/auth/login",
        json={"email": user["email"], "password": TEST_PASSWORD},
        headers={"origin": "http://localhost:5173"},
    )
    assert response.status_code == 200


async def test_login_helper_returns_csrf(client: httpx.AsyncClient, make_user: MakeUser) -> None:
    user = await make_user(Role.COORDINATOR)
    csrf = await login(client, user["email"], user["password"])
    assert csrf == client.cookies[CSRF_COOKIE]


async def test_login_rate_limit(
    client: httpx.AsyncClient, make_user: MakeUser, resources: Resources
) -> None:
    user = await make_user(Role.EXPERT)
    await resources.db["login_attempts"].delete_many({})
    original = resources.settings
    resources.settings = original.model_copy(update={"login_max_failures": 5})
    try:
        for _ in range(5):
            r = await client.post(
                "/api/auth/login", json={"email": user["email"], "password": "wrong-password-x"}
            )
            assert r.status_code == 401
        blocked = await client.post(
            "/api/auth/login", json={"email": user["email"], "password": TEST_PASSWORD}
        )
        assert blocked.status_code == 429  # even the right password is refused for now
        assert blocked.json()["error"]["code"] == "too_many_attempts"
        assert blocked.json()["error"]["details"]["retry_after_seconds"] > 0
    finally:
        resources.settings = original
        await resources.db["login_attempts"].delete_many({})


def test_api_host_must_be_loopback() -> None:
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(api_host="0.0.0.0")  # noqa: S104
    assert Settings(api_host="127.0.0.1").api_host == "127.0.0.1"


async def test_sign_up_creates_a_pending_account_until_approved(
    client: httpx.AsyncClient, client_for: ClientFactory, resources: Resources
) -> None:
    email = "newcomer-signup@example.test"
    r = await client.post(
        "/api/auth/register", json={"name": "New Comer", "email": email, "password": TEST_PASSWORD}
    )
    assert r.status_code == 202
    same = await client.post(
        "/api/auth/register",
        json={"name": "Someone Else", "email": email, "password": TEST_PASSWORD},
    )
    assert same.status_code == 202 and same.json() == r.json()  # no account enumeration
    pending = await client.post("/api/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert pending.status_code == 403
    assert pending.json()["error"]["code"] == "account_pending"
    wrong = await client.post("/api/auth/login", json={"email": email, "password": "nope-nope-x"})
    assert wrong.status_code == 401  # a wrong password does not reveal the pending state

    admin, csrf, _ = await client_for(Role.ADMIN)
    users = (await admin.get("/api/users")).json()["users"]
    me = next(u for u in users if u["email"] == email)
    assert me["pending"] is True and me["active"] is False and me["requested_at"]
    ok = await admin.patch(
        f"/api/users/{me['id']}",
        json={"active": True, "role": "approver", "reason": "Approved access request"},
        headers={"x-csrf-token": csrf},
    )
    assert ok.status_code == 200 and ok.json()["user"]["pending"] is False
    signed = await client.post("/api/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert signed.status_code == 200 and signed.json()["user"]["role"] == "approver"
    events = await resources.db["audit_events"].find({"entity_id": me["id"]}).to_list(None)
    assert [e["action"] for e in events][:1] == ["user.register"]


async def test_sign_up_validates_input(client: httpx.AsyncClient) -> None:
    short = await client.post(
        "/api/auth/register", json={"name": "X Y", "email": "a@example.test", "password": "short"}
    )
    assert short.status_code == 422
    bad = await client.post(
        "/api/auth/register",
        json={"name": "X Y", "email": "not-an-email", "password": TEST_PASSWORD},
    )
    assert bad.status_code == 422
