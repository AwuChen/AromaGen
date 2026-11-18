#!/usr/bin/env bash

echo "========================================"
echo "  AromaGen demo hub (all UIs, one port)"
echo "========================================"
echo ""

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/aromagen/ui" || exit 1

echo "✅ Study demo:  http://127.0.0.1:8080/demo/"
echo "   (root / redirects here; tabs on every page)"
echo "   Simplex:     http://127.0.0.1:8080/simplex/"
echo "   KV pilot:    http://127.0.0.1:8080/ramp_demo/"
echo ""
echo "   Requires agents :8000 and (for hardware) BLE :5001"
echo ""

python3 -m http.server 8080