#!/usr/bin/env bash

# Start all AromaGen services (macOS: opens 3 Terminal tabs)

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

echo "╔════════════════════════════════════════════════════════╗"
echo "║  Starting AromaGen Services                            ║"
echo "╚════════════════════════════════════════════════════════╝"
echo ""

if [ -f .env ]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
    echo "✅ Loaded environment from .env"
fi

if [ -z "$OPENAI_API_KEY" ]; then
    echo "⚠️  WARNING: OPENAI_API_KEY not set!"
    echo "Copy .env.example to .env and add your key."
    echo ""
    read -p "Press Enter to continue anyway or Ctrl+C to exit..."
fi

echo "🚀 Launching services in separate Terminal tabs..."
echo "   Keep those tabs open — closing the 🟢 AI tab stops port 8000."
echo "   If a tab exits immediately, open it again: ./restart_ai_backend.sh"
echo ""

osascript <<EOF
tell application "Terminal"
    activate
    do script "cd '$ROOT' && echo '🔵 BLE Backend (Port 5001)' && ./start_ble_backend.sh"
    delay 1
    tell application "System Events" to keystroke "t" using command down
    delay 0.5
    do script "cd '$ROOT' && echo '🟢 AI Backend (Port 8000)' && ./restart_ai_backend.sh" in front window
    delay 1
    tell application "System Events" to keystroke "t" using command down
    delay 0.5
    do script "cd '$ROOT' && echo '🟣 Demo hub (Port 8080)' && ./scripts/start_demo_hub.sh" in front window
end tell
EOF

echo ""
echo "  🔵 BLE Backend:  http://localhost:5001"
echo "  🟢 AI Backend:   http://localhost:8000"
echo "  🟣 Demo hub:     http://localhost:8080/"
echo ""
echo "🌐 Master hub: http://127.0.0.1:8080/  ·  Study: http://127.0.0.1:8080/demo/"
echo "🟣 Or: ./start_master_demo.sh (BLE + agents + hub, same :8080 layout)"
echo "🔺 Simplex UI (legacy port): ./scripts/start_simplex_ui.sh → http://127.0.0.1:8081"
echo "🎚  Axis mixer UI:       ./scripts/start_axis_ui.sh      → http://127.0.0.1:8082"
echo "⏱  Ramp pilot UI:       ./scripts/start_ramp_demo.sh    → http://127.0.0.1:8083"
echo "   Confirm AI backend: http://127.0.0.1:8000/health"
echo "💡 Stop all: ./kill_all.sh"
