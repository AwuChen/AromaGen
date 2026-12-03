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

echo "🚀 Starting BLE + AI + UI (background; optional Terminal tabs for live logs)..."
echo ""

bash "$ROOT/scripts/ensure_demo_stack.sh" || {
  echo ""
  echo "⚠️  Stack incomplete. Try: ./kill_all.sh && ./scripts/ensure_demo_stack.sh"
  echo ""
}

if [ "${AROMAGEN_OPEN_TERMINAL_LOGS:-1}" = "1" ]; then
  osascript <<EOF 2>/dev/null || true
tell application "Terminal"
    activate
    do script "cd '$ROOT' && echo '🔵 BLE log tail' && tail -f '${TMPDIR:-/tmp}/aromagen-ble-backend.log'"
    delay 0.5
    tell application "System Events" to keystroke "t" using command down
    delay 0.3
    do script "cd '$ROOT' && echo '🟢 AI log tail' && tail -f '${TMPDIR:-/tmp}/aromagen-ai-backend.log'" in front window
end tell
EOF
fi

echo ""
echo "  🔵 BLE:        http://localhost:5001"
echo "  🟢 Agents:     http://localhost:8000"
echo "  🟣 Study demo: http://localhost:8080/demo/"
echo ""
echo "  Tabs: Multimodal · Simplex · KV-cache pilot"
echo "  Video upload: Study tab → Begin → Upload videos (needs ffmpeg for clip frames)"
echo "  Health:        http://127.0.0.1:8000/health"
echo "💡 Stop all: ./kill_all.sh"