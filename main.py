"""Entry point — run with: python main.py"""

import uvicorn
from app import create_app

app = create_app()

if __name__ == "__main__":
    print("\n  VAD API  →  http://localhost:8763\n")
    uvicorn.run("main:app", host="0.0.0.0", port=8763, reload=False, log_level="info")
