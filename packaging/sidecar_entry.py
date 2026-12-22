"""Standalone PyInstaller entrypoint for AI Workroom desktop sidecar (Windows & macOS)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import uvicorn


def _configure_runtime_paths() -> None:
    # Ensure bundled frontend & backend packages resolve properly inside PyInstaller --onefile
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        meipass = Path(sys._MEIPASS)
        os.environ.setdefault("WORKROOM_FRONTEND_DIR", str(meipass / "frontend"))
        backend_dir = meipass / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
    else:
        backend_dir = Path(__file__).resolve().parent.parent / "backend"
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))


if __name__ == "__main__":
    _configure_runtime_paths()
    from app.main import app  # noqa: E402

    host = os.environ.get("WORKROOM_HOST", "127.0.0.1")
    port = int(os.environ.get("WORKROOM_PORT", "4173"))
    uvicorn.run(app, host=host, port=port, log_level="warning")
