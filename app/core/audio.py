"""Audio decode helpers — convert any format to mono float32 16kHz via ffmpeg."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path


def find_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if not path:
        raise RuntimeError("ffmpeg not found. Install ffmpeg and ensure it is in PATH.")
    return path


def decode_to_wav(input_path: str) -> str:
    """Convert input file to mono 16kHz PCM WAV. Returns path to temp WAV file."""
    ffmpeg = find_ffmpeg()
    tmp_wav = tempfile.mktemp(suffix=".wav")
    result = subprocess.run(
        [
            ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error",
            "-y", "-i", input_path,
            "-vn", "-ar", "16000", "-ac", "1", "-acodec", "pcm_s16le",
            tmp_wav,
        ],
        capture_output=True,
        timeout=600,
    )
    if result.returncode != 0:
        stderr = result.stderr.decode(errors="replace")[:400]
        raise RuntimeError(f"ffmpeg failed: {stderr}")
    return tmp_wav
