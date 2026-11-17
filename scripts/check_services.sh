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
check "Demo UI" "http://127.0.0.1:8080/" || true

echo ""
if ! curl -sf -m 2 "http://127.0.0.1:8000/health" >/dev/null; then
  echo "Fix AI: in repo root, run ./restart_ai_backend.sh and LEAVE that terminal open"
  echo "     (you should see: Uvicorn running on http://127.0.0.1:8000)"
fi
