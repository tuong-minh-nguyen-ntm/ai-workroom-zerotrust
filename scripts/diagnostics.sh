#!/bin/zsh
# Export sanitized diagnostics report (no API keys, no prompts/document contents).
set -e
PORT="${APP_PORT:-4173}"
echo "=== LocalAI Workstation Diagnostics ($(date -u +%Y-%m-%dT%H:%M:%SZ)) ==="
sw_vers
sysctl -n machdep.cpu.brand_string hw.memsize
df -h /
memory_pressure | tail -3
sysctl vm.swapusage
echo "--- Ollama status ---"
ollama --version 2>/dev/null || true
ollama list 2>/dev/null || true
ollama ps 2>/dev/null || true
echo "--- Backend /api/v1/system/diagnostics ---"
curl -fsS -m 5 "http://127.0.0.1:$PORT/api/v1/system/diagnostics" 2>/dev/null || echo '{"status":"backend_not_running"}'
echo ""
