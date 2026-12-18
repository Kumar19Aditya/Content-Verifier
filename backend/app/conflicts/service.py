"""Contradiction warnings.

1. Facts are extracted by gpt-oss-20b from past approved answers, current dossier passages,
   and drafts, in batches. Code keeps a fact only if its quote appears in the source and
   its value appears in the quote.
2. Code compares facts of the same metric. It settles a conflict itself when unit,
   population and data cutoff are all known and equal on both sides and the values differ.
   It skips pairs whose population or cutoff clearly differ. Everything else that differs
   is a likely conflict that gpt-oss-120b judges.
3. Conflicts are stored with both statements and their sources. Serious ones (critical or
   major) linked to a question block its approval until resolved with a written reason.
"""

from __future__ import annotations

import hashlib
import logging
import re
from typing import Any

from bson import ObjectId
from bson.errors import InvalidId
from pymongo.asynchronous.client_session import AsyncClientSession
from pymongo.errors import DuplicateKeyError

from app.audit.chain import Actor, audited_transaction, record_event, utc_now_ms
from app.conflicts.schemas import FactsOutput, Judgement, default_severity
from app.db.mongo import Document
from app.documents.model import count_tokens
from app.drafting.checks import quote_in
from app.errors import AppError
from app.jobs.queue import Job
from app.jobs.runner import JobContext
from app.letters.splitting import normalize
from app.llm.client import LLMClient, Task, build_llm_client
from app.llm.errors import LLMOutputInvalidError
from app.llm.prompts import load_prompt
from app.resources import Resources

logger = logging.getLogger(__name__)
SCAN_JOB = "facts.scan"
DRAFT_CONFLICTS_JOB = "draft.conflicts"
SYSTEM = Actor.system("worker")
BATCH_TOKENS = 900
SERIOUS = ("critical", "major")
_NUM = re.compile(r"\d+(?:\.\d+)?")
_UNITS = {
    "%": "%",
    "percent": "%",
    "month": "months",
    "months": "months",
    "hour": "hours",
    "hours": "hours",
    "h": "hours",
    "kg": "kg",
}


def value_number(value: str) -> float | None:
    match = _NUM.search(value.replace(",", ""))
    return float(match.group(0)) if match else None


def norm_unit(unit: str | None, value: str) -> str | None:
    if unit:
        return _UNITS.get(unit.strip().lower(), unit.strip().lower())
    text = value.lower()
    for word, unit_name in _UNITS.items():
        if re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", text):
            return unit_name
    return None


def norm_population(population: str | None) -> str | None:
    if not population:
        return None
    text = re.sub(r"\(n\s*=\s*\d+\)", "", population.lower())
    text = text.replace("population", "").replace("intent-to-treat", "itt")
    return " ".join(re.findall(r"[a-z0-9]+", text)) or None


def norm_dose(value: str) -> str:
    text = value.lower()
    dose = " ".join(_NUM.findall(text))
    freq = (
        "twice"
        if "twice" in text or "bid" in text or "two times" in text
        else "once"
        if "once" in text or "daily" in text or "qd" in text
        else ""
    )
    return f"{dose} {freq}".strip()


# ---- Extraction -------------------------------------------------------------------------


async def extract_facts(
    res: Resources, client: LLMClient, sources: list[Document], context: dict[str, Any]
) -> list[Document]:
    """sources: {source_type, source_id, text, product_id, label, regulator?, document_title?}.
    Sends them in batches and returns verified facts."""
    prompt = load_prompt("extract_facts", 1)
    by_id = {s["source_id"]: s for s in sources}
    batches: list[list[Document]] = [[]]
    size = 0
    for source in sources:
        tokens = count_tokens(source["text"]) + 10
        if batches[-1] and size + tokens > BATCH_TOKENS:
            batches.append([])
            size = 0
        batches[-1].append(source)
        size += tokens
    facts: list[Document] = []
    for batch in batches:
        if batch:
            facts += await _extract_batch(client, prompt, batch, by_id, context)
    return facts


async def _extract_batch(
    client: LLMClient,
    prompt: Any,
    batch: list[Document],
    by_id: dict[str, Document],
    context: dict[str, Any],
) -> list[Document]:
    """Extract one batch. If the model's output is invalid (for example it ran out of output
    tokens), split the batch in half and try again; skip a single source that still fails."""
    blocks = "\n\n".join(f"[source_id: {s['source_id']}]\n{s['text']}" for s in batch)
    try:
        result = await client.run(
            Task.EXTRACT_FACTS, prompt, FactsOutput, data={"blocks": blocks}, context=context
        )
    except LLMOutputInvalidError:
        if len(batch) == 1:
            logger.warning("fact_extraction_skipped", extra={"source_id": batch[0]["source_id"]})
            return []
        middle = len(batch) // 2
        return [
            *await _extract_batch(client, prompt, batch[:middle], by_id, context),
            *await _extract_batch(client, prompt, batch[middle:], by_id, context),
        ]
    facts: list[Document] = []
    for fact in result.output.facts:
        found = by_id.get(fact.source_id)
        if found is None:
            continue
        source = found
        # Code checks: the quote is in the source and the value is in the quote.
        if not quote_in(fact.quote, source["text"]):
            continue
        if normalize(fact.value).lower() not in normalize(fact.quote).lower():
            continue
        cutoff = (
            fact.data_cutoff
            if fact.data_cutoff and re.match(r"^\d{4}-\d{2}-\d{2}$", fact.data_cutoff)
            else None
        )
        facts.append(
            {
                "_id": ObjectId(),
                "product_id": source["product_id"],
                "source_type": source["source_type"],
                "source_id": source["source_id"],
                "label": source["label"],
                "regulator": source.get("regulator"),
                "document_id": source.get("document_id"),
                "question_id": source.get("question_id"),
                "metric": fact.metric,
                "value": fact.value,
                "value_num": value_number(fact.value),
                "unit": norm_unit(fact.unit, fact.value),
                "population": fact.population,
                "population_norm": norm_population(fact.population),
                "data_cutoff": cutoff,
                "quote": fact.quote,
                "extracted_at": utc_now_ms(),
                "prompt": result.prompt_id,
            }
        )
    return facts


async def precedent_sources(res: Resources, product_id: str) -> list[Document]:
    out = []
    async for p in res.db["precedents"].find({"product_id": product_id}):
        out.append(
            {
                "source_type": "precedent",
                "source_id": f"precedent:{p['_id']}",
                "text": p["answer"],
                "product_id": product_id,
                "regulator": p["regulator"],
                "label": f"Answer to {p['regulator']} ({p.get('answered_on')})",
            }
        )
    return out


async def chunk_sources(res: Resources, product_id: str) -> list[Document]:
    current = {
        str(d["_id"]): d
        async for d in res.db["documents"].find({"product_id": product_id, "is_current": True})
    }
    out = []
    async for c in (
        res.db["chunks"]
        .find({"document_id": {"$in": list(current)}})
        .sort([("document_id", 1), ("position", 1)])
    ):
        if not _NUM.search(c["text"]):
            continue  # facts are numbers or doses; text-only passages carry none
        doc = current[c["document_id"]]
        out.append(
            {
                "source_type": "chunk",
                "source_id": f"chunk:{c['_id']}",
                "text": c["text"],
                "product_id": product_id,
                "document_id": c["document_id"],
                "label": f"{doc['title']} v{doc['version']}, p. {c['page_start']}",
            }
        )
    return out


# ---- Comparison ---------------------------------------------------------------------------


def comparable(a: Document, b: Document) -> str:
    """'skip' (not comparable), 'equal', 'code' (conflict settled by code), or 'judge'."""
    if a["source_id"] == b["source_id"] or a["metric"] != b["metric"]:
        return "skip"
    if (
        a["source_type"] == "chunk"
        and b["source_type"] == "chunk"
        and a.get("document_id") == b.get("document_id")
    ):
        return "skip"
    if a["metric"] == "dose_regimen":
        if norm_dose(a["value"]) == norm_dose(b["value"]):
            return "equal"
        return "judge"
    if a["value_num"] is None or b["value_num"] is None:
        return "skip"
    if a["unit"] and b["unit"] and a["unit"] != b["unit"]:
        return "skip"
    pa, pb = a.get("population_norm"), b.get("population_norm")
    if pa and pb and pa != pb and pa not in pb and pb not in pa:
        return "skip"
    ca, cb = a.get("data_cutoff"), b.get("data_cutoff")
    if ca and cb and ca != cb:
        return "skip"
    if a["value_num"] == b["value_num"]:
        return "equal"
    known = all([pa, pb, ca, cb]) and a["unit"] == b["unit"]
    return "code" if known else "judge"


def conflict_key(a: Document, b: Document) -> str:
    ids = sorted(
        [
            f"{a['source_id']}|{a['metric']}|{a['value']}",
            f"{b['source_id']}|{b['metric']}|{b['value']}",
        ]
    )
    return hashlib.sha256("||".join(ids).encode()).hexdigest()


def statement(fact: Document) -> Document:
    keys = (
        "source_type",
        "source_id",
        "label",
        "regulator",
        "document_id",
        "question_id",
        "value",
        "unit",
        "population",
        "data_cutoff",
        "quote",
    )
    return {k: fact.get(k) for k in keys}


async def judge(client: LLMClient, a: Document, b: Document) -> Judgement:
    from app.conflicts.schemas import METRIC_LABELS

    result = await client.run(
        Task.JUDGE_CONFLICT,
        load_prompt("judge_conflict", 1),
        Judgement,
        values={
            "metric": str(METRIC_LABELS.get(a["metric"], a["metric"])),
            "source_a": a["label"],
            "source_b": b["label"],
        },
        data={
            "statement_a": f"{a['quote']} (population: {a.get('population')}, data cutoff: "
            f"{a.get('data_cutoff')})",
            "statement_b": f"{b['quote']} (population: {b.get('population')}, data cutoff: "
            f"{b.get('data_cutoff')})",
        },
        context={"metric": a["metric"]},
    )
    return result.output


async def compare_and_store(
    res: Resources,
    client: LLMClient,
    new_facts: list[Document],
    pool: list[Document],
) -> list[Document]:
    """Compare each new fact with the pool (and with each other); store new conflicts."""
    created: list[Document] = []
    seen: set[str] = set()
    candidates = [*pool, *new_facts]
    for a in new_facts:
        for b in candidates:
            if a is b:
                continue
            verdict = comparable(a, b)
            if verdict in ("skip", "equal"):
                continue
            key = conflict_key(a, b)
            if key in seen or await res.db["conflicts"].find_one({"key": key}):
                continue
            seen.add(key)
            if verdict == "code":
                detected_by, severity = "code", default_severity(a["metric"])
                reason = (
                    f"Same metric, unit, population and data cutoff, but different values: "
                    f"{a['value']} vs {b['value']}."
                )
            else:
                judgement = await judge(client, a, b)
                if not judgement.conflict:
                    continue
                detected_by, severity, reason = "llm", judgement.severity, judgement.reason
            question_ids = sorted({f["question_id"] for f in (a, b) if f.get("question_id")})
            conflict = {
                "_id": ObjectId(),
                "key": key,
                "product_id": a["product_id"],
                "metric": a["metric"],
                "statement_a": statement(a),
                "statement_b": statement(b),
                "severity": severity,
                "detected_by": detected_by,
                "reason": reason,
                "status": "open",
                "resolution": None,
                "resolution_reason": None,
                "resolved_by": None,
                "question_ids": question_ids,
                "created_at": utc_now_ms(),
            }

            async def work(session: AsyncClientSession, c: Document = conflict) -> None:
                await res.db["conflicts"].insert_one(c, session=session)
                await record_event(
                    res.db,
                    session,
                    actor=SYSTEM,
                    action="conflict.detected",
                    entity_type="conflict",
                    entity_id=str(c["_id"]),
                    new={
                        "metric": c["metric"],
                        "severity": c["severity"],
                        "detected_by": c["detected_by"],
                        "values": [c["statement_a"]["value"], c["statement_b"]["value"]],
                    },
                )

            try:
                await audited_transaction(res.mongo, work)
            except DuplicateKeyError:
                continue
            created.append(conflict)
    return created


async def scan_product(
    res: Resources, client: LLMClient, product_id: str, progress: Any = None
) -> dict[str, Any]:
    """Extract facts from past answers and current passages not yet scanned, then compare."""
    sources = [*await precedent_sources(res, product_id), *await chunk_sources(res, product_id)]
    done = {
        f["source_id"]
        async for f in res.db["facts"].find(
            {"product_id": product_id, "source_type": {"$in": ["precedent", "chunk"]}},
            {"source_id": 1},
        )
    }
    scanned = {
        s["source_id"]
        async for s in res.db["fact_scans"].find({"product_id": product_id}, {"source_id": 1})
    }
    todo = [s for s in sources if s["source_id"] not in done and s["source_id"] not in scanned]
    if progress:
        await progress("extracting", 0, len(todo))
    new_facts = await extract_facts(res, client, todo, {"product_id": product_id})
    if new_facts:
        await res.db["facts"].insert_many(new_facts)
    if todo:
        await res.db["fact_scans"].insert_many(
            [
                {"product_id": product_id, "source_id": s["source_id"], "at": utc_now_ms()}
                for s in todo
            ]
        )
    pool = (
        await res.db["facts"]
        .find(
            {
                "product_id": product_id,
                "source_type": {"$in": ["precedent", "chunk"]},
                "_id": {"$nin": [f["_id"] for f in new_facts]},
            }
        )
        .to_list(None)
    )
    if progress:
        await progress("comparing", 0, len(new_facts))
    created = await compare_and_store(res, client, new_facts, pool)
    return {"sources_scanned": len(todo), "facts": len(new_facts), "conflicts": len(created)}


async def check_draft(res: Resources, client: LLMClient, draft_id: str) -> dict[str, Any]:
    draft = await res.db["drafts"].find_one({"_id": ObjectId(draft_id)})
    if draft is None or draft["answer_status"] != "answered" or not draft["claims"]:
        return {"facts": 0, "conflicts": 0}
    text = " ".join(c["text"] for c in draft["claims"])
    question = await res.db["questions"].find_one({"_id": ObjectId(draft["question_id"])})
    regulator = question["regulator"] if question else "?"
    source = {
        "source_type": "draft",
        "source_id": f"draft:{draft_id}",
        "text": text,
        "product_id": draft["product_id"],
        "question_id": draft["question_id"],
        "regulator": regulator,
        "label": f"Draft v{draft['version']} for {regulator} question",
    }
    facts = await extract_facts(res, client, [source], {"draft_id": draft_id})
    if facts:
        await res.db["facts"].insert_many(facts)
    pool = (
        await res.db["facts"]
        .find({"product_id": draft["product_id"], "source_type": {"$in": ["precedent", "chunk"]}})
        .to_list(None)
    )
    created = await compare_and_store(res, client, facts, pool)
    return {"facts": len(facts), "conflicts": len(created)}


# ---- People resolve conflicts ----------------------------------------------------------


def parse_conflict_id(conflict_id: str) -> ObjectId:
    try:
        return ObjectId(conflict_id)
    except (InvalidId, TypeError) as exc:
        raise AppError(404, "not_found", "Conflict not found.") from exc


async def resolve_conflict(
    res: Resources, actor: Actor, conflict_id: str, resolution: str, reason: str
) -> Document:
    oid = parse_conflict_id(conflict_id)

    async def work(session: AsyncClientSession) -> Document:
        conflict = await res.db["conflicts"].find_one({"_id": oid}, session=session)
        if conflict is None:
            raise AppError(404, "not_found", "Conflict not found.")
        if conflict["status"] != "open":
            raise AppError(409, "already_resolved", "This conflict is already resolved.")
        update = {
            "status": "resolved",
            "resolution": resolution,
            "resolution_reason": reason,
            "resolved_by": actor.email,
            "resolved_at": utc_now_ms(),
        }
        await res.db["conflicts"].update_one({"_id": oid}, {"$set": update}, session=session)
        await record_event(
            res.db,
            session,
            actor=actor,
            action="conflict.resolve",
            entity_type="conflict",
            entity_id=conflict_id,
            old={"status": "open"},
            new={"status": "resolved", "resolution": resolution},
            reason=reason,
        )
        return {**conflict, **update}

    return await audited_transaction(res.mongo, work)


async def blocking_conflicts(
    res: Resources, question_id: str, session: AsyncClientSession | None = None
) -> list[Document]:
    return (
        await res.db["conflicts"]
        .find(
            {"question_ids": question_id, "status": "open", "severity": {"$in": list(SERIOUS)}},
            session=session,
        )
        .to_list(None)
    )


def conflict_public(c: Document) -> dict[str, Any]:
    keys = (
        "product_id",
        "metric",
        "statement_a",
        "statement_b",
        "severity",
        "detected_by",
        "reason",
        "status",
        "resolution",
        "resolution_reason",
        "resolved_by",
        "question_ids",
        "created_at",
        "resolved_at",
    )
    return {"id": str(c["_id"]), **{k: c.get(k) for k in keys}}


# ---- Jobs -----------------------------------------------------------------------------


class _Base:
    def __init__(self, client_factory: Any = None) -> None:
        self.client_factory = client_factory

    def client(self, res: Resources) -> LLMClient:
        if self.client_factory is not None:
            made: LLMClient = self.client_factory(res)
            return made
        return build_llm_client(res.db, res.settings)

    async def on_failed(self, res: Resources, job: Job, error: str) -> None:
        return None


class ScanHandler(_Base):
    async def run(self, ctx: JobContext) -> dict[str, Any]:
        return await scan_product(
            ctx.res, self.client(ctx.res), ctx.job.payload["product_id"], ctx.progress
        )


class DraftConflictsHandler(_Base):
    async def run(self, ctx: JobContext) -> dict[str, Any]:
        return await check_draft(ctx.res, self.client(ctx.res), ctx.job.payload["draft_id"])
