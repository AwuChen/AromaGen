#!/usr/bin/env bash

echo "========================================"
echo "  AromaGen Frontend (demo hub + all UIs)"
echo "========================================"
echo ""

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/aromagen/ui" || exit 1

echo "✅ Master hub: http://127.0.0.1:8080/"
echo "   Study demo: http://127.0.0.1:8080/demo/"
echo ""

exec python3 -m http.server 8080