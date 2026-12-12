"""In-process ingestion jobs with progress (M1, single API process).

Extraction with an LLM takes minutes for a long document, so uploads run in a background thread and the UI
polls the job. Durable, multi-process jobs move to the Procrastinate worker in a later milestone.
"""

import threading
import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field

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
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class JobRegistry:
    def __init__(self) -> None:
        self._jobs: dict[uuid.UUID, Job] = {}
        self._lock = threading.Lock()

    def create(self, filename: str, uses_llm: bool = False, llm_label: str = "") -> Job:
        job = Job(filename=filename, uses_llm=uses_llm, llm_label=llm_label)
        with self._lock:
            self._jobs[job.id] = job
        return job

    def update(self, job_id: uuid.UUID, **fields: object) -> None:
        with self._lock:
            job = self._jobs[job_id]
            self._jobs[job_id] = job.model_copy(update=fields)

    def get(self, job_id: uuid.UUID) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def recent(self, limit: int = 20) -> list[Job]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created_at, reverse=True)[:limit]


jobs = JobRegistry()
