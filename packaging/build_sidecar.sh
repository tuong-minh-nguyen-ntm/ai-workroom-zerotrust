#!/usr/bin/env bash
set -euo pipefail

# Build standalone FastAPI backend binary with PyInstaller (0đ local packaging)
ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="$ROOT_DIR/packaging/tauri/src-tauri/binaries"
mkdir -p "$OUT_DIR"

TARGET_TRIPLE="$(rustc -vV 2>/dev/null | sed -n 's/^host: //p' || echo "aarch64-apple-darwin")"
BIN_NAME="ai-workroom-backend-${TARGET_TRIPLE}"

echo "Building backend sidecar for target: $TARGET_TRIPLE"
python3 -m PyInstaller \
  --onefile \
  --name "$BIN_NAME" \
  --distpath "$OUT_DIR" \
  --workpath "$ROOT_DIR/packaging/build-py" \
  --specpath "$ROOT_DIR/packaging/build-py" \
  --paths "$ROOT_DIR/backend" \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols.http.auto \
  "$ROOT_DIR/backend/app/main.py"

echo "Built sidecar at: $OUT_DIR/$BIN_NAME"
