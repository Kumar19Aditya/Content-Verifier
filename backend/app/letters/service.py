"""Letters and their questions: upload, splitting job, and coordinator edits (edit, merge,
split, assign). Every change is audited in the same transaction."""

from __future__ import annotations

import asyncio
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import DuplicateKeyError

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.auth.permissions import Role
from app.db.mongo import Document
from app.documents.processing import extract
from app.documents.validation import ValidatedFile, store_file
from app.errors import AppError
from app.jobs.queue import Job, JobQueue, public_job
from app.jobs.runner import JobContext, PermanentJobError
from app.letters.splitting import (
    Candidate,
    LetterIndex,
    Page,
    SplitOutput,
    build_sections,
    clean_date,
    merge_candidates,
    normalize,
)
from app.letters.topics import TOPICS
from app.llm.client import LLMClient, Task, build_llm_client
from app.llm.prompts import load_prompt
from app.products import get_product
from app.resources import Resources
from app.workflow import ARCHIVED, parse_question_id, transition_in_session

SPLIT_JOB = "letter.split"
WORKER = Actor.system("worker")
EDITABLE_STATUSES = ("new", "assigned")


def parse_letter_id(letter_id: str) -> ObjectId:
    try:
        return ObjectId(letter_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Letter not found.") from exc


def letter_public(doc: Document, job: Document | None = None) -> dict[str, Any]:
    keys = (
        "product_id",
        "regulator",
        "country",
        "title",
        "received_date",
        "deadline",
        "status",
        "error",
        "filename",
        "file_kind",
        "size",
        "page_count",
        "question_count",
        "split_stats",
        "uploaded_by",
        "uploaded_at",
        "split_at",
        "job_id",
    )
    out = {"id": str(doc["_id"]), **{k: doc.get(k) for k in keys}}
    if job is not None:
        out["job"] = public_job(job)
    return out


def question_public(q: Document) -> dict[str, Any]:
    keys = (
        "letter_id",
        "product_id",
        "regulator",
        "country",
        "number",
        "position",
        "text",
        "page",
        "topic",
        "deadline",
        "status",
        "assignee_id",
        "assignee_name",
        "verification",
        "similarity",
        "source",
        "created_at",
        "updated_at",
        "merged_into",
        "split_into",
        "latest_draft_id",
        "latest_draft_version",
        "approved_draft_id",
        "approved_version",
        "approved_by",
        "last_rejection",
    )
    return {"id": str(q["_id"]), **{k: q.get(k) for k in keys}}


async def upload_letter(
    res: Resources,
    queue: JobQueue,
    actor: Actor,
    *,
    product_id: str,
    regulator: str,
    country: str,
    title: str,
    received_date: str | None,
    deadline: str | None,
    validated: ValidatedFile,
) -> Document:
    await get_product(res, product_id)
    existing = await res.db["letters"].find_one(
        {"product_id": product_id, "file_hash": validated.sha256}
    )
    if existing is not None:
        validated.temp_path.unlink(missing_ok=True)
        raise AppError(
            409,
            "duplicate_letter",
            f"This letter was already uploaded as '{existing['title']}'.",
            {"letter_id": str(existing["_id"])},
        )
    stored = store_file(validated, res.settings.upload_dir)
    letter: Document = {
        "_id": ObjectId(),
        "product_id": product_id,
        "regulator": regulator.strip()[:80],
        "country": country.strip()[:40],
        "title": (title.strip() or validated.original_name)[:300],
        "received_date": clean_date(received_date),
        "deadline": clean_date(deadline),
        "status": "queued",
        "error": None,
        "filename": validated.original_name,
        "file_kind": validated.kind,
        "mime": validated.mime,
        "size": validated.size,
        "file_hash": validated.sha256,
        "storage_name": stored.name,
        "pages": [],
        "page_count": None,
        "question_count": 0,
        "split_stats": None,
        "uploaded_by": actor.email,
        "uploaded_at": utc_now_ms(),
        "split_at": None,
    }

    async def work(session: AsyncClientSession) -> Document:
        letter["job_id"] = await queue.enqueue(
            SPLIT_JOB,
            {"letter_id": str(letter["_id"])},
            ref_type="letter",
            ref_id=str(letter["_id"]),
            session=session,
        )
        await res.db["letters"].insert_one(letter, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="letter.upload",
            entity_type="letter",
            entity_id=str(letter["_id"]),
            new={
                k: letter[k]
                for k in (
                    "product_id",
                    "regulator",
                    "country",
                    "title",
                    "received_date",
                    "deadline",
                    "file_hash",
                )
            },
        )
        return letter

    try:
        return await audited_transaction(res.mongo, work)
    except DuplicateKeyError as exc:
        raise AppError(409, "duplicate_letter", "This letter was already uploaded.") from exc


async def resplit_letter(
    res: Resources, queue: JobQueue, actor: Actor, letter_id: str, reason: str
) -> Document:
    oid = parse_letter_id(letter_id)
    if await queue.active_for("letter", letter_id):
        raise AppError(409, "already_processing", "This letter is already being split.")
    progressed = await res.db["questions"].count_documents(
        {
            "letter_id": letter_id,
            "$or": [{"status": {"$nin": ["new", *ARCHIVED]}}, {"source": {"$ne": "llm"}}],
        }
    )
    if progressed:
        raise AppError(
            409,
            "questions_in_use",
            "Questions of this letter were already edited "
            "or assigned, so it cannot be split again.",
        )

    async def work(session: AsyncClientSession) -> Document:
        letter = await res.db["letters"].find_one({"_id": oid}, session=session)
        if letter is None:
            raise AppError(404, "not_found", "Letter not found.")
        job_id = await queue.enqueue(
            SPLIT_JOB,
            {"letter_id": letter_id},
            ref_type="letter",
            ref_id=letter_id,
            session=session,
        )
        await res.db["letters"].update_one(
            {"_id": oid},
            {"$set": {"status": "queued", "error": None, "job_id": job_id}},
            session=session,
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="letter.resplit",
            entity_type="letter",
            entity_id=letter_id,
            old={"status": letter["status"]},
            new={"status": "queued"},
            reason=reason,
        )
        return {**letter, "status": "queued", "job_id": job_id}

    return await audited_transaction(res.mongo, work)


async def split_letter(
    res: Resources, letter: Document, client: LLMClient, progress: Any = None
) -> dict[str, Any]:
    """Extract pages, split into sections, ask the LLM, verify in code, merge, store."""
    letter_id = str(letter["_id"])
    path = res.settings.upload_dir / letter["storage_name"]
    try:
        extraction = await asyncio.to_thread(extract, path, letter["file_kind"])
    except Exception as exc:
        raise PermanentJobError(f"The letter cannot be read: {exc}") from exc
    by_page: dict[int, list[str]] = {}
    for block in extraction.blocks:
        by_page.setdefault(block.page, []).append(block.text)
    pages = [Page(n, "\n\n".join(by_page.get(n, []))) for n in range(1, extraction.page_count + 1)]
    index = LetterIndex(pages)
    sections = build_sections(pages)
    prompt = load_prompt("split_letter", 1)
    candidates: list[Candidate] = []
    due_dates: list[str] = []
    for section in sections:
        if progress is not None:
            await progress("splitting", section.index, len(sections))
        result = await client.run(
            Task.SPLIT_LETTER,
            prompt,
            SplitOutput,
            values={
                "regulator": letter["regulator"],
                "country": letter["country"],
                "section": str(section.index + 1),
                "sections": str(len(sections)),
                "topics": ", ".join(TOPICS),
            },
            data={"letter_section": section.text},
            context={"letter_id": letter_id, "section": section.index},
        )
        if result.output.response_due_date:
            due = clean_date(result.output.response_due_date)
            if due:
                due_dates.append(due)
        for q in result.output.questions:
            located = index.locate(q.text)
            candidates.append(
                Candidate(
                    text=located.text,
                    page=located.page,
                    topic=q.topic,
                    deadline=clean_date(q.deadline),
                    offset=located.offset,
                    verification=located.verification,
                    similarity=located.similarity,
                    section=section.index,
                )
            )
    kept, merged = merge_candidates(candidates)
    now = utc_now_ms()
    questions = [
        {
            "_id": ObjectId(),
            "letter_id": letter_id,
            "product_id": letter["product_id"],
            "regulator": letter["regulator"],
            "country": letter["country"],
            "number": i + 1,
            "position": i,
            "text": c.text,
            "page": c.page,
            "topic": c.topic,
            "deadline": c.deadline
            or letter.get("deadline")
            or (due_dates[0] if due_dates else None),
            "status": "new",
            "assignee_id": None,
            "assignee_name": None,
            "verification": c.verification,
            "similarity": c.similarity,
            "source": "llm",
            "created_at": now,
            "updated_at": now,
        }
        for i, c in enumerate(kept)
    ]
    stats = {
        "sections": len(sections),
        "llm_questions": len(candidates),
        "duplicates_merged": merged,
        "questions": len(questions),
        "exact": sum(q["verification"] == "exact" for q in questions),
        "corrected": sum(q["verification"] == "corrected" for q in questions),
        "not_found": sum(q["verification"] == "not_found" for q in questions),
    }

    async def work(session: AsyncClientSession) -> None:
        await res.db["questions"].delete_many(
            {"letter_id": letter_id, "source": "llm", "status": "new"}, session=session
        )
        if questions:
            await res.db["questions"].insert_many(questions, session=session)
        update = {
            "status": "split",
            "error": None,
            "pages": [p.__dict__ for p in pages],
            "page_count": extraction.page_count,
            "question_count": len(questions),
            "split_stats": stats,
            "split_at": now,
        }
        if not letter.get("deadline") and due_dates:
            update["deadline"] = due_dates[0]
        await res.db["letters"].update_one(
            {"_id": letter["_id"]}, {"$set": update}, session=session
        )
        await record_event(
            res.db,
            session,
            actor=WORKER,
            action="letter.split",
            entity_type="letter",
            entity_id=letter_id,
            old={"status": letter["status"]},
            new={"status": "split", **stats},
        )

    await audited_transaction(res.mongo, work)
    return stats


class LetterSplitHandler:
    def __init__(self, client_factory: Any = None) -> None:
        self.client_factory = client_factory

    def _client(self, res: Resources) -> LLMClient:
        if self.client_factory is not None:
            client: LLMClient = self.client_factory(res)
            return client
        return build_llm_client(res.db, res.settings)

    async def run(self, ctx: JobContext) -> dict[str, Any]:
        letter = await ctx.res.db["letters"].find_one(
            {"_id": ObjectId(ctx.job.payload["letter_id"])}
        )
        if letter is None:
            raise PermanentJobError("The letter no longer exists.")
        await ctx.res.db["letters"].update_one(
            {"_id": letter["_id"]}, {"$set": {"status": "splitting", "error": None}}
        )
        return await split_letter(ctx.res, letter, self._client(ctx.res), ctx.progress)

    async def on_failed(self, res: Resources, job: Job, error: str) -> None:
        letter_id = job.payload.get("letter_id")
        if not letter_id:
            return

        async def work(session: AsyncClientSession) -> None:
            await res.db["letters"].update_one(
                {"_id": ObjectId(letter_id)},
                {"$set": {"status": "failed", "error": error}},
                session=session,
            )
            await record_event(
                res.db,
                session,
                actor=WORKER,
                action="letter.split_failed",
                entity_type="letter",
                entity_id=letter_id,
                new={"status": "failed", "error": error},
            )

        await audited_transaction(res.mongo, work)


# ---- Coordinator edits -------------------------------------------------------------------


async def _load_editable(res: Resources, session: AsyncClientSession, oid: ObjectId) -> Document:
    question = await res.db["questions"].find_one({"_id": oid}, session=session)
    if question is None or question["status"] in ARCHIVED:
        raise AppError(404, "not_found", "Question not found.")
    if question["status"] not in EDITABLE_STATUSES:
        raise AppError(409, "not_editable", "Questions can only be edited before drafting starts.")
    return question


async def _letter_index(
    res: Resources, letter_id: str, session: AsyncClientSession | None = None
) -> LetterIndex:
    letter = await res.db["letters"].find_one({"_id": ObjectId(letter_id)}, session=session)
    pages = [Page(p["number"], p["text"]) for p in (letter or {}).get("pages", [])]
    return LetterIndex(pages or [Page(1, "")])


async def edit_question(
    res: Resources, actor: Actor, question_id: str, changes: dict[str, Any], reason: str
) -> Document:
    oid = parse_question_id(question_id)

    async def work(session: AsyncClientSession) -> Document:
        question = await _load_editable(res, session, oid)
        diff = {k: v for k, v in changes.items() if question.get(k) != v}
        if not diff:
            return question
        if "text" in diff:
            located = (await _letter_index(res, question["letter_id"], session)).locate(
                diff["text"]
            )
            diff["verification"] = "exact" if located.verification == "exact" else "edited"
            diff["similarity"] = located.similarity
        diff["updated_at"] = utc_now_ms()
        await res.db["questions"].update_one({"_id": oid}, {"$set": diff}, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="question.edit",
            entity_type="question",
            entity_id=question_id,
            old={k: question.get(k) for k in diff if k != "updated_at"},
            new={k: v for k, v in diff.items() if k != "updated_at"},
            reason=reason,
        )
        return {**question, **diff}

    return await audited_transaction(res.mongo, work)


async def merge_questions(
    res: Resources, actor: Actor, question_ids: list[str], reason: str
) -> Document:
    if len(set(question_ids)) < 2:
        raise AppError(422, "validation_error", "Select at least two questions to merge.")
    oids = [parse_question_id(q) for q in question_ids]

    async def work(session: AsyncClientSession) -> Document:
        questions = [await _load_editable(res, session, oid) for oid in oids]
        if len({q["letter_id"] for q in questions}) != 1:
            raise AppError(422, "validation_error", "Only questions from one letter can merge.")
        questions.sort(key=lambda q: q["position"])
        first = questions[0]
        now = utc_now_ms()
        merged: Document = {
            **{
                k: first[k]
                for k in ("letter_id", "product_id", "regulator", "country", "topic", "page")
            },
            "_id": ObjectId(),
            "number": first["number"],
            "position": first["position"],
            "text": " ".join(q["text"] for q in questions),
            "deadline": min((q["deadline"] for q in questions if q.get("deadline")), default=None),
            "status": "new",
            "assignee_id": None,
            "assignee_name": None,
            "verification": "edited",
            "similarity": None,
            "source": "merge",
            "merged_from": [str(q["_id"]) for q in questions],
            "created_at": now,
            "updated_at": now,
        }
        await res.db["questions"].insert_one(merged, session=session)
        await res.db["questions"].update_many(
            {"_id": {"$in": [q["_id"] for q in questions]}},
            {"$set": {"status": "merged", "merged_into": str(merged["_id"]), "updated_at": now}},
            session=session,
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="question.merge",
            entity_type="question",
            entity_id=str(merged["_id"]),
            old={"questions": [str(q["_id"]) for q in questions]},
            new={"text": merged["text"]},
            reason=reason,
        )
        return merged

    return await audited_transaction(res.mongo, work)


async def split_question(
    res: Resources, actor: Actor, question_id: str, parts: list[str], reason: str
) -> list[Document]:
    parts = [normalize(p) for p in parts if normalize(p)]
    if len(parts) < 2:
        raise AppError(422, "validation_error", "Give at least two parts.")
    oid = parse_question_id(question_id)

    async def work(session: AsyncClientSession) -> list[Document]:
        question = await _load_editable(res, session, oid)
        original = normalize(question["text"])
        missing = [p for p in parts if p not in original]
        if missing:
            raise AppError(
                422,
                "part_not_in_question",
                "Each part must be copied from the question's text.",
                {"missing": missing},
            )
        now = utc_now_ms()
        created = [
            {
                **{
                    k: question[k]
                    for k in (
                        "letter_id",
                        "product_id",
                        "regulator",
                        "country",
                        "topic",
                        "page",
                        "deadline",
                    )
                },
                "_id": ObjectId(),
                "number": question["number"],
                "position": question["position"] + i / 10,
                "text": part,
                "status": "new",
                "assignee_id": None,
                "assignee_name": None,
                "verification": question.get("verification"),
                "similarity": None,
                "source": "split",
                "split_from": str(question["_id"]),
                "created_at": now,
                "updated_at": now,
            }
            for i, part in enumerate(parts)
        ]
        await res.db["questions"].insert_many(created, session=session)
        await res.db["questions"].update_one(
            {"_id": oid},
            {
                "$set": {
                    "status": "split",
                    "split_into": [str(c["_id"]) for c in created],
                    "updated_at": now,
                }
            },
            session=session,
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="question.split",
            entity_type="question",
            entity_id=question_id,
            old={"text": question["text"]},
            new={"parts": parts},
            reason=reason,
        )
        return created

    return await audited_transaction(res.mongo, work)


async def assign_question(
    res: Resources, actor: Actor, question_id: str, assignee_id: str
) -> Document:
    oid = parse_question_id(question_id)
    try:
        assignee = await res.db["users"].find_one({"_id": ObjectId(assignee_id)})
    except InvalidId as exc:
        raise AppError(404, "not_found", "User not found.") from exc
    if assignee is None or not assignee.get("active") or assignee["role"] != Role.EXPERT.value:
        raise AppError(
            422, "invalid_assignee", "Questions can only be assigned to an active expert."
        )

    async def work(session: AsyncClientSession) -> Document:
        question = await _load_editable(res, session, oid)
        extra = {"assignee_id": str(assignee["_id"]), "assignee_name": assignee["name"]}
        if question["status"] == "new":
            return await transition_in_session(
                res, session, actor, question, "assigned", None, extra
            )
        await res.db["questions"].update_one(
            {"_id": oid}, {"$set": {**extra, "updated_at": utc_now_ms()}}, session=session
        )
        await record_event(
            res.db,
            session,
            actor=actor,
            action="question.reassign",
            entity_type="question",
            entity_id=question_id,
            old={"assignee_id": question.get("assignee_id")},
            new=extra,
        )
        return {**question, **extra}

    return await audited_transaction(res.mongo, work)
