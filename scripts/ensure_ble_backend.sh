#!/usr/bin/env bash
# Start backend.py on :5001 if nothing is listening yet (background, no Terminal tab).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${AROMAGEN_BLE_LOG:-${TMPDIR:-/tmp}/aromagen-ble-backend.log}"
PIDFILE="${TMPDIR:-/tmp}/aromagen-ble-backend.pid"

listeners() {
  lsof -iTCP:5001 -sTCP:LISTEN -t 2>/dev/null || true
}

if [ -n "$(listeners)" ]; then
  echo "✅ BLE backend already listening on :5001"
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

nohup python3 backend.py >>"$LOG" 2>&1 &
ble_pid=$!
echo "$ble_pid" >"$PIDFILE"

for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
  if [ -n "$(listeners)" ]; then
    echo "✅ BLE backend started (PID $ble_pid) → http://127.0.0.1:5001"
    echo "   Log: $LOG"
    echo "   Wearable must be on and name contains: ${BLE_DEVICE_KEYWORD:-wear}"
    exit 0
  fi
  sleep 0.3
done

echo "❌ BLE backend failed to bind :5001 (see $LOG)"
if [ -f "$LOG" ]; then
  echo "   Last log lines:"
  tail -8 "$LOG" | sed 's/^/   /'
fi
if kill -0 "$ble_pid" 2>/dev/null; then
  kill "$ble_pid" 2>/dev/null || true
elif ! [ -n "$(listeners)" ]; then
  echo "   Hint: process exited before listen — often Python error at top of log (venv is $(python3 --version 2>&1))."
fi
exit 1