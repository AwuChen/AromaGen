#!/usr/bin/env bash

echo "========================================"
echo "  AromaGen Ramp pilot UI (Track 1)"
echo "========================================"
echo ""

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/aromagen/ui/ramp_demo" || exit 1

echo "✅ Open: http://127.0.0.1:8083  (this script is static files only)"
echo ""
echo "   Also run in other terminals:"
echo "   🟢  cd $ROOT && ./restart_ai_backend.sh   → :8000 (required for Start trial)"
echo "   🔵  cd $ROOT && ./start_ble_backend.sh     → :5001 (required for smell pulses)"
echo "   Or: ./start_all.sh"
echo ""

python3 -m http.server 8083
