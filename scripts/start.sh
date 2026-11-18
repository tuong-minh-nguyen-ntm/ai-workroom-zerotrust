#!/bin/zsh
# Start FastAPI backend on 0.0.0.0:4173 (protected by middleware to allow only localhost + Tailscale network).
set -e
ROOT="${0:A:h:h}"
PORT="${APP_PORT:-4173}"
PID_FILE="$ROOT/.localai-backend.pid"
LOG_DIR="$HOME/Library/Application Support/LocalAI/logs"; mkdir -p "$LOG_DIR"
if lsof -ti tcp:$PORT -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Port $PORT is already in use (old Node bridge? run: workroom stop). Not starting."; exit 1
fi
cd "$ROOT/backend"
nohup .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port $PORT >>"$LOG_DIR/backend.log" 2>&1 &
echo $! > "$PID_FILE"
for _ in {1..30}; do
  curl -fsS -m 1 "http://127.0.0.1:$PORT/api/v1/health" >/dev/null 2>&1 && { echo "Backend started (PID $(cat $PID_FILE)) -> http://127.0.0.1:$PORT (Tailscale enabled)"; exit 0; }
  sleep 0.3
done
echo "Backend failed to start; see $LOG_DIR/backend.log"; exit 1
