"""In-process ingestion jobs with progress (single API process).

Extraction with an LLM takes minutes for a long document, so uploads run in the background and the UI
polls the job. Jobs run one at a time by default (`max_parallel_jobs`): a local model serves one request
at a time, so parallel jobs only slow each other down. A file already queued or running is refused.
Durable, multi-process jobs move to the Procrastinate worker in a later milestone.
"""

import queue
import threading
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

from skillsgen.core.config import get_settings

JobStatus = Literal["queued", "running", "done", "duplicate", "failed"]
# pipeline stage shown in the UI while running (labels live in the frontend)
JobPhase = Literal["", "extracting", "composing", "reconciling", "saving"]


class Job(BaseModel):
    id: uuid.UUID = Field(default_factory=uuid.uuid4)
    filename: str
    status: JobStatus = "queued"
    done: int = 0
    total: int = 0
    message: str = ""
    phase: JobPhase = ""
    uses_llm: bool = False  # extraction calls a language model (vs a golden YAML)
    llm_label: str = ""  # "Claude" or "Ollama (model)", shown while the job runs
    changeset_id: uuid.UUID | None = None
    content_hash: str = Field(default="", exclude=True)
    queue_position: int = 0  # 1 = next to start; 0 = not waiting
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


ACTIVE: tuple[JobStatus, ...] = ("queued", "running")


class JobAlreadyActiveError(RuntimeError):
    def __init__(self, job: Job) -> None:
        super().__init__(f"{job.filename} è già in elaborazione")
        self.job = job


class JobRegistry:
    def __init__(self, max_parallel: int = 1) -> None:
        self._jobs: dict[uuid.UUID, Job] = {}
        self._lock = threading.Lock()
        self._queue: queue.Queue[tuple[uuid.UUID, Callable[[], None]]] = queue.Queue()
        self._max_parallel = max(1, max_parallel)
        self._workers: list[threading.Thread] = []

    def create(
        self, filename: str, uses_llm: bool = False, llm_label: str = "", content_hash: str = ""
    ) -> Job:
        """Registers a job; refuses a file whose identical content is already queued or running."""
        job = Job(filename=filename, uses_llm=uses_llm, llm_label=llm_label, content_hash=content_hash)
        with self._lock:
            if content_hash:
                for other in self._jobs.values():
                    if other.content_hash == content_hash and other.status in ACTIVE:
                        raise JobAlreadyActiveError(other)
            self._jobs[job.id] = job
        return job

    def submit(self, job_id: uuid.UUID, work: Callable[[], None]) -> None:
        """Runs `work` when a slot is free; the job stays `queued` until then."""
        self._queue.put((job_id, work))
        with self._lock:
            self._workers = [w for w in self._workers if w.is_alive()]
            while len(self._workers) < self._max_parallel:
                worker = threading.Thread(target=self._work, daemon=True, name="ingestion-worker")
                worker.start()
                self._workers.append(worker)

    def _work(self) -> None:
        while True:
            job_id, work = self._queue.get()
            try:
                work()
            except Exception as exc:  # the work reports its own errors; this is a safety net
                self.update(job_id, status="failed", phase="", message=f"{type(exc).__name__}: {exc}")
            finally:
                self._queue.task_done()

    def _with_position(self, job: Job) -> Job:
        """Caller holds the lock."""
        if job.status != "queued":
            return job
        earlier = sum(
            1 for j in self._jobs.values() if j.status == "queued" and j.created_at < job.created_at
        )
        return job.model_copy(update={"queue_position": earlier + 1})

    def update(self, job_id: uuid.UUID, **fields: object) -> None:
        with self._lock:
            job = self._jobs[job_id]
            self._jobs[job_id] = job.model_copy(update=fields)

    def get(self, job_id: uuid.UUID) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return self._with_position(job) if job else None

    def recent(self, limit: int = 20) -> list[Job]:
        with self._lock:
            ordered = sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:limit]
            return [self._with_position(j) for j in ordered]


jobs = JobRegistry(get_settings().max_parallel_jobs)
