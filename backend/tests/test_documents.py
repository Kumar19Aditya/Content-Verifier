"""Upload checks, duplicates, versions, and indexing into MongoDB and Qdrant."""

from __future__ import annotations

import io
import uuid
import zipfile
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.auth.permissions import Role
from app.jobs.handlers import build_handlers, make_queue
from app.jobs.runner import JobRunner
from app.resources import Resources
from app.search.embeddings import FakeEmbedder
from app.search.index import count_document_points
from tests.conftest import ClientFactory
from tests.docs_factory import Item, long_items, make_docx, make_pdf, sample_items

PDF = "application/pdf"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


async def process_queue(resources: Resources, max_jobs: int = 50) -> int:
    runner = JobRunner(
        res=resources,
        queue=make_queue(resources),
        handlers=build_handlers(),
        embedder=FakeEmbedder(resources.settings.dense_dim),
        worker_id="test-runner",
        heartbeat_seconds=1,
    )
    done = 0
    while done < max_jobs and await runner.run_once():
        done += 1
    return done


@pytest.fixture
async def coordinator(client_for: ClientFactory) -> tuple[httpx.AsyncClient, str, str]:
    """(client, csrf, product_id) for a signed-in coordinator with a fresh product."""
    c, csrf, _ = await client_for(Role.COORDINATOR)
    response = await c.post(
        "/api/products",
        json={"name": f"Product {uuid.uuid4().hex[:6]}", "description": "test"},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 201, response.text
    return c, csrf, response.json()["product"]["id"]


async def upload(
    c: httpx.AsyncClient,
    csrf: str,
    product_id: str,
    name: str,
    content: bytes,
    mime: str = PDF,
    title: str | None = None,
    doc_type: str = "clinical",
) -> httpx.Response:
    data = {"product_id": product_id, "doc_type": doc_type}
    if title:
        data["title"] = title
    return await c.post(
        "/api/documents",
        data=data,
        files={"file": (name, content, mime)},
        headers={"x-csrf-token": csrf},
    )


def pdf_bytes(tmp_path: Path, marker: str = "alpha", items: list[Item] | None = None) -> bytes:
    path = make_pdf(tmp_path / f"{marker}.pdf", items or sample_items(marker))
    return path.read_bytes()


# ---- Upload checks ----------------------------------------------------------------------


async def test_upload_pdf_queues_processing(
    coordinator: tuple[httpx.AsyncClient, str, str], tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    response = await upload(c, csrf, product_id, "Study Alpha.pdf", pdf_bytes(tmp_path))
    assert response.status_code == 201, response.text
    doc = response.json()["document"]
    assert doc["status"] == "queued"
    assert doc["version"] == 1
    assert doc["title"] == "Study Alpha"
    assert doc["job_id"]


@pytest.mark.parametrize(
    ("name", "content", "mime", "status", "code"),
    [
        ("notes.txt", b"hello", "text/plain", 415, "unsupported_type"),
        ("report.pdf", b"", PDF, 422, "empty_file"),
        ("report.pdf", b"this is plain text pretending to be a pdf", PDF, 422, "invalid_content"),
        ("report.pdf", b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\n", PDF, 422, "invalid_content"),
        ("report.pdf", b"%PDF-1.4 ...", "image/png", 415, "unsupported_type"),
        ("report.docx", b"PK\x03\x04 not really a zip", DOCX, 422, "invalid_content"),
    ],
)
async def test_upload_rejects_bad_files(
    coordinator: tuple[httpx.AsyncClient, str, str],
    name: str,
    content: bytes,
    mime: str,
    status: int,
    code: str,
) -> None:
    c, csrf, product_id = coordinator
    response = await upload(c, csrf, product_id, name, content, mime)
    assert response.status_code == status, response.text
    assert response.json()["error"]["code"] == code


JS_PDF = (
    b"%PDF-1.4\n"
    b"1 0 obj << /Type /Catalog /Pages 2 0 R /OpenAction 4 0 R >> endobj\n"
    b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n"
    b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] >> endobj\n"
    b"4 0 obj << /S /JavaScript /JS (app.alert(1);) >> endobj\n"
    b"trailer << /Root 1 0 R >>\n"
    b"%%EOF\n"
)


async def test_upload_rejects_pdf_with_javascript(
    coordinator: tuple[httpx.AsyncClient, str, str],
) -> None:
    c, csrf, product_id = coordinator
    response = await upload(c, csrf, product_id, "js.pdf", JS_PDF)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "active_content"


def _dossier_file(name: str) -> bytes:
    return (
        Path(__file__).resolve().parents[2] / "data" / "synthetic" / "dossier" / name
    ).read_bytes()


async def test_pdf_with_images_is_not_mistaken_for_active_content(
    coordinator: tuple[httpx.AsyncClient, str, str], tmp_path: Path
) -> None:
    """Regression: compressed image bytes once matched a raw '/JS' byte search."""
    c, csrf, product_id = coordinator
    items = [*sample_items("img"), ("pagebreak",), ("scan", ["SCANNED", "WORKSHEET"])]
    contents = [
        pdf_bytes(tmp_path, "img", items),
        _dossier_file("Certificate_of_Analysis_EXM-B0023.pdf"),
    ]
    for content in contents:
        response = await upload(c, csrf, product_id, "scan.pdf", content)
        assert response.status_code == 201, response.text


async def test_upload_rejects_encrypted_pdf(
    coordinator: tuple[httpx.AsyncClient, str, str], tmp_path: Path
) -> None:
    from reportlab.pdfgen import canvas

    path = tmp_path / "enc.pdf"
    # reportlab has no type hints
    cv = canvas.Canvas(str(path), encrypt="pw")
    cv.drawString(100, 700, "secret")
    cv.save()
    c, csrf, product_id = coordinator
    response = await upload(c, csrf, product_id, "enc.pdf", path.read_bytes())
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "encrypted_file"


def _docx_with(extra: dict[str, bytes], content_types: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types or "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
        for name, data in extra.items():
            zf.writestr(name, data)
    return buf.getvalue()


async def test_upload_rejects_docx_with_macros(
    coordinator: tuple[httpx.AsyncClient, str, str],
) -> None:
    c, csrf, product_id = coordinator
    content = _docx_with({"word/vbaProject.bin": b"macro"})
    response = await upload(c, csrf, product_id, "m.docx", content, DOCX)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "active_content"


async def test_upload_rejects_zip_bomb(coordinator: tuple[httpx.AsyncClient, str, str]) -> None:
    c, csrf, product_id = coordinator
    content = _docx_with({"word/media/big.xml": b"0" * 20_000_000})
    response = await upload(c, csrf, product_id, "bomb.docx", content, DOCX)
    assert response.status_code == 422
    assert "compression" in response.json()["error"]["message"]


async def test_upload_size_limit(app: Any, coordinator: tuple[httpx.AsyncClient, str, str]) -> None:
    c, csrf, product_id = coordinator
    res: Resources = app.state.resources
    original = res.settings
    res.settings = original.model_copy(update={"max_upload_mb": 1})
    try:
        big = b"%PDF-1.4\n" + b"0" * (1024 * 1024 + 10) + b"\n%%EOF"
        response = await upload(c, csrf, product_id, "big.pdf", big)
    finally:
        res.settings = original
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "file_too_large"


async def test_only_coordinators_upload(
    client_for: ClientFactory, coordinator: tuple[httpx.AsyncClient, str, str], tmp_path: Path
) -> None:
    _, _, product_id = coordinator
    for role in (Role.EXPERT, Role.APPROVER, Role.ADMIN):
        c, csrf, _ = await client_for(role)
        response = await upload(c, csrf, product_id, "x.pdf", pdf_bytes(tmp_path))
        assert response.status_code == 403


async def test_unknown_product_is_rejected(
    coordinator: tuple[httpx.AsyncClient, str, str], tmp_path: Path
) -> None:
    c, csrf, _ = coordinator
    response = await upload(c, csrf, "000000000000000000000000", "x.pdf", pdf_bytes(tmp_path))
    assert response.status_code == 404


# ---- Duplicates, processing, versions ---------------------------------------------------


async def test_reupload_creates_no_duplicate(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    content = pdf_bytes(tmp_path, "dup")
    first = await upload(c, csrf, product_id, "dup.pdf", content)
    assert first.status_code == 201
    second = await upload(c, csrf, product_id, "renamed copy.pdf", content, title="Other title")
    assert second.status_code == 409
    error = second.json()["error"]
    assert error["code"] == "duplicate_document"
    assert error["details"]["document_id"] == first.json()["document"]["id"]
    assert await resources.db["documents"].count_documents({"product_id": product_id}) == 1
    jobs = await resources.db["jobs"].count_documents({"ref_id": first.json()["document"]["id"]})
    assert jobs == 1


async def test_processing_indexes_chunks_in_mongo_and_qdrant(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    response = await upload(c, csrf, product_id, "alpha.pdf", pdf_bytes(tmp_path))
    doc_id = response.json()["document"]["id"]
    await process_queue(resources)

    detail = (await c.get(f"/api/documents/{doc_id}")).json()["document"]
    assert detail["status"] == "ready", detail
    assert detail["is_current"] is True
    assert detail["page_count"] == 2
    assert detail["job"]["status"] == "succeeded"
    chunks = (await c.get(f"/api/documents/{doc_id}/chunks")).json()["chunks"]
    assert len(chunks) == detail["chunk_count"] >= 2
    assert [ch["position"] for ch in chunks] == list(range(len(chunks)))
    table = next(ch for ch in chunks if ch["kind"] == "table")
    assert "| ORR | 42.0% |" in table["text"]
    assert table["section_path"][-1] == "1. Efficacy"
    safety = next(ch for ch in chunks if "hepatotoxicity" in ch["text"])
    assert safety["page_start"] == 2
    collection = resources.settings.qdrant_chunks_collection
    assert await count_document_points(resources.qdrant, collection, doc_id) == len(chunks)

    events = await resources.db["audit_events"].find({"entity_id": doc_id}).to_list(None)
    assert [e["action"] for e in events] == ["document.upload", "document.processed"]


async def test_reprocessing_does_not_duplicate_chunks_or_points(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    response = await upload(c, csrf, product_id, "re.pdf", pdf_bytes(tmp_path, "re"))
    doc_id = response.json()["document"]["id"]
    await process_queue(resources)
    count = (await c.get(f"/api/documents/{doc_id}")).json()["document"]["chunk_count"]
    again = await c.post(
        f"/api/documents/{doc_id}/reprocess",
        json={"reason": "check idempotency"},
        headers={"x-csrf-token": csrf},
    )
    assert again.status_code == 200, again.text
    await process_queue(resources)
    assert await resources.db["chunks"].count_documents({"document_id": doc_id}) == count
    collection = resources.settings.qdrant_chunks_collection
    assert await count_document_points(resources.qdrant, collection, doc_id) == count


async def test_new_version_becomes_current_only_after_indexing(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    v1 = (
        await upload(
            c, csrf, product_id, "label-v1.pdf", pdf_bytes(tmp_path, "one"), title="Product Label"
        )
    ).json()["document"]
    await process_queue(resources)
    v2 = (
        await upload(
            c,
            csrf,
            product_id,
            "label-v2.pdf",
            pdf_bytes(tmp_path, "two"),
            title="  product   LABEL ",
        )
    ).json()["document"]
    assert v2["version"] == 2
    assert v2["supersedes"] == v1["id"]
    before = (await c.get(f"/api/documents/{v1['id']}")).json()["document"]
    assert before["is_current"] is True  # v2 not indexed yet

    await process_queue(resources)
    old = (await c.get(f"/api/documents/{v1['id']}")).json()
    new = (await c.get(f"/api/documents/{v2['id']}")).json()
    assert old["document"]["is_current"] is False
    assert old["document"]["superseded_by"] == v2["id"]
    assert new["document"]["is_current"] is True
    assert [v["version"] for v in new["versions"]] == [2, 1]

    from qdrant_client import models

    collection = resources.settings.qdrant_chunks_collection
    for doc_id, expected in ((v1["id"], False), (v2["id"], True)):
        points, _ = await resources.qdrant.scroll(
            collection,
            scroll_filter=models.Filter(
                must=[
                    models.FieldCondition(key="document_id", match=models.MatchValue(value=doc_id))
                ]
            ),
            limit=100,
        )
        assert points and all(pt.payload and pt.payload["is_current"] is expected for pt in points)

    current = (
        await c.get("/api/documents", params={"product_id": product_id, "current_only": True})
    ).json()
    assert [d["id"] for d in current["documents"]] == [v2["id"]]


async def test_docx_is_processed_with_estimated_pages(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    content = make_docx(tmp_path / "b.docx", sample_items("docx")).read_bytes()
    doc_id = (await upload(c, csrf, product_id, "b.docx", content, DOCX)).json()["document"]["id"]
    await process_queue(resources)
    detail = (await c.get(f"/api/documents/{doc_id}")).json()["document"]
    assert detail["status"] == "ready"
    assert detail["page_numbers_estimated"] is True


async def test_scanned_pages_are_reported(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    items = [*sample_items("scan"), ("pagebreak",), ("scan", ["SCANNED PAGE"])]
    doc_id = (await upload(c, csrf, product_id, "s.pdf", pdf_bytes(tmp_path, "s", items))).json()[
        "document"
    ]["id"]
    await process_queue(resources)
    detail = (await c.get(f"/api/documents/{doc_id}")).json()["document"]
    assert detail["status"] == "ready"
    assert detail["pages_without_text"] == [3]
    assert any("scanned" in w for w in detail["warnings"])


async def test_unreadable_document_fails_with_reason(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    items = [("scan", ["ONLY IMAGE"]), ("pagebreak",), ("scan", ["ONLY IMAGE 2"])]
    doc_id = (
        await upload(c, csrf, product_id, "img.pdf", pdf_bytes(tmp_path, "img", items))
    ).json()["document"]["id"]
    await process_queue(resources)
    detail = (await c.get(f"/api/documents/{doc_id}")).json()["document"]
    assert detail["status"] == "failed"
    assert "OCR" in detail["error"]
    assert detail["job"]["attempts"] == 1  # permanent errors are not retried
    events = await resources.db["audit_events"].find({"entity_id": doc_id}).to_list(None)
    assert events[-1]["action"] == "document.failed"


async def test_long_document_chunk_sizes(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources, tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    content = pdf_bytes(tmp_path, "long", long_items(sections=4, paragraphs=20))
    doc_id = (await upload(c, csrf, product_id, "long.pdf", content)).json()["document"]["id"]
    await process_queue(resources)
    chunks = (await c.get(f"/api/documents/{doc_id}/chunks")).json()["chunks"]
    assert len(chunks) >= 8
    target = resources.settings.chunk_target_tokens + resources.settings.chunk_overlap_tokens
    assert all(ch["token_count"] <= target for ch in chunks)
    assert {ch["section_path"][-1] for ch in chunks} == {f"Section {i}" for i in range(1, 5)}


async def test_file_download_headers(
    coordinator: tuple[httpx.AsyncClient, str, str], tmp_path: Path
) -> None:
    c, csrf, product_id = coordinator
    content = pdf_bytes(tmp_path, "dl")
    doc_id = (await upload(c, csrf, product_id, "dl.pdf", content)).json()["document"]["id"]
    response = await c.get(f"/api/documents/{doc_id}/file")
    assert response.status_code == 200
    assert response.content == content
    assert response.headers["content-type"] == PDF
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-security-policy"] == "sandbox"
