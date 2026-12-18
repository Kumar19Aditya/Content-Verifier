"""Review, approval with signature, approval blocks, rejection, corrections, comments,
version comparison, and DOCX export."""

from __future__ import annotations

import io
from typing import Any

import httpx
import pytest
from bson import ObjectId

from app.audit.chain import utc_now_ms
from app.auth.permissions import Role
from app.llm.fake import FakeTransport
from app.resources import Resources
from tests.conftest import TEST_PASSWORD, ClientFactory, login
from tests.test_drafting import fake_model, run_jobs, setup  # noqa: F401  (fixture)


async def to_pending(setup: dict[str, Any], resources: Resources, *, edit: bool = True) -> str:
    """Generate a draft, save a clean edited version (all claims supported after recheck),
    and submit it for approval. Returns the latest draft id."""
    c, h, qid = setup["expert"], {"x-csrf-token": setup["csrf"]}, setup["question_id"]
    await c.post(f"/api/questions/{qid}/drafts/generate", headers=h)
    await run_jobs(resources, FakeTransport(default=fake_model))
    latest = (await c.get(f"/api/questions/{qid}/drafts")).json()["latest"]
    if edit:
        good = latest["claims"][0]
        body = {
            "answer_status": "answered",
            "missing_information": [],
            "claims": [
                {
                    "text": good["text"],
                    "citations": [
                        {"chunk_id": x["chunk_id"], "quote": x["quote"]} for x in good["citations"]
                    ],
                }
            ],
        }
        latest = (await c.post(f"/api/questions/{qid}/drafts", json=body, headers=h)).json()[
            "draft"
        ]
        await run_jobs(resources, FakeTransport(default=fake_model))
    for to in ("in_review", "pending_approval"):
        r = await c.post(f"/api/questions/{qid}/transition", json={"to": to}, headers=h)
        assert r.status_code == 200, r.text
    draft_id: str = latest["id"]
    return draft_id


@pytest.fixture
async def approver(client_for: ClientFactory) -> tuple[httpx.AsyncClient, str, dict[str, Any]]:
    return await client_for(Role.APPROVER)


async def test_approve_and_sign(
    setup: dict[str, Any],
    resources: Resources,
    approver: tuple[httpx.AsyncClient, str, dict[str, Any]],
) -> None:
    draft_id = await to_pending(setup, resources)
    c, csrf, _ = approver
    qid = setup["question_id"]
    check = (await c.get(f"/api/questions/{qid}/approval")).json()
    assert check["blockers"] == []
    wrong = await c.post(
        f"/api/questions/{qid}/approve",
        json={"draft_id": draft_id, "password": "not-my-password", "meaning": "approval"},
        headers={"x-csrf-token": csrf},
    )
    assert wrong.status_code == 401
    ok = await c.post(
        f"/api/questions/{qid}/approve",
        json={"draft_id": draft_id, "password": TEST_PASSWORD, "meaning": "approval"},
        headers={"x-csrf-token": csrf},
    )
    assert ok.status_code == 200, ok.text
    sig = ok.json()["signature"]
    draft = await resources.db["drafts"].find_one({"_id": ObjectId(draft_id)})
    assert draft is not None and sig["content_hash"] == draft["content_hash"]
    assert sig["signer_name"].startswith("Test approver") and len(sig["signature_hash"]) == 64
    q = await resources.db["questions"].find_one({"_id": ObjectId(qid)})
    assert q is not None and q["status"] == "approved" and q["approved_draft_id"] == draft_id
    events = [
        e["action"]
        async for e in resources.db["audit_events"].find({"entity_id": {"$in": [qid, draft_id]}})
    ]
    assert "signature.create" in events
    precedent = await resources.db["precedents"].find_one({"question_id": qid})
    assert precedent is not None and precedent["source"] == "approved_in_app"


async def test_unsupported_claims_block_approval(
    setup: dict[str, Any],
    resources: Resources,
    approver: tuple[httpx.AsyncClient, str, dict[str, Any]],
) -> None:
    draft_id = await to_pending(setup, resources, edit=False)  # v1 has an invented quote
    c, csrf, _ = approver
    r = await c.post(
        f"/api/questions/{setup['question_id']}/approve",
        json={"draft_id": draft_id, "password": TEST_PASSWORD},
        headers={"x-csrf-token": csrf},
    )
    assert r.status_code == 409
    assert "unsupported" in r.json()["error"]["message"]


async def test_open_serious_conflict_blocks_until_resolved(
    setup: dict[str, Any],
    resources: Resources,
    approver: tuple[httpx.AsyncClient, str, dict[str, Any]],
) -> None:
    draft_id = await to_pending(setup, resources)
    qid = setup["question_id"]
    conflict = {
        "_id": ObjectId(),
        "key": f"k-{qid}",
        "product_id": setup["product_id"],
        "metric": "orr",
        "statement_a": {"value": "42.0%"},
        "statement_b": {"value": "44.0%"},
        "severity": "major",
        "detected_by": "code",
        "reason": "x",
        "status": "open",
        "question_ids": [qid],
        "created_at": utc_now_ms(),
    }
    await resources.db["conflicts"].insert_one(conflict)
    c, csrf, _ = approver
    h = {"x-csrf-token": csrf}
    blocked = await c.post(
        f"/api/questions/{qid}/approve",
        json={"draft_id": draft_id, "password": TEST_PASSWORD},
        headers=h,
    )
    assert blocked.status_code == 409 and "contradiction" in blocked.json()["error"]["message"]
    await c.post(
        f"/api/conflicts/{conflict['_id']}/resolve",
        json={"resolution": "corrected", "reason": "Draft uses the CSR value"},
        headers=h,
    )
    ok = await c.post(
        f"/api/questions/{qid}/approve",
        json={"draft_id": draft_id, "password": TEST_PASSWORD},
        headers=h,
    )
    assert ok.status_code == 200, ok.text


async def test_editor_cannot_approve_own_answer(
    setup: dict[str, Any],
    resources: Resources,
    client_for: ClientFactory,
    app: Any,
) -> None:
    draft_id = await to_pending(setup, resources)
    edited = await resources.db["drafts"].find_one({"_id": ObjectId(draft_id)})
    assert edited is not None
    expert_doc = await resources.db["users"].find_one({"_id": ObjectId(edited["created_by_id"])})
    assert expert_doc is not None
    admin, acsrf, _ = await client_for(Role.ADMIN)
    r = await admin.patch(
        f"/api/users/{expert_doc['_id']}",
        json={"role": "approver", "reason": "Promoted"},
        headers={"x-csrf-token": acsrf},
    )
    assert r.status_code == 200
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as c:
        csrf = await login(c, expert_doc["email"], TEST_PASSWORD)
        r = await c.post(
            f"/api/questions/{setup['question_id']}/approve",
            json={"draft_id": draft_id, "password": TEST_PASSWORD},
            headers={"x-csrf-token": csrf},
        )
    assert r.status_code == 409
    assert "you edited this answer" in r.json()["error"]["message"].lower()


async def test_reject_needs_reason_and_returns_to_review(
    setup: dict[str, Any],
    resources: Resources,
    approver: tuple[httpx.AsyncClient, str, dict[str, Any]],
) -> None:
    await to_pending(setup, resources)
    c, csrf, _ = approver
    qid = setup["question_id"]
    short = await c.post(
        f"/api/questions/{qid}/reject", json={"reason": "no"}, headers={"x-csrf-token": csrf}
    )
    assert short.status_code == 422
    r = await c.post(
        f"/api/questions/{qid}/reject",
        json={"reason": "Cite the CSR table."},
        headers={"x-csrf-token": csrf},
    )
    assert r.status_code == 200 and r.json()["question"]["status"] == "in_review"


async def test_only_latest_version_can_be_approved_and_corrections_reopen(
    setup: dict[str, Any],
    resources: Resources,
    approver: tuple[httpx.AsyncClient, str, dict[str, Any]],
) -> None:
    draft_id = await to_pending(setup, resources)
    qid = setup["question_id"]
    c, csrf, _ = approver
    old = await resources.db["drafts"].find_one({"question_id": qid, "version": 1})
    assert old is not None
    stale = await c.post(
        f"/api/questions/{qid}/approve",
        json={"draft_id": str(old["_id"]), "password": TEST_PASSWORD},
        headers={"x-csrf-token": csrf},
    )
    assert stale.status_code == 409
    await c.post(
        f"/api/questions/{qid}/approve",
        json={"draft_id": draft_id, "password": TEST_PASSWORD},
        headers={"x-csrf-token": csrf},
    )
    signed = await resources.db["drafts"].find_one({"_id": ObjectId(draft_id)})
    e, h = setup["expert"], {"x-csrf-token": setup["csrf"]}
    claim = signed["claims"][0]  # type: ignore[index]
    body = {
        "answer_status": "answered",
        "missing_information": [],
        "claims": [
            {
                "text": claim["text"] + " (corrected)",
                "citations": [
                    {"chunk_id": x["chunk_id"], "quote": x["quote"]} for x in claim["citations"]
                ],
            }
        ],
    }
    r = await e.post(f"/api/questions/{qid}/drafts", json=body, headers=h)
    assert r.status_code == 201, r.text
    q = await resources.db["questions"].find_one({"_id": ObjectId(qid)})
    assert q is not None and q["status"] == "in_review"
    unchanged = await resources.db["drafts"].find_one({"_id": ObjectId(draft_id)})
    assert unchanged is not None and unchanged["content_hash"] == signed["content_hash"]  # type: ignore[index]
    diff = (await e.get(f"/api/drafts/{draft_id}/diff/{r.json()['draft']['id']}")).json()
    assert diff["changes"][0]["op"] == "changed"


async def test_comments(
    setup: dict[str, Any], approver: tuple[httpx.AsyncClient, str, dict[str, Any]]
) -> None:
    c, csrf, _ = approver
    qid = setup["question_id"]
    r = await c.post(
        f"/api/questions/{qid}/comments",
        json={"text": "Please cite Table 2."},
        headers={"x-csrf-token": csrf},
    )
    assert r.status_code == 201
    listed = (await setup["expert"].get(f"/api/questions/{qid}/comments")).json()["comments"]
    assert listed[-1]["text"] == "Please cite Table 2." and listed[-1]["author_role"] == "approver"
    coord = setup["coordinator"]
    denied = await coord.post(
        f"/api/questions/{qid}/comments",
        json={"text": "x"},
        headers={"x-csrf-token": setup["coord_csrf"]},
    )
    assert denied.status_code == 403


async def test_export_docx(
    setup: dict[str, Any],
    resources: Resources,
    approver: tuple[httpx.AsyncClient, str, dict[str, Any]],
) -> None:
    import docx

    letter_id = ObjectId()
    await resources.db["letters"].insert_one(
        {
            "_id": letter_id,
            "product_id": setup["product_id"],
            "regulator": "FDA",
            "country": "US",
            "title": "Test letter",
            "status": "split",
            "deadline": "2027-01-01",
        }
    )
    await resources.db["questions"].update_one(
        {"_id": ObjectId(setup["question_id"])}, {"$set": {"letter_id": str(letter_id)}}
    )
    draft_id = await to_pending(setup, resources)
    c, csrf, _ = approver
    await c.post(
        f"/api/questions/{setup['question_id']}/approve",
        json={"draft_id": draft_id, "password": TEST_PASSWORD},
        headers={"x-csrf-token": csrf},
    )
    r = await c.get(f"/api/letters/{letter_id}/export.docx")
    assert r.status_code == 200
    text = "\n".join(p.text for p in docx.Document(io.BytesIO(r.content)).paragraphs)
    assert "Response to FDA: Test letter" in text
    assert "Signed by Test approver" in text and "SHA-256" in text
    assert "Sources" in text and "[1] Safety Summary (version 1, page 1)" in text
    assert "never sends anything to a regulator" in text
    coord_export = await setup["coordinator"].get(f"/api/letters/{letter_id}/export.docx")
    assert coord_export.status_code == 200
    expert_export = await setup["expert"].get(f"/api/letters/{letter_id}/export.docx")
    assert expert_export.status_code == 403
