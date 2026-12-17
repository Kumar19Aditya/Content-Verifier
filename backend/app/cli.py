"""Command line tools. Run from `backend/`:

python -m app.cli check             # read-only connection check (MongoDB transactions, Qdrant)
python -m app.cli init              # create this app's indexes and Qdrant collections if missing
python -m app.cli seed-demo-users   # one demo user per role, with generated passwords
python -m app.cli verify-audit      # check the audit hash chain for tampering
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

from app.audit.chain import Actor
from app.audit.verify import verify_chain
from app.auth.passwords import generate_password
from app.auth.permissions import Role
from app.config import Settings, get_settings
from app.db.checks import check_mongo, check_qdrant
from app.logging_setup import configure_logging
from app.resources import Resources, initialize_storage, open_resources
from app.users import create_user, set_password

DEMO_USERS = [
    ("coordinator@example.test", "Casey Coordinator", Role.COORDINATOR),
    ("expert@example.test", "Erin Expert", Role.EXPERT),
    ("approver@example.test", "Avery Approver", Role.APPROVER),
    ("admin@example.test", "Alex Admin", Role.ADMIN),
]


async def _check() -> int:
    settings = get_settings()
    res = open_resources(settings)
    try:
        mongo = await check_mongo(res.mongo, settings.mongodb_db)
        qdrant = await check_qdrant(res.qdrant, res.qdrant_collections)
    finally:
        await res.close()
    print(json.dumps({"mongodb": mongo, "qdrant": qdrant}, indent=2))
    if not mongo["transactions"]:
        print(f"\nSTOP: {mongo.get('error', 'MongoDB transactions unavailable.')}")
        return 2
    if not qdrant["ok"]:
        print(f"\nQdrant not ready: {qdrant.get('error')}")
        return 1
    print("\nOK: MongoDB supports transactions and Qdrant is reachable.")
    return 0


async def _open_checked(settings: Settings) -> Resources | None:
    res = open_resources(settings)
    mongo = await check_mongo(res.mongo, settings.mongodb_db)
    if not mongo["transactions"]:
        print(f"STOP: {mongo.get('error')}")
        await res.close()
        return None
    return res


async def _init() -> int:
    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        statuses = await initialize_storage(res)
    finally:
        await res.close()
    print(json.dumps({"mongodb_db": settings.mongodb_db, "qdrant": statuses}, indent=2))
    return 0


async def seed_demo_users(
    res: Resources, credentials_file: Path, reset_passwords: bool = False
) -> list[tuple[str, str, str]]:
    """Create missing demo users (and optionally reset existing passwords). Returns
    (email, role, status) rows. New passwords are written to `credentials_file` only."""
    actor = Actor.system("seed-demo-users")
    rows: list[tuple[str, str, str]] = []
    credentials: list[str] = []
    for email, name, role in DEMO_USERS:
        existing = await res.db["users"].find_one({"email": email})
        if existing is None:
            password = generate_password()
            await create_user(res, actor, email=email, name=name, role=role, password=password)
            credentials.append(f"{role.value:<12} {email:<28} {password}")
            rows.append((email, role.value, "created"))
        elif reset_passwords:
            password = generate_password()
            await set_password(
                res, actor, str(existing["_id"]), password, "Demo password reset by seed command"
            )
            credentials.append(f"{role.value:<12} {email:<28} {password}")
            rows.append((email, role.value, "password reset"))
        else:
            rows.append((email, role.value, "already exists (password unchanged)"))
    if credentials:
        credentials_file.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
        with credentials_file.open("a", encoding="utf-8") as fh:
            fh.write(f"# Demo users written {stamp}. Local demo only; do not reuse.\n")
            fh.write("\n".join(credentials) + "\n\n")
    return rows


async def _seed(reset_passwords: bool) -> int:
    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        await initialize_storage(res)
        rows = await seed_demo_users(res, settings.demo_credentials_file, reset_passwords)
    finally:
        await res.close()
    for email, role, status in rows:
        print(f"  {role:<12} {email:<28} {status}")
    if any(status != "already exists (password unchanged)" for _, _, status in rows):
        print(f"\nNew passwords were written to {settings.demo_credentials_file}")
        print("(not printed here; the file is ignored by git).")
    return 0


async def _verify_audit() -> int:
    settings = get_settings()
    res = open_resources(settings)
    try:
        result = await verify_chain(res.db)
    finally:
        await res.close()
    print(json.dumps(result.to_dict(), indent=2))
    print(
        "\nOK: audit chain intact." if result.ok else "\nFAILED: the audit chain has been altered."
    )
    return 0 if result.ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("check", help="Read-only connection check")
    sub.add_parser("init", help="Create this app's indexes and Qdrant collections")
    seed = sub.add_parser("seed-demo-users", help="Create one demo user per role")
    seed.add_argument(
        "--reset-passwords", action="store_true", help="Give existing demo users new passwords"
    )
    sub.add_parser("verify-audit", help="Verify the audit hash chain")
    args = parser.parse_args(argv)
    configure_logging("WARNING", process="cli")
    if args.command == "check":
        return asyncio.run(_check())
    if args.command == "init":
        return asyncio.run(_init())
    if args.command == "seed-demo-users":
        return asyncio.run(_seed(args.reset_passwords))
    return asyncio.run(_verify_audit())


if __name__ == "__main__":
    sys.exit(main())
