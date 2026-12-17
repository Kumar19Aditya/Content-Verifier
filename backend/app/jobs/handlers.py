"""Job type -> handler. The worker runs only the job types listed here."""

from __future__ import annotations

from app.documents.processing import DocumentProcessHandler
from app.documents.service import PROCESS_JOB
from app.jobs.queue import JobQueue
from app.jobs.runner import Handler
from app.letters.service import SPLIT_JOB, LetterSplitHandler
from app.resources import Resources


def build_handlers() -> dict[str, Handler]:
    return {PROCESS_JOB: DocumentProcessHandler(), SPLIT_JOB: LetterSplitHandler()}


def make_queue(res: Resources) -> JobQueue:
    s = res.settings
    return JobQueue(
        res.db,
        lease_seconds=s.job_lease_seconds,
        max_attempts=s.job_max_attempts,
        retry_base_seconds=s.job_retry_base_seconds,
    )
