"""Letter splitting (with a fake LLM), code verification of question text, duplicate merging,
coordinator edits, assignment, and status rules."""

from __future__ import annotations

import itertools
import json
import uuid
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.auth.permissions import Role
from app.errors import AppError
from app.jobs.handlers import make_queue
from app.jobs.runner import JobRunner
from app.letters.service import LetterSplitHandler
from app.letters.splitting import (
    Candidate,
    LetterIndex,
    Page,
    build_sections,
    is_duplicate,
    merge_candidates,
    normalize,
)
from app.llm.client import LLMClient
from app.llm.fake import FakeTransport
from app.resources import Resources
from app.search.embeddings import FakeEmbedder
from app.workflow import check_transition
from tests.conftest import ClientFactory

ROOT = Path(__file__).resolve().parents[2]
LETTERS = ROOT / "data" / "synthetic" / "letters"
KEY = json.loads((ROOT / "eval" / "answer_key" / "letters.json").read_text(encoding="utf-8"))
FDA_KEY = next(x for x in KEY["letters"] if x["regulator"] == "FDA")


# ---- Pure functions ---------------------------------------------------------------------


def test_normalize_joins_hyphenation_and_quotes() -> None:
    assert normalize("risk-\nmanagement  plan “RMP”") == 'riskmanagement plan "RMP"'
    assert normalize("a\n\n  b") == "a b"


def test_sections_respect_budget_and_overlap() -> None:
    pages = [
        Page(n, "\n\n".join(f"Paragraph {n}.{i} " + "word " * 60 for i in range(6)))
        for n in range(1, 6)
    ]
    sections = build_sections(pages, budget=600, overlap=120)
    assert len(sections) > 3
    from app.documents.model import count_tokens

    assert all(count_tokens(s.text) <= 600 + 100 for s in sections)
    for a, b in itertools.pairwise(sections):
        last_para = a.text.splitlines()[-1]
        assert last_para in b.text  # overlap carries the tail of the previous section
    assert sections[0].text.startswith("[Page 1]")


def test_locate_exact_corrected_and_not_found() -> None:
    index = LetterIndex(
        [
            Page(1, "Intro text.\n\n1. Provide the stability data for the tablets."),
            Page(2, "2. Describe the hepatotoxicity monitoring plan in detail."),
        ]
    )
    exact = index.locate("Provide the stability data for the tablets.")
    assert exact.verification == "exact" and exact.page == 1
    corrected = index.locate("Describe the hepatotoxicity monitoring plans in detail.")
    assert corrected.verification == "corrected" and corrected.page == 2
    assert corrected.text == "Describe the hepatotoxicity monitoring plan in detail."
    invented = index.locate("Submit the carcinogenicity study reports.")
    assert invented.verification == "not_found"
    numbered = index.locate("1. Provide the stability data for the tablets.")
    assert numbered.verification == "exact"


def test_duplicates_from_overlapping_sections_are_merged() -> None:
    a = Candidate("Provide the stability data.", 1, "quality", None, 10, "exact", 1.0, 0)
    b = Candidate("Provide the stability data.", 1, "quality", None, 10, "exact", 1.0, 1)
    c = Candidate("Describe the safety.", 2, "safety", None, 50, "exact", 1.0, 1)
    kept, merged = merge_candidates([b, c, a])
    assert merged == 1 and [k.text for k in kept] == [a.text, c.text]
    assert is_duplicate("Provide the data on X", "provide the data on X please")


@pytest.mark.parametrize(
    ("current", "to", "role", "ok"),
    [
        ("new", "assigned", "coordinator", True),
        ("new", "assigned", "expert", False),
        ("new", "approved", "approver", False),
        ("assigned", "drafting", "expert", True),
        ("in_review", "pending_approval", "expert", True),
        ("pending_approval", "approved", "approver", True),
        ("pending_approval", "approved", "admin", False),
        ("pending_approval", "approved", "expert", False),
        ("approved", "in_review", "approver", False),
    ],
)
def test_transition_rules(current: str, to: str, role: str, ok: bool) -> None:
    if ok:
        check_transition(current, to, role, None)
    else:
        with pytest.raises(AppError):
            check_transition(current, to, role, None)


def test_rejection_needs_a_reason() -> None:
    with pytest.raises(AppError, match="reason"):
        check_transition("pending_approval", "in_review", "approver", "  ")
    check_transition("pending_approval", "in_review", "approver", "Numbers do not match")


# ---- Splitting job end to end with a fake LLM --------------------------------------------


def fake_split_answer(request: dict[str, Any]) -> dict[str, Any]:
    """Answer like a decent model would, with one typo, one invented question, and the
    numbering left on one question."""
    questions = []
    for i, q in enumerate(FDA_KEY["questions"]):
        text = q["text"]
        if i == 1:
            text = text.replace("monitoring", "monitorng")  # small copying error
        if i == 2:
            text = f"3. {text}"
        questions.append({"text": text, "page": 1, "topic": q["topic"], "deadline": q["deadline"]})
    questions.append(
        {
            "text": "Provide the pediatric investigation plan for Japan.",
            "page": 1,
            "topic": "administrative",
            "deadline": None,
        }
    )
    return {"questions": questions, "response_due_date": "2026-12-15"}


@pytest.fixture
async def coordinator(client_for: ClientFactory) -> tuple[httpx.AsyncClient, str, str]:
    c, csrf, _ = await client_for(Role.COORDINATOR)
    product = await c.post(
        "/api/products", json={"name": f"P {uuid.uuid4().hex[:6]}"}, headers={"x-csrf-token": csrf}
    )
    return c, csrf, product.json()["product"]["id"]


async def run_split_jobs(resources: Resources, transport: FakeTransport) -> None:
    handler = LetterSplitHandler(
        client_factory=lambda res: LLMClient(res.db, res.settings, transport)
    )
    runner = JobRunner(
        resources,
        make_queue(resources),
        {"letter.split": handler},
        FakeEmbedder(),
        "test-runner",
        heartbeat_seconds=5,
    )
    while await runner.run_once():
        pass


async def upload_fda_letter(c: httpx.AsyncClient, csrf: str, product_id: str) -> str:
    content = (LETTERS / FDA_KEY["file"]).read_bytes()
    response = await c.post(
        "/api/letters",
        data={
            "product_id": product_id,
            "regulator": "FDA",
            "country": "US",
            "title": FDA_KEY["title"],
            "received_date": "2026-11-02",
        },
        files={"file": (FDA_KEY["file"], content, "application/pdf")},
        headers={"x-csrf-token": csrf},
    )
    assert response.status_code == 201, response.text
    letter_id: str = response.json()["letter"]["id"]
    return letter_id


async def test_split_verifies_text_in_code(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources
) -> None:
    c, csrf, product_id = coordinator
    letter_id = await upload_fda_letter(c, csrf, product_id)
    transport = FakeTransport(default=fake_split_answer)
    await run_split_jobs(resources, transport)

    body = (await c.get(f"/api/letters/{letter_id}")).json()
    letter, questions = body["letter"], body["questions"]
    assert letter["status"] == "split"
    assert letter["deadline"] == "2026-12-15"  # from the letter, as the LLM found it
    stats = letter["split_stats"]
    assert stats["questions"] == len(FDA_KEY["questions"]) + 1
    assert stats["not_found"] == 1 and stats["corrected"] == 1
    by_text = {q["text"]: q for q in questions}
    # The typo was corrected back to the letter's real wording.
    assert FDA_KEY["questions"][1]["text"] in by_text
    assert by_text[FDA_KEY["questions"][1]["text"]]["verification"] == "corrected"
    # The numbering prefix was stripped and matched exactly.
    assert by_text[FDA_KEY["questions"][2]["text"]]["verification"] == "exact"
    # The invented question is flagged, not silently accepted.
    invented = next(q for q in questions if "pediatric" in q["text"])
    assert invented["verification"] == "not_found"
    assert all(q["page"] == 1 for q in questions)
    assert [q["number"] for q in questions] == list(range(1, len(questions) + 1))
    # The model saw the letter only inside a data block.
    user_message = transport.calls[0]["messages"][1]["content"]
    assert '<data name="letter_section">' in user_message
    assert transport.calls[0]["model"].endswith("gpt-oss-20b")


async def test_duplicate_letter_upload_is_refused(
    coordinator: tuple[httpx.AsyncClient, str, str],
) -> None:
    c, csrf, product_id = coordinator
    await upload_fda_letter(c, csrf, product_id)
    content = (LETTERS / FDA_KEY["file"]).read_bytes()
    again = await c.post(
        "/api/letters",
        data={"product_id": product_id, "regulator": "FDA", "country": "US"},
        files={"file": ("copy.pdf", content, "application/pdf")},
        headers={"x-csrf-token": csrf},
    )
    assert again.status_code == 409


async def test_coordinator_edits_merges_splits_and_assigns(
    coordinator: tuple[httpx.AsyncClient, str, str],
    client_for: ClientFactory,
    resources: Resources,
    make_user: Any,
) -> None:
    c, csrf, product_id = coordinator
    letter_id = await upload_fda_letter(c, csrf, product_id)
    await run_split_jobs(resources, FakeTransport(default=fake_split_answer))
    questions = (await c.get(f"/api/letters/{letter_id}")).json()["questions"]
    h = {"x-csrf-token": csrf}

    edited = await c.patch(
        f"/api/questions/{questions[0]['id']}",
        json={"topic": "safety", "reason": "Better topic"},
        headers=h,
    )
    assert edited.status_code == 200 and edited.json()["question"]["topic"] == "safety"

    merged = await c.post(
        "/api/questions/merge",
        json={"question_ids": [questions[5]["id"], questions[6]["id"]], "reason": "Same request"},
        headers=h,
    )
    assert merged.status_code == 201
    merged_q = merged.json()["question"]
    assert questions[5]["text"] in merged_q["text"] and questions[6]["text"] in merged_q["text"]

    target = next(q for q in questions[1:5] if " and " in q["text"])
    half = target["text"].split(" and ", 1)
    split = await c.post(
        f"/api/questions/{target['id']}/split",
        json={"parts": [half[0], "and " + half[1]], "reason": "Two requests"},
        headers=h,
    )
    assert split.status_code == 201, split.text
    assert len(split.json()["questions"]) == 2
    other = next(
        q for q in questions[:5] if q["id"] != target["id"] and q["id"] != questions[0]["id"]
    )
    bad_split = await c.post(
        f"/api/questions/{other['id']}/split",
        json={"parts": ["Invented words", "More invented words"], "reason": "x" * 3},
        headers=h,
    )
    assert bad_split.status_code == 422

    after = (await c.get(f"/api/letters/{letter_id}")).json()["questions"]
    assert len(after) == len(questions) - 2 + 1 - 1 + 2  # merge 2->1, split 1->2

    expert = await make_user(Role.EXPERT)
    assigned = await c.post(
        f"/api/questions/{questions[0]['id']}/assign", json={"assignee_id": expert["id"]}, headers=h
    )
    assert assigned.status_code == 200
    assert assigned.json()["question"]["status"] == "assigned"
    assert assigned.json()["question"]["assignee_name"].startswith("Test expert")

    approver = await make_user(Role.APPROVER)
    wrong = await c.post(
        f"/api/questions/{questions[1]['id']}/assign",
        json={"assignee_id": approver["id"]},
        headers=h,
    )
    assert wrong.status_code == 422

    blocked = await c.post(f"/api/letters/{letter_id}/split", json={"reason": "again"}, headers=h)
    assert blocked.status_code == 409  # questions already edited and assigned

    events = (
        await resources.db["audit_events"]
        .find(
            {
                "action": {
                    "$in": ["question.edit", "question.merge", "question.split", "question.status"]
                }
            }
        )
        .to_list(None)
    )
    assert {e["action"] for e in events} >= {
        "question.edit",
        "question.merge",
        "question.split",
        "question.status",
    }


async def test_other_roles_cannot_edit_or_assign(
    coordinator: tuple[httpx.AsyncClient, str, str],
    client_for: ClientFactory,
    resources: Resources,
) -> None:
    c, csrf, product_id = coordinator
    letter_id = await upload_fda_letter(c, csrf, product_id)
    await run_split_jobs(resources, FakeTransport(default=fake_split_answer))
    qid = (await c.get(f"/api/letters/{letter_id}")).json()["questions"][0]["id"]
    for role in (Role.EXPERT, Role.APPROVER, Role.ADMIN):
        other, other_csrf, _ = await client_for(role)
        h = {"x-csrf-token": other_csrf}
        assert (
            await other.patch(
                f"/api/questions/{qid}", json={"topic": "safety", "reason": "nope"}, headers=h
            )
        ).status_code == 403
        assert (
            await other.post(f"/api/questions/{qid}/assign", json={"assignee_id": "x"}, headers=h)
        ).status_code == 403
        assert (await other.get(f"/api/letters/{letter_id}")).status_code == 200


async def test_split_waits_for_quota_without_failing(
    coordinator: tuple[httpx.AsyncClient, str, str], resources: Resources
) -> None:
    from app.llm.errors import RateLimitedError

    c, csrf, product_id = coordinator
    letter_id = await upload_fda_letter(c, csrf, product_id)
    await resources.db["llm_cache"].delete_many({})  # other tests cached this letter's split
    transport = FakeTransport().script(
        RateLimitedError("Rate limit reached ... requests per day (RPD)", 600.0, daily=True)
    )
    await run_split_jobs(resources, transport)
    body = (await c.get(f"/api/letters/{letter_id}")).json()
    assert body["letter"]["job"]["status"] == "waiting_for_quota"
    assert body["letter"]["job"]["resume_at"]
    await resources.db["llm_usage"].delete_many({"window": "block"})  # clean up for others
