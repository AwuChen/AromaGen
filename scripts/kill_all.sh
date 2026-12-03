#!/usr/bin/env bash

echo "╔════════════════════════════════════════╗"
echo "║  Terminating AromaGen Processes        ║"
echo "╚════════════════════════════════════════╝"
echo ""

kill_port() {
    PORT=$1
    NAME=$2
    PIDS=$(lsof -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null || true)
    if [ -n "$PIDS" ]; then
        echo "🔪 Killing $NAME (port $PORT)..."
        kill -9 $PIDS 2>/dev/null || true
    else
        echo "✓  $NAME (port $PORT) - not running"
    fi
}

kill_port 5001 "BLE Backend"
kill_port 8000 "AI Backend"
kill_port 8080 "Demo hub / frontend"
kill_port 8081 "Simplex UI (legacy)"
kill_port 8082 "Axis UI (legacy)"
kill_port 8083 "Ramp pilot UI (legacy)"
kill_port 8765 "Sync Server"

echo ""
echo "Done. Restart with ./start_all.sh"
