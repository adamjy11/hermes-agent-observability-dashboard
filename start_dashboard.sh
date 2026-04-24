#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOST="${HOST:-127.0.0.1}"
PORT="${PORT:-8765}"
LOG_DIR="$ROOT_DIR/.logs"
PID_FILE="$LOG_DIR/dashboard.pid"
LOG_FILE="$LOG_DIR/dashboard.log"

mkdir -p "$LOG_DIR"

if command -v lsof >/dev/null 2>&1; then
  EXISTING_PID="$(lsof -tiTCP:"$PORT" -sTCP:LISTEN 2>/dev/null | head -n 1 || true)"
  if [[ -n "$EXISTING_PID" ]]; then
    echo "Dashboard already listening on http://$HOST:$PORT/ (pid: $EXISTING_PID)"
    echo "$EXISTING_PID" > "$PID_FILE"
    exit 0
  fi
fi

cd "$ROOT_DIR"
nohup python3 -m uvicorn server.app:app --host "$HOST" --port "$PORT" >> "$LOG_FILE" 2>&1 &
PID="$!"
echo "$PID" > "$PID_FILE"

for _ in {1..30}; do
  if python3 - <<PY >/dev/null 2>&1
import urllib.request
urllib.request.urlopen('http://$HOST:$PORT/health', timeout=1).read()
PY
  then
    echo "Dashboard started: http://$HOST:$PORT/"
    echo "pid: $PID"
    echo "log: $LOG_FILE"
    exit 0
  fi
  sleep 0.2
done

echo "Dashboard failed to become healthy. Check log: $LOG_FILE" >&2
exit 1
