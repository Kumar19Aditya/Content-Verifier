from __future__ import annotations

from pathlib import Path

import httpx

from app.cli import DEMO_USERS, seed_demo_users
from app.resources import Resources


async def test_seed_creates_one_user_per_role_and_is_idempotent(
    resources: Resources, client: httpx.AsyncClient, tmp_path: Path
) -> None:
    creds = tmp_path / "demo_users.txt"
    rows = await seed_demo_users(resources, creds)
    assert {role for _, role, _ in rows} == {"coordinator", "expert", "approver", "admin"}
    assert all(status == "created" for _, _, status in rows)

    lines = [ln for ln in creds.read_text(encoding="utf-8").splitlines() if "@" in ln]
    assert len(lines) == 4
    passwords = {ln.split()[1]: ln.split()[2] for ln in lines}
    assert len(set(passwords.values())) == 4  # all different
    assert all(len(p) >= 16 for p in passwords.values())

    for email, _, role in DEMO_USERS:
        response = await client.post(
            "/api/auth/login", json={"email": email, "password": passwords[email]}
        )
        assert response.status_code == 200
        assert response.json()["user"]["role"] == role.value
        client.cookies.clear()

    again = await seed_demo_users(resources, creds)
    assert all(status.startswith("already exists") for _, _, status in again)
    assert len([ln for ln in creds.read_text().splitlines() if "@" in ln]) == 4


async def test_seed_reset_passwords(
    resources: Resources, client: httpx.AsyncClient, tmp_path: Path
) -> None:
    creds = tmp_path / "demo_users.txt"
    await seed_demo_users(resources, creds)
    rows = await seed_demo_users(resources, creds, reset_passwords=True)
    assert all(status in ("password reset", "created") for _, _, status in rows)
    latest = [ln for ln in creds.read_text().splitlines() if "@" in ln][-4:]
    email, password = latest[0].split()[1], latest[0].split()[2]
    response = await client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
