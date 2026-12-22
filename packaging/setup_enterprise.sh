#!/usr/bin/env bash
set -euo pipefail

# AI Workroom Enterprise — One-Click Setup Script (macOS / Linux)
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$ROOT_DIR/backend"
ENV_FILE="$BACKEND_DIR/.env"
UPLOADS_DIR="$HOME/.ai_workroom_uploads"

echo "========================================="
echo "  AI Workroom Enterprise Setup Wizard"
echo "========================================="

# 1. Create .env from template if missing
if [ ! -f "$ENV_FILE" ]; then
  cp "$SCRIPT_DIR/.env.example" "$ENV_FILE"
  echo "[OK] Created $ENV_FILE from template."
else
  echo "[OK] Existing $ENV_FILE found (kept intact)."
fi

# 2. Initialize DB Vault folders
mkdir -p "$UPLOADS_DIR/Mac_Default" "$UPLOADS_DIR/Reports" "$UPLOADS_DIR/Chat_Attachments"
echo "[OK] Initialized DB Vault directories at $UPLOADS_DIR"

# 3. Check Python virtual environment
if [ ! -d "$BACKEND_DIR/.venv" ]; then
  echo "[INFO] Creating Python virtual environment..."
  python3 -m venv "$BACKEND_DIR/.venv"
fi

if [ -f "$BACKEND_DIR/requirements.txt" ]; then
  echo "[INFO] Installing Python dependencies..."
  "$BACKEND_DIR/.venv/bin/pip" install --quiet --upgrade pip
  "$BACKEND_DIR/.venv/bin/pip" install --quiet -r "$BACKEND_DIR/requirements.txt"
  echo "[OK] Dependencies installed."
fi

# 4. Check Ollama availability
if command -v ollama >/dev/null 2>&1; then
  echo "[OK] Ollama detected: $(command -v ollama)"
else
  echo "[WARN] Ollama not found. Install from https://ollama.com for 100% local AI mode."
fi

# 5. Check Tailscale availability (optional remote access)
if command -v tailscale >/dev/null 2>&1; then
  echo "[OK] Tailscale detected for Zero-Trust private access."
else
  echo "[INFO] Tailscale not installed (optional for private remote access)."
fi

echo ""
echo "Setup complete! To start AI Workroom Enterprise:"
echo "  cd \"$BACKEND_DIR\""
echo "  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 4173"
echo "Then open http://127.0.0.1:4173/ in your browser."
