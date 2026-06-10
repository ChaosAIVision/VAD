# VAD — Voice Activity Detection API

Detect speech segments in any audio/video file using **Silero VAD** (ONNX).  
Built with FastAPI + a lightweight demo UI.

## Features

- Upload any audio or video file (WAV, MP3, MP4, MKV, FLAC, AAC, OGG, OPUS, AVI, MOV, WEBM)
- Detects speech segments with start/end timestamps
- Optional speaker diarization (if models are available)
- Interactive demo UI with audio player and seekbar
- REST API with async job queue

## Project Structure

```
VAD/
├── main.py                  # Entry point
├── app/
│   ├── api/routes.py        # API routes
│   ├── core/
│   │   ├── vad.py           # Silero VAD engine
│   │   ├── audio.py         # ffmpeg audio decode
│   │   └── job_store.py     # In-memory job store
│   └── models/schemas.py    # Pydantic schemas
├── static/                  # Demo UI (HTML/CSS/JS)
├── models/                  # Model files — see below
└── requirements.txt
```

## Model Setup

Download the Silero VAD ONNX model and place it here:

```
models/
└── silero-vad/
    └── silero_vad_16k_op15.onnx
```

Download link: https://github.com/snakers4/silero-vad/raw/master/src/silero_vad/data/silero_vad.onnx  
Rename the file to `silero_vad_16k_op15.onnx` after downloading.

## Installation

```bash
pip install -r requirements.txt
```

> **ffmpeg** must be installed and available in `PATH`.
>
> Ubuntu/Debian: `sudo apt install ffmpeg`  
> macOS: `brew install ffmpeg`  
> Windows: https://ffmpeg.org/download.html

## Running

```bash
python main.py
```

Open the demo UI at **http://localhost:8763**

## API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/detect` | Upload a file and start detection. Returns `job_id`. |
| `GET` | `/api/jobs/{job_id}` | Poll job status and results. |
| `GET` | `/api/audio/{job_id}` | Stream the processed WAV (supports HTTP Range). |
| `DELETE` | `/api/jobs/{job_id}` | Delete job and clean up temp files. |
| `GET` | `/api/health` | Health check. |

### POST /api/detect

```bash
curl -X POST http://localhost:8763/api/detect \
  -F "file=@your_audio.mp3"
```

Response:
```json
{ "job_id": "abc123" }
```

### GET /api/jobs/{job_id}

```bash
curl http://localhost:8763/api/jobs/abc123
```

Response (done):
```json
{
  "job_id": "abc123",
  "status": "done",
  "progress": 100,
  "duration": 42.3,
  "segments": [
    { "start": 1.2, "end": 5.8, "speaker": "SPEECH", "duration": 4.6 },
    { "start": 8.0, "end": 14.3, "speaker": "SPEECH", "duration": 6.3 }
  ]
}
```

## Requirements

- Python 3.10+
- ffmpeg
- See `requirements.txt` for Python packages
