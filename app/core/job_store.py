"""Thread-safe in-memory job store."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from typing import Optional

from app.models.schemas import JobStatus, Segment


@dataclass
class Job:
    job_id: str
    status: JobStatus = JobStatus.queued
    progress: int = 0
    message: str = "Đang chờ…"
    segments: list[Segment] = field(default_factory=list)
    duration: Optional[float] = None
    wav_path: Optional[str] = None
    error: Optional[str] = None


class JobStore:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def create(self, job_id: str) -> Job:
        job = Job(job_id=job_id)
        with self._lock:
            self._jobs[job_id] = job
        return job

    def get(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.get(job_id)

    def update(self, job_id: str, **kwargs) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for key, value in kwargs.items():
                setattr(job, key, value)

    def delete(self, job_id: str) -> Optional[Job]:
        with self._lock:
            return self._jobs.pop(job_id, None)


# Singleton — shared across the app lifetime
store = JobStore()
