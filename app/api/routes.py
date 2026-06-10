"""FastAPI routes for VAD API."""

from __future__ import annotations

import os
import tempfile
import threading
import uuid

import numpy as np
import soundfile as sf
from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.responses import Response

from app.core import audio as audio_utils
from app.core import store
from app.core import vad as vad_engine
from app.models.schemas import DetectResponse, JobResponse, JobStatus, Segment

router = APIRouter(prefix="/api")


# ── POST /api/detect ──────────────────────────────────────────────────────────

@router.post("/detect", response_model=DetectResponse, status_code=202)
async def detect(file: UploadFile = File(...)):
    job_id = uuid.uuid4().hex
    store.create(job_id)

    suffix = os.path.splitext(file.filename or "audio.wav")[1] or ".wav"
    tmp_input = tempfile.mktemp(suffix=suffix)
    with open(tmp_input, "wb") as f:
        f.write(await file.read())

    threading.Thread(target=_process, args=(job_id, tmp_input), daemon=True).start()
    return DetectResponse(job_id=job_id)


# ── GET /api/jobs/{job_id} ────────────────────────────────────────────────────

@router.get("/jobs/{job_id}", response_model=JobResponse)
def job_status(job_id: str):
    job = store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return JobResponse(
        job_id=job.job_id,
        status=job.status,
        progress=job.progress,
        message=job.message,
        segments=job.segments if job.status == JobStatus.done else None,
        duration=job.duration,
        error=job.error,
    )


# ── GET /api/audio/{job_id} ───────────────────────────────────────────────────

@router.get("/audio/{job_id}")
def stream_audio(job_id: str, request: Request):
    job = store.get(job_id)
    if job is None or job.status != JobStatus.done:
        raise HTTPException(status_code=404, detail="Audio not ready")

    wav_path = job.wav_path
    if not wav_path or not os.path.exists(wav_path):
        raise HTTPException(status_code=404, detail="WAV file not found")

    file_size = os.path.getsize(wav_path)
    range_header = request.headers.get("range")

    if range_header:
        try:
            _, rng = range_header.split("=", 1)
            r_start_str, r_end_str = rng.split("-", 1)
            r_start = int(r_start_str)
            r_end = int(r_end_str) if r_end_str else file_size - 1
        except (ValueError, IndexError):
            r_start, r_end = 0, file_size - 1

        r_end = min(r_end, file_size - 1)
        length = r_end - r_start + 1

        with open(wav_path, "rb") as f:
            f.seek(r_start)
            data = f.read(length)

        return Response(
            content=data,
            status_code=206,
            media_type="audio/wav",
            headers={
                "Content-Range": f"bytes {r_start}-{r_end}/{file_size}",
                "Accept-Ranges": "bytes",
                "Content-Length": str(length),
            },
        )

    with open(wav_path, "rb") as f:
        data = f.read()

    return Response(
        content=data,
        media_type="audio/wav",
        headers={"Accept-Ranges": "bytes", "Content-Length": str(file_size)},
    )


# ── DELETE /api/jobs/{job_id} ─────────────────────────────────────────────────

@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str):
    job = store.delete(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.wav_path and os.path.exists(job.wav_path):
        try:
            os.unlink(job.wav_path)
        except OSError:
            pass


# ── GET /api/health ───────────────────────────────────────────────────────────

@router.get("/health")
def health():
    return {"status": "ok"}


# ── Background worker ─────────────────────────────────────────────────────────

def _process(job_id: str, input_path: str) -> None:
    def upd(msg: str, pct: int) -> None:
        store.update(job_id, message=msg, progress=pct, status=JobStatus.processing)

    try:
        upd("Đang chuyển đổi audio…", 5)
        tmp_wav = audio_utils.decode_to_wav(input_path)

        upd("Đang load audio…", 15)
        audio, sr = sf.read(tmp_wav, dtype="float32")
        if audio.ndim > 1:
            audio = audio.mean(axis=1)
        duration = len(audio) / sr

        def vad_progress(pct: int) -> None:
            store.update(job_id, progress=20 + int(pct * 0.4), message=f"VAD… {pct}%")

        upd("Đang chạy VAD (Silero)…", 20)
        raw_segs = vad_engine.get_segments(audio, sr, progress_cb=vad_progress)

        upd(f"VAD: {len(raw_segs)} đoạn. Đang xử lý…", 65)
        segments = _build_segments(raw_segs, sr)

        try:
            segments = _diarize(audio, sr, raw_segs, segments, job_id)
        except Exception as exc:
            upd(f"Diarization không khả dụng ({exc}), chỉ dùng VAD", 85)

        try:
            os.unlink(input_path)
        except OSError:
            pass

        store.update(
            job_id,
            status=JobStatus.done,
            progress=100,
            message=f"Xong — {len(segments)} đoạn",
            segments=segments,
            duration=round(duration, 3),
            wav_path=tmp_wav,
        )

    except Exception as exc:
        store.update(
            job_id,
            status=JobStatus.error,
            progress=0,
            message="Lỗi xử lý",
            error=str(exc),
        )
        try:
            os.unlink(input_path)
        except OSError:
            pass


def _build_segments(
    raw_segs: list[tuple[int, int]],
    sr: int,
    speaker: str = "SPEECH",
) -> list[Segment]:
    return [
        Segment(start=round(s / sr, 3), end=round(e / sr, 3), speaker=speaker)
        for s, e in raw_segs
    ]


def _diarize(
    audio: np.ndarray,
    sr: int,
    raw_segs: list[tuple[int, int]],
    fallback: list[Segment],
    job_id: str,
) -> list[Segment]:
    from core.speaker_diarization import SpeakerDiarizer, get_available_models  # type: ignore

    avail = get_available_models()
    if not avail:
        return fallback

    model_id = next(iter(avail))
    store.update(job_id, message=f"Diarization ({model_id})…", progress=70)

    diarizer = SpeakerDiarizer(
        embedding_model_id=model_id, num_clusters=-1,
        num_threads=2, threshold=0.5,
    )
    diarizer.initialize()
    result = diarizer.diarize(audio, sr, vad_segments=raw_segs)

    return [
        Segment(
            start=round(float(seg.get("start", 0)), 3),
            end=round(float(seg.get("end", 0)), 3),
            speaker=str(seg.get("speaker", "?")),
        )
        for seg in result
    ]
