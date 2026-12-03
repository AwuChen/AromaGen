#!/usr/bin/env bash
# Start agents on :8000 if nothing is listening yet (background).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${AROMAGEN_AI_LOG:-${TMPDIR:-/tmp}/aromagen-ai-backend.log}"
PIDFILE="${TMPDIR:-/tmp}/aromagen-ai-backend.pid"

listeners() {
  lsof -iTCP:8000 -sTCP:LISTEN -t 2>/dev/null || true
}

if [ -n "$(listeners)" ]; then
  echo "✅ AI backend already listening on :8000"
  exit 0
fi

cd "$ROOT" || exit 1

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

if [ ! -d venv ]; then
  python3 -m venv venv
fi

# shellcheck disable=SC1091
source venv/bin/activate
pip install -q -r requirements.txt

nohup bash "$ROOT/scripts/start_ai_backend.sh" >>"$LOG" 2>&1 &
ai_pid=$!
echo "$ai_pid" >"$PIDFILE"

for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do
  if curl -sf -m 1 "http://127.0.0.1:8000/health" >/dev/null 2>&1; then
    echo "✅ AI backend started (PID $ai_pid) → http://127.0.0.1:8000/health"
    echo "   Log: $LOG"
    exit 0
  fi
  sleep 0.4
done

echo "❌ AI backend failed on :8000 (see $LOG)"
kill "$ai_pid" 2>/dev/null || true
exit 1