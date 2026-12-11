#!/usr/bin/env bash
# smell1-PCB1 BLE backend on :5001 (replaces backend.py for PumpValveController).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
LOG="${AROMAGEN_BLE_LOG:-${TMPDIR:-/tmp}/aromagen-smell1-ble.log}"

listeners() {
  lsof -iTCP:5001 -sTCP:LISTEN -t 2>/dev/null || true
}

if [ -n "$(listeners)" ]; then
  echo "Port 5001 already in use. Stop the other BLE backend first (./scripts/kill_all.sh)."
  exit 1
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

SMELL_ROOT="${SMELL1_REPO:-$ROOT/../Smell}"
if ! python3 -c "import smell1" 2>/dev/null; then
  if [ -f "$SMELL_ROOT/pyproject.toml" ]; then
    pip install -q -e "$SMELL_ROOT"
  else
    echo "Install smell1: pip install -e /path/to/Smell (or set SMELL1_REPO)"
    exit 1
  fi
fi

echo "Starting smell1 BLE backend on :5001 (log: $LOG)"
exec python3 backend_smell1.py >>"$LOG" 2>&1