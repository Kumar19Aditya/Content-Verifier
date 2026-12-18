"""Command line tools. Run from `backend/`:

python -m app.cli check             # read-only connection check (MongoDB transactions, Qdrant)
python -m app.cli init              # create this app's indexes and Qdrant collections if missing
python -m app.cli seed-demo-users   # one demo user per role, with generated passwords
python -m app.cli verify-audit      # check the audit hash chain for tampering
python -m app.cli seed-product      # create the fictional product Examplinib
python -m app.cli upload-dossier    # upload data/synthetic/dossier (same checks as the web)
python -m app.cli prefetch-models   # download the local embedding models
python -m app.cli rebuild-qdrant    # rebuild this app's Qdrant collections from MongoDB
python -m app.cli llm-ping          # one real Groq call to each model (uses 2 requests)
python -m app.cli upload-letters    # synthetic letters and the prepared FDA letters
python -m app.cli import-precedents # past approved answers (data/synthetic/past_answers.json)
python -m app.cli scan-facts        # extract facts and find contradictions (uses the quota)
python -m app.cli backup            # back up this app's database and uploads to data/backups/
python -m app.cli restore <folder>  # restore a backup into this app's empty database
python -m app.cli reset-demo        # delete this app's data and seed the demo again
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
from app.config import PROJECT_ROOT, Settings, get_settings
from app.db.checks import check_mongo, check_qdrant
from app.documents.service import upload_document
from app.documents.validation import validate_local_file
from app.errors import AppError
from app.jobs.handlers import make_queue
from app.logging_setup import configure_logging
from app.products import create_product
from app.rebuild import rebuild_qdrant
from app.resources import Resources, initialize_storage, open_resources
from app.search.embeddings import get_embedder
from app.users import create_user, set_password

PRODUCT_NAME = "Examplinib"
PRODUCT_DESCRIPTION = (
    "Fictional oral KRX-7 kinase inhibitor for previously treated KRX-7-mutated NSCLC "
    "(synthetic data only)."
)
DOSSIER_DIR = PROJECT_ROOT / "data" / "synthetic" / "dossier"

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


async def ensure_product(res: Resources) -> str:
    existing = await res.db["products"].find_one({"name": PRODUCT_NAME})
    if existing:
        return str(existing["_id"])
    product = await create_product(
        res, Actor.system("seed-product"), PRODUCT_NAME, PRODUCT_DESCRIPTION
    )
    return str(product["_id"])


async def _seed_product() -> int:
    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        await initialize_storage(res)
        product_id = await ensure_product(res)
    finally:
        await res.close()
    print(f"Product {PRODUCT_NAME}: {product_id}")
    return 0


async def _upload_dossier() -> int:
    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    manifest = json.loads((DOSSIER_DIR / "manifest.json").read_text(encoding="utf-8"))
    actor = Actor.system("upload-dossier")
    try:
        await initialize_storage(res)
        product_id = await ensure_product(res)
        queue = make_queue(res)
        for entry in manifest:
            path = DOSSIER_DIR / entry["file"]
            try:
                validated = validate_local_file(
                    path,
                    settings.upload_dir / "tmp",
                    settings.max_upload_mb * 1024 * 1024,
                    settings.max_docx_uncompressed_mb * 1024 * 1024,
                )
                doc = await upload_document(
                    res,
                    queue,
                    actor,
                    product_id=product_id,
                    title=entry["title"],
                    doc_type=entry["doc_type"],
                    validated=validated,
                )
                print(f"  queued     {entry['file']}  (version {doc['version']})")
            except AppError as exc:
                print(f"  {exc.code:<10} {entry['file']}: {exc.message}")
    finally:
        await res.close()
    print("\nThe worker indexes queued documents; watch progress on the Documents page.")
    return 0


async def _prefetch_models() -> int:
    settings = get_settings().model_copy(update={"embedder": "fastembed"})
    embedder = get_embedder(settings)
    await asyncio.to_thread(embedder.embed_dense, ["warm up"])
    await asyncio.to_thread(embedder.embed_sparse, ["warm up"])
    print(f"Models ready in {settings.model_cache_dir}")
    return 0


async def _llm_ping() -> int:
    from app.llm.client import Task, build_llm_client
    from app.llm.ping import PingOutput
    from app.llm.prompts import load_prompt

    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        await initialize_storage(res)
        client = build_llm_client(res.db, settings)
        prompt = load_prompt("ping", 1)
        for task in (Task.PING, Task.PING_LARGE):
            result = await client.run(
                task,
                prompt,
                PingOutput,
                data={"note": "Connectivity check (no documents)."},
                context={"source": "cli llm-ping"},
            )
            print(
                json.dumps(
                    {
                        "model": result.model,
                        "prompt": result.prompt_id,
                        "cached": result.cached,
                        "prompt_tokens": result.prompt_tokens,
                        "completion_tokens": result.completion_tokens,
                        "latency_ms": result.latency_ms,
                        "output": result.output.model_dump(),
                    },
                    indent=2,
                )
            )
        print(json.dumps(await client.limiter.usage(), indent=2, default=str))
    finally:
        await res.close()
    return 0


LETTER_SOURCES = [
    PROJECT_ROOT / "data" / "synthetic" / "letters",
    PROJECT_ROOT / "data" / "raw" / "fda_crl" / "letters",
]


async def _upload_letters() -> int:
    from app.letters.service import upload_letter

    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    actor = Actor.system("upload-letters")
    try:
        await initialize_storage(res)
        product_id = await ensure_product(res)
        queue = make_queue(res)
        for folder in LETTER_SOURCES:
            manifest_path = folder / "manifest.json"
            if not manifest_path.exists():
                print(f"  (skipped {folder}: no manifest; run the generator or fetch script)")
                continue
            for entry in json.loads(manifest_path.read_text(encoding="utf-8")):
                try:
                    validated = validate_local_file(
                        folder / entry["file"],
                        settings.upload_dir / "tmp",
                        settings.max_upload_mb * 1024 * 1024,
                        settings.max_docx_uncompressed_mb * 1024 * 1024,
                    )
                    await upload_letter(
                        res,
                        queue,
                        actor,
                        product_id=product_id,
                        regulator=entry["regulator"],
                        country=entry["country"],
                        title=entry["title"],
                        received_date=entry.get("received_date"),
                        deadline=entry.get("deadline"),
                        validated=validated,
                    )
                    print(f"  queued     {entry['file']}")
                except AppError as exc:
                    print(f"  {exc.code:<16} {entry['file']}: {exc.message}")
    finally:
        await res.close()
    print("\nThe worker splits queued letters with gpt-oss-20b (uses the Groq quota).")
    return 0


async def _import_precedents() -> int:
    from app.precedents import import_precedents

    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    path = PROJECT_ROOT / "data" / "synthetic" / "past_answers.json"
    try:
        await initialize_storage(res)
        product_id = await ensure_product(res)
        entries = json.loads(path.read_text(encoding="utf-8"))
        inserted, indexed = await import_precedents(
            res, get_embedder(settings), product_id, entries, Actor.system("import-precedents")
        )
    finally:
        await res.close()
    print(f"Past answers: {inserted} new, {indexed} indexed in Qdrant.")
    return 0


async def _scan_facts() -> int:
    from app.conflicts.service import scan_product
    from app.llm.client import build_llm_client
    from app.llm.errors import QuotaExhaustedError

    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        product_id = await ensure_product(res)
        result = await scan_product(res, build_llm_client(res.db, settings), product_id)
    except QuotaExhaustedError as exc:
        print(f"Stopped: {exc}. Run again after {exc.resume_at.isoformat()}; done work is kept.")
        return 3
    finally:
        await res.close()
    print(json.dumps(result, indent=2))
    return 0


async def _backup() -> int:
    from app.maintenance import backup

    settings = get_settings()
    res = open_resources(settings)
    try:
        dest = await backup(res, PROJECT_ROOT / "data" / "backups")
    finally:
        await res.close()
    manifest = json.loads((dest / "manifest.json").read_text(encoding="utf-8"))
    print(f"Backup written to {dest}")
    print(
        f"  {sum(manifest['collections'].values())} documents in "
        f"{len(manifest['collections'])} collections, {len(manifest['files'])} files"
    )
    return 0


def _confirm(prompt: str, expected: str) -> bool:
    return input(f"{prompt}\nType '{expected}' to continue: ").strip() == expected


async def _restore(folder: str) -> int:
    from app.maintenance import restore

    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        result = await restore(res, Path(folder), get_embedder(settings))
    except ValueError as exc:
        print(f"Restore refused: {exc}")
        return 1
    finally:
        await res.close()
    print(json.dumps(result, indent=2))
    return 0 if result["audit_chain_ok"] else 1


async def _reset_demo(with_letters: bool) -> int:
    from app.maintenance import wipe

    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        print(json.dumps(await wipe(res), indent=2))
    finally:
        await res.close()
    for step in (_seed(False), _seed_product(), _upload_dossier(), _import_precedents()):
        code = await step
        if code:
            return code
    if with_letters:
        return await _upload_letters()
    return 0


def _confirm_rebuild() -> bool:
    settings = get_settings()
    answer = input(
        f"This deletes and rebuilds the Qdrant collections "
        f"{settings.qdrant_chunks_collection} and {settings.qdrant_precedents_collection} "
        f"from MongoDB. Type 'rebuild' to continue: "
    )
    return answer.strip() == "rebuild"


async def _rebuild() -> int:
    settings = get_settings()
    res = await _open_checked(settings)
    if res is None:
        return 2
    try:
        result = await rebuild_qdrant(res, get_embedder(settings))
    finally:
        await res.close()
    print(
        f"Rebuilt: {result['documents']} documents, {result['chunks']} chunks, "
        f"{result['precedents']} past answers."
    )
    return 0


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
    sub.add_parser("seed-product", help="Create the fictional product Examplinib")
    sub.add_parser("upload-dossier", help="Upload the synthetic dossier for indexing")
    sub.add_parser("prefetch-models", help="Download the local embedding models")
    sub.add_parser("llm-ping", help="One real Groq call to each model")
    sub.add_parser("upload-letters", help="Upload the synthetic and prepared FDA letters")
    sub.add_parser("import-precedents", help="Import past approved answers")
    sub.add_parser("scan-facts", help="Extract facts and find contradictions")
    sub.add_parser("backup", help="Back up this app's database and uploads")
    restore_parser = sub.add_parser("restore", help="Restore a backup into the empty database")
    restore_parser.add_argument("folder")
    reset = sub.add_parser("reset-demo", help="Delete this app's data and seed the demo")
    reset.add_argument(
        "--with-letters",
        action="store_true",
        help="Also upload the synthetic and FDA letters (splitting uses quota)",
    )
    reset.add_argument("--yes", action="store_true", help="Do not ask for confirmation")
    rebuild = sub.add_parser("rebuild-qdrant", help="Rebuild Qdrant from MongoDB")
    rebuild.add_argument("--yes", action="store_true", help="Do not ask for confirmation")
    args = parser.parse_args(argv)
    configure_logging("WARNING", process="cli")
    if args.command == "check":
        return asyncio.run(_check())
    if args.command == "init":
        return asyncio.run(_init())
    if args.command == "seed-demo-users":
        return asyncio.run(_seed(args.reset_passwords))
    if args.command == "seed-product":
        return asyncio.run(_seed_product())
    if args.command == "upload-dossier":
        return asyncio.run(_upload_dossier())
    if args.command == "prefetch-models":
        return asyncio.run(_prefetch_models())
    if args.command == "backup":
        return asyncio.run(_backup())
    if args.command == "restore":
        settings = get_settings()
        if not _confirm(
            f"Restore {args.folder} into database {settings.mongodb_db}.", settings.mongodb_db
        ):
            print("Cancelled.")
            return 1
        return asyncio.run(_restore(args.folder))
    if args.command == "reset-demo":
        settings = get_settings()
        if not args.yes and not _confirm(
            f"This deletes database {settings.mongodb_db}, every Qdrant collection starting "
            f"with {settings.qdrant_prefix}, and {settings.upload_dir}. Nothing else is "
            "touched. Then the demo is seeded again with new passwords.",
            "RESET",
        ):
            print("Cancelled.")
            return 1
        return asyncio.run(_reset_demo(args.with_letters))
    if args.command == "scan-facts":
        return asyncio.run(_scan_facts())
    if args.command == "import-precedents":
        return asyncio.run(_import_precedents())
    if args.command == "upload-letters":
        return asyncio.run(_upload_letters())
    if args.command == "llm-ping":
        return asyncio.run(_llm_ping())
    if args.command == "rebuild-qdrant":
        if not args.yes and not _confirm_rebuild():
            print("Cancelled.")
            return 1
        return asyncio.run(_rebuild())
    return asyncio.run(_verify_audit())


if __name__ == "__main__":
    sys.exit(main())
