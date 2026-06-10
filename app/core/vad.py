"""Silero VAD ONNX engine — detect speech segments in mono float32 16kHz audio."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Callable, Optional

import numpy as np

BASE_DIR = Path(__file__).resolve().parent.parent.parent
MODELS_DIR = BASE_DIR / "models"

_vad_session = None


def _get_session():
    global _vad_session
    if _vad_session is not None:
        return _vad_session

    import onnxruntime as ort

    candidates = [
        MODELS_DIR / "silero-vad" / "silero_vad_16k_op15.onnx",
        MODELS_DIR / "silero-vad" / "silero_vad.onnx",
    ]
    model_path = next((p for p in candidates if p.exists()), None)
    if model_path is None:
        raise FileNotFoundError(
            f"Silero VAD model not found in {MODELS_DIR / 'silero-vad'}. "
            "Run: python download_models.py"
        )

    opts = ort.SessionOptions()
    opts.inter_op_num_threads = 1
    opts.intra_op_num_threads = 1
    opts.enable_cpu_mem_arena = False
    _vad_session = ort.InferenceSession(
        str(model_path), providers=["CPUExecutionProvider"], sess_options=opts
    )
    return _vad_session


def unload():
    global _vad_session
    if _vad_session is not None:
        del _vad_session
        _vad_session = None


def _infer(
    audio: np.ndarray,
    sample_rate: int = 16000,
    threshold: float = 0.5,
    min_silence_ms: int = 300,
    min_speech_ms: int = 250,
    progress_cb: Optional[Callable[[int], None]] = None,
) -> list[tuple[int, int]]:
    """Run VAD inference. Returns list of (start_window, end_window) index pairs."""
    session = _get_session()
    window_size = 512
    context_size = 64
    num_windows = len(audio) // window_size

    if num_windows == 0:
        return []

    state = np.zeros((2, 1, 128), dtype=np.float32)
    sr_input = np.array(sample_rate, dtype=np.int64)
    context = np.zeros(context_size, dtype=np.float32)

    probs: list[float] = []
    last_pct = -1
    for i in range(num_windows):
        chunk = audio[i * window_size: (i + 1) * window_size]
        inp = np.concatenate([context, chunk]).reshape(1, -1).astype(np.float32)
        out, state = session.run(None, {"input": inp, "state": state, "sr": sr_input})
        probs.append(float(out[0][0]))
        context = chunk[-context_size:]

        if progress_cb and num_windows > 100:
            pct = (i + 1) * 100 // num_windows
            if pct >= last_pct + 2:
                last_pct = pct
                progress_cb(pct)

    min_silence_w = max(1, int(min_silence_ms * sample_rate / 1000 / window_size))
    min_speech_w = max(1, int(min_speech_ms * sample_rate / 1000 / window_size))

    segments: list[tuple[int, int]] = []
    is_speech = False
    speech_start = 0
    silence_count = 0

    for i, prob in enumerate(probs):
        if prob >= threshold:
            if not is_speech:
                speech_start = i
                is_speech = True
            silence_count = 0
        else:
            if is_speech:
                silence_count += 1
                if silence_count >= min_silence_w:
                    end = i - silence_count + 1
                    if end - speech_start >= min_speech_w:
                        segments.append((speech_start, end))
                    is_speech = False
                    silence_count = 0

    if is_speech:
        end = len(probs)
        if end - speech_start >= min_speech_w:
            segments.append((speech_start, end))

    return segments


def get_segments(
    audio: np.ndarray,
    sample_rate: int = 16000,
    threshold: float = 0.2,
    min_silence_ms: int = 100,
    min_speech_ms: int = 250,
    padding_ms: int = 1000,
    merge_gap_ms: int = 250,
    progress_cb: Optional[Callable[[int], None]] = None,
) -> list[tuple[int, int]]:
    """
    Detect speech segments in audio.

    Returns list of (start_sample, end_sample) pairs.
    """
    total = len(audio)
    window_size = 512

    if total < window_size:
        return [(0, total)]

    # Boost quiet audio for better VAD sensitivity (copy only, original unchanged)
    BOOST_TARGET = 0.071
    audio_vad = audio
    peak = float(np.max(np.abs(audio)))
    if 1e-6 < peak < BOOST_TARGET:
        audio_vad = (audio * (BOOST_TARGET / peak)).astype(np.float32)

    segs = _infer(audio_vad, sample_rate, threshold, min_silence_ms, min_speech_ms, progress_cb)

    if not segs:
        segs = _infer(audio_vad, sample_rate, threshold=0.3,
                      min_silence_ms=100, min_speech_ms=150)

    if not segs:
        return [(0, total)]

    # Convert window indices → sample indices with padding
    padding = int(padding_ms * sample_rate / 1000)
    result = [
        (max(0, s * window_size - padding), min(total, e * window_size + padding))
        for s, e in segs
    ]

    # Merge nearby segments
    if merge_gap_ms > 0 and len(result) > 1:
        gap = int(merge_gap_ms * sample_rate / 1000)
        merged = [result[0]]
        for start, end in result[1:]:
            prev_s, prev_e = merged[-1]
            if start - prev_e < gap:
                merged[-1] = (prev_s, end)
            else:
                merged.append((start, end))
        result = merged

    return result
