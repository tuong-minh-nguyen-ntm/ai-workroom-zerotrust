#!/bin/zsh
# Stop only the FastAPI backend started by start.sh (by PID file). Never kills Ollama or other processes.
ROOT="${0:A:h:h}"
PID_FILE="$ROOT/.localai-backend.pid"
[[ -f "$PID_FILE" ]] || { echo "Backend not running (no PID file)."; exit 0; }
PID="$(cat "$PID_FILE")"
if kill -0 "$PID" 2>/dev/null && ps -p "$PID" -o command= | grep -q "uvicorn app.main:app"; then
  kill "$PID"
  for _ in {1..20}; do
    kill -0 "$PID" 2>/dev/null || break
    sleep 0.1
  done
  echo "Stopped backend (PID $PID)."
else
  echo "PID $PID is not our backend; nothing killed."
fi
rm -f "$PID_FILE"
