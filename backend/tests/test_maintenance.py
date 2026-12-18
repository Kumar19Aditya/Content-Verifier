"""Backup, restore into an empty database with a Qdrant rebuild, and wipe of only this
app's data."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.audit.verify import verify_chain
from app.auth.permissions import Role
from app.config import Settings
from app.maintenance import backup, read_manifest, restore, wipe
from app.resources import Resources, open_resources
from app.search.embeddings import FakeEmbedder
from app.search.retrieval import search_chunks
from tests.conftest import TEST_PREFIX, ClientFactory
from tests.docs_factory import make_pdf, sample_items
from tests.test_documents import process_queue, upload


async def test_backup_restore_and_wipe(
    client_for: ClientFactory, resources: Resources, test_settings: Settings, tmp_path: Path
) -> None:
    c, csrf, _ = await client_for(Role.COORDINATOR)
    pid = (
        await c.post(
            "/api/products", json={"name": "Backup Product"}, headers={"x-csrf-token": csrf}
        )
    ).json()["product"]["id"]
    content = make_pdf(tmp_path / "b.pdf", sample_items("restoreme")).read_bytes()
    await upload(c, csrf, pid, "b.pdf", content, title="Backup doc")
    await process_queue(resources)

    folder = await backup(resources, tmp_path / "backups")
    manifest = read_manifest(folder)
    assert manifest["collections"]["chunks"] > 0 and manifest["files"]

    target: Settings = test_settings.model_copy(
        update={
            "mongodb_db": f"{test_settings.mongodb_db}_restored",
            "qdrant_prefix": f"{test_settings.qdrant_prefix}r_",
            "upload_dir": tmp_path / "restored_uploads",
        }
    )
    assert target.mongodb_db.startswith(TEST_PREFIX)
    restored = open_resources(target)
    try:
        result = await restore(restored, folder, FakeEmbedder())
        assert result["audit_chain_ok"] is True
        for name, count in manifest["collections"].items():
            assert await restored.db[name].count_documents({}) == count, name
        assert (target.upload_dir / next(iter(manifest["files"]))).exists()
        assert result["chunks"] > 0
        hits = await search_chunks(
            restored, FakeEmbedder(), "restoreme hepatotoxicity", product_id=pid, limit=3
        )
        assert hits and "restoreme" in hits[0].record["text"]
        assert (await verify_chain(restored.db)).ok

        again: Any = None
        try:
            await restore(restored, folder, FakeEmbedder())
        except ValueError as exc:
            again = exc
        assert again is not None and "not empty" in str(again)

        removed = await wipe(restored)
        assert all(n.startswith(target.qdrant_prefix) for n in removed["qdrant_collections"])
        assert target.mongodb_db not in await restored.mongo.list_database_names()
    finally:
        await restored.close()
    # The original test data is untouched by the wipe of the copy.
    assert await resources.db["chunks"].count_documents({}) > 0
    assert await resources.qdrant.collection_exists(test_settings.qdrant_chunks_collection)
