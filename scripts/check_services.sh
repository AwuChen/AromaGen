#!/usr/bin/env bash
# Quick check for ramp pilot / demo stack

check() {
  local name="$1" url="$2"
  if curl -sf -m 2 "$url" >/dev/null; then
    echo "✅ $name — $url"
    return 0
  fi
  echo "❌ $name — $url (not reachable)"
  return 1
}

echo "AromaGen service check"
echo ""

check "AI agents" "http://127.0.0.1:8000/health" || true
check "BLE backend" "http://127.0.0.1:5001/health" || true
check "Study demo" "http://127.0.0.1:8080/demo/" || true
check "Simplex UI path" "http://127.0.0.1:8080/simplex/index.html" || true
check "Ramp pilot path" "http://127.0.0.1:8080/ramp_demo/index.html" || true

echo ""
if ! curl -sf -m 2 "http://127.0.0.1:5001/health" >/dev/null; then
  echo "Fix BLE: ./scripts/ensure_ble_backend.sh   (or ./scripts/ensure_demo_stack.sh)"
fi
if ! curl -sf -m 2 "http://127.0.0.1:8080/simplex/index.html" >/dev/null; then
  echo "Fix UI: ./kill_all.sh then ./scripts/start_demo_hub.sh (must serve aromagen/ui, not ui/demo)"
fi
if ! curl -sf -m 2 "http://127.0.0.1:8000/health" >/dev/null; then
  echo "Fix AI: in repo root, run ./restart_ai_backend.sh and LEAVE that terminal open"
  echo "     (you should see: Uvicorn running on http://127.0.0.1:8000)"
fi
