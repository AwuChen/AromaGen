#!/usr/bin/env bash
# Start aromagen/ui static server on :8080 if nothing is listening yet.

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UI_DIR="$ROOT/aromagen/ui"
LOG="${AROMAGEN_HUB_LOG:-${TMPDIR:-/tmp}/aromagen-demo-hub.log}"
PIDFILE="${TMPDIR:-/tmp}/aromagen-demo-hub.pid"

listeners() {
  lsof -iTCP:8080 -sTCP:LISTEN -t 2>/dev/null || true
}

if [ -n "$(listeners)" ]; then
  echo "✅ Demo hub already listening on :8080"
  exit 0
fi

if [ ! -f "$UI_DIR/index.html" ]; then
  echo "❌ Missing $UI_DIR/index.html — cannot start hub"
  exit 1
fi

cd "$UI_DIR" || exit 1
nohup python3 -m http.server 8080 >>"$LOG" 2>&1 &
hub_pid=$!
echo "$hub_pid" >"$PIDFILE"

for _ in 1 2 3 4 5 6 7 8 9 10; do
  if [ -n "$(listeners)" ]; then
    echo "✅ Demo hub started (PID $hub_pid) → http://127.0.0.1:8080/"
    echo "   Log: $LOG"
    exit 0
  fi
  sleep 0.2
done

echo "❌ Demo hub failed to bind :8080 (see $LOG)"
kill "$hub_pid" 2>/dev/null || true
exit 1