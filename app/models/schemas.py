from enum import Enum
from typing import Optional
from pydantic import BaseModel, computed_field


class JobStatus(str, Enum):
    queued = "queued"
    processing = "processing"
    done = "done"
    error = "error"


class Segment(BaseModel):
    start: float
    end: float
    speaker: str = "SPEECH"

    @computed_field
    @property
    def duration(self) -> float:
        return round(self.end - self.start, 3)


class DetectResponse(BaseModel):
    job_id: str


class JobResponse(BaseModel):
    job_id: str
    status: JobStatus
    progress: int = 0
    message: str = ""
    segments: Optional[list[Segment]] = None
    duration: Optional[float] = None
    error: Optional[str] = None
