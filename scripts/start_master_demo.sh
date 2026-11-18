#!/usr/bin/env bash

# Start BLE + AI + unified demo hub (macOS: opens 3 Terminal tabs)

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

echo "╔════════════════════════════════════════════════════════╗"
echo "║  AromaGen Master Demo                                  ║"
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

echo "🚀 Launching BLE + agents in Terminal tabs; demo hub starts here (reliable :8080)..."
echo "   Keep BLE/AI tabs open. If :8000 dies, rerun ./restart_ai_backend.sh"
echo ""

osascript <<EOF
tell application "Terminal"
    activate
    do script "cd '$ROOT' && echo '🔵 BLE Backend (Port 5001)' && ./start_ble_backend.sh"
    delay 1
    tell application "System Events" to keystroke "t" using command down
    delay 0.5
    do script "cd '$ROOT' && echo '🟢 AI Backend (Port 8000)' && ./restart_ai_backend.sh" in front window
end tell
EOF

sleep 1
bash "$ROOT/scripts/ensure_demo_hub.sh" || {
  echo ""
  echo "⚠️  Hub auto-start failed. In another terminal run:"
  echo "   ./scripts/start_demo_hub.sh"
  echo ""
}

echo ""
echo "  🔵 BLE:        http://localhost:5001"
echo "  🟢 Agents:     http://localhost:8000"
echo "  🟣 Study demo: http://localhost:8080/demo/"
echo ""
echo "  Tabs: Multimodal · Simplex · KV-cache pilot"
echo "  Video upload: Study tab → Begin → Upload videos (needs ffmpeg for clip frames)"
echo "  Health:        http://127.0.0.1:8000/health"
echo "💡 Stop all: ./kill_all.sh"