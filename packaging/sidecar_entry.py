"""Standalone PyInstaller entrypoint for AI Workroom desktop sidecar (Windows & macOS)."""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path


def _ensure_stdio() -> Path:
    """Windows PyInstaller --noconsole sets sys.stdout/sys.stderr to None, which crashes uvicorn logging."""
    log_dir = Path(os.environ.get("WORKROOM_DATA_DIR") or tempfile.gettempdir())
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "ai-workroom-sidecar.log"
    if sys.stdout is None or sys.stderr is None:
        log_file = open(log_path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file
    return log_path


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
    log_path = _ensure_stdio()
    try:
        _configure_runtime_paths()
        import uvicorn  # noqa: E402
        from app.main import app  # noqa: E402

        host = os.environ.get("WORKROOM_HOST", "127.0.0.1")
        port = int(os.environ.get("WORKROOM_PORT", "4173"))
        uvicorn.run(app, host=host, port=port, log_config=None, access_log=False)
    except Exception:
        with open(log_path, "a", encoding="utf-8") as fh:
            fh.write("\n=== SIDECAR STARTUP ERROR ===\n")
            traceback.print_exc(file=fh)
        raise
