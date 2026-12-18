"""Backup, restore, and demo reset. They touch only this app's database (`MONGODB_DB`), this
app's Qdrant collections (`QDRANT_PREFIX`), and this app's upload folder."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bson import json_util

from app.audit.verify import verify_chain
from app.rebuild import rebuild_qdrant
from app.resources import Resources
from app.search.embeddings import Embedder

FORMAT = 1


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


async def backup(res: Resources, root: Path) -> Path:
    """Write every collection of this app's database as extended-JSON lines, plus the
    uploaded files. Returns the backup folder."""
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    dest = root / f"{res.settings.mongodb_db}-{stamp}"
    (dest / "collections").mkdir(parents=True)
    counts: dict[str, int] = {}
    for name in sorted(await res.db.list_collection_names()):
        path = dest / "collections" / f"{name}.jsonl"
        n = 0
        with path.open("w", encoding="utf-8") as fh:
            async for doc in res.db[name].find({}):
                fh.write(json_util.dumps(doc, json_options=json_util.CANONICAL_JSON_OPTIONS))
                fh.write("\n")
                n += 1
        counts[name] = n
    files: dict[str, str] = {}
    upload_dir = res.settings.upload_dir
    (dest / "uploads").mkdir()
    async for coll in _file_owners(res):
        for name in coll:
            source = upload_dir / name
            if source.exists() and name not in files:
                shutil.copy2(source, dest / "uploads" / name)
                files[name] = _sha256(source)
    manifest = {
        "format": FORMAT,
        "database": res.settings.mongodb_db,
        "created_at": datetime.now(UTC).isoformat(),
        "collections": counts,
        "files": files,
    }
    (dest / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return dest


async def _file_owners(res: Resources) -> Any:
    for collection in ("documents", "letters"):
        names = [
            d["storage_name"]
            async for d in res.db[collection].find(
                {"storage_name": {"$exists": True}}, {"storage_name": 1}
            )
        ]
        yield names


def read_manifest(src: Path) -> dict[str, Any]:
    manifest: dict[str, Any] = json.loads((src / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("format") != FORMAT:
        raise ValueError(f"Unsupported backup format {manifest.get('format')!r}")
    for name, digest in manifest["files"].items():
        if _sha256(src / "uploads" / name) != digest:
            raise ValueError(f"Backup file {name} is damaged (hash mismatch).")
    return manifest


async def restore(res: Resources, src: Path, embedder: Embedder) -> dict[str, Any]:
    """Restore into this app's (empty) database, copy the files back, verify the audit
    chain, and rebuild Qdrant from MongoDB."""
    manifest = read_manifest(src)
    existing = [
        n
        for n in await res.db.list_collection_names()
        if await res.db[n].estimated_document_count()
    ]
    if existing:
        raise ValueError(
            f"Database {res.settings.mongodb_db} is not empty ({', '.join(sorted(existing))}). "
            "Run reset-demo first, or restore into an empty database."
        )
    for name, expected in manifest["collections"].items():
        docs = []
        path = src / "collections" / f"{name}.jsonl"
        with path.open(encoding="utf-8") as fh:
            docs = [json_util.loads(line) for line in fh if line.strip()]
        if len(docs) != expected:
            raise ValueError(f"{name}: expected {expected} documents, found {len(docs)}.")
        await res.db.drop_collection(name)  # empty; drop to recreate cleanly
        if docs:
            await res.db[name].insert_many(docs)
    res.settings.upload_dir.mkdir(parents=True, exist_ok=True)
    for name in manifest["files"]:
        shutil.copy2(src / "uploads" / name, res.settings.upload_dir / name)
    from app.db.indexes import ensure_indexes

    await ensure_indexes(res.db)
    chain = await verify_chain(res.db)
    rebuilt = await rebuild_qdrant(res, embedder)
    return {
        "collections": manifest["collections"],
        "files": len(manifest["files"]),
        "audit_chain_ok": chain.ok,
        "audit_events": chain.events_checked,
        **rebuilt,
    }


async def wipe(res: Resources) -> dict[str, Any]:
    """Delete this app's database, its prefixed Qdrant collections, and its uploads."""
    prefix = res.settings.qdrant_prefix
    if not prefix or not res.settings.mongodb_db:
        raise ValueError("MONGODB_DB and QDRANT_PREFIX must be set.")
    removed = []
    for collection in (await res.qdrant.get_collections()).collections:
        if collection.name.startswith(prefix):
            await res.qdrant.delete_collection(collection.name)
            removed.append(collection.name)
    await res.mongo.drop_database(res.settings.mongodb_db)
    upload_dir = res.settings.upload_dir
    if upload_dir.exists():
        shutil.rmtree(upload_dir)
    return {"database": res.settings.mongodb_db, "qdrant_collections": removed}
