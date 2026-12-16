#!/usr/bin/env bash
# Start the LLM Wiki server (no --reload to prevent restarts when vault files change).
set -e

PORT="${PORT:-8765}"
HOST="${HOST:-0.0.0.0}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

cd "$SCRIPT_DIR"

# Activate venv if present
if [ -f "$SCRIPT_DIR/venv/bin/activate" ]; then
  source "$SCRIPT_DIR/venv/bin/activate"
fi

exec uvicorn wiki.main:app \
  --host "$HOST" \
  --port "$PORT" \
  --no-access-log
