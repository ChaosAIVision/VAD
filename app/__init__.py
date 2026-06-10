from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import router

BASE_DIR = __import__("pathlib").Path(__file__).resolve().parent.parent


def create_app() -> FastAPI:
    app = FastAPI(
        title="VAD API",
        description="Voice Activity Detection — Silero VAD ONNX",
        version="1.0.0",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)

    static_dir = BASE_DIR / "static"
    if static_dir.exists():
        app.mount("/", StaticFiles(directory=str(static_dir), html=True), name="static")

    return app
