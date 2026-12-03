#!/usr/bin/env bash
# BLE :5001 + AI :8000 + UI :8080 (reliable demo stack, no Terminal tabs required).

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
failed=0

bash "$ROOT/scripts/ensure_ble_backend.sh" || failed=1
bash "$ROOT/scripts/ensure_ai_backend.sh" || failed=1
bash "$ROOT/scripts/ensure_demo_hub.sh" || failed=1

echo ""
if curl -sf -m 2 "http://127.0.0.1:5001/health" >/dev/null; then
  echo "✅ BLE health: http://127.0.0.1:5001/health"
else
  echo "❌ BLE health failed"
  failed=1
fi

if curl -sf -m 2 "http://127.0.0.1:8000/health" >/dev/null; then
  echo "✅ AI health:  http://127.0.0.1:8000/health"
else
  echo "❌ AI health failed"
  failed=1
fi

if curl -sf -m 2 "http://127.0.0.1:8080/demo/" >/dev/null; then
  echo "✅ UI:         http://127.0.0.1:8080/demo/"
else
  echo "❌ UI failed"
  failed=1
fi

if [ "$failed" -ne 0 ]; then
  echo ""
  echo "Fix: ./kill_all.sh then ./scripts/ensure_demo_stack.sh"
  exit 1
fi

echo "✅ KV pilot:    http://127.0.0.1:8080/ramp_demo/"
echo ""
echo "If Play says device not found: power on the wearable (name contains 'wear')"
echo "   or set BLE_DEVICE_ADDRESS in .env (see .env.example)."
exit 0