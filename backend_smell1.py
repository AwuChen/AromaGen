from __future__ import annotations

"""
BLE backend for smell1-PCB1 (ESP32-C3 pump + 6 valves).

Exposes the same HTTP API as backend.py so AromaGen's FastAPI layer (:8000) and
demo UI (:8080) can drive hardware without changes:

    POST /play_scent      { "scent_id": 1-6, "duration": seconds }
    POST /play_sequence   { "sequence": [ { "scent_id", "duration" }, ... ] }
    POST /warmup          connect once (avoids first-pulse scan delay)
    GET  /health
    GET  /test_connection

Install the Smell Python package (same machine):

    pip install -e /path/to/Smell

Environment
-----------
    BLE_DEVICE_ADDRESS   Optional. MAC/UUID from `pixi run scan` in Smell repo.
    SMELL1_MAX_SCENT_ID  Max cartridge slot this board can play (default 6).
"""

import asyncio
import logging
import os
import threading
from typing import Optional

from flask import Flask, jsonify, request
from flask_cors import CORS

try:
    from smell1 import DEVICE_NAME, PumpValveController, find_device
except ImportError as e:
    raise SystemExit(
        "smell1 package not found. From the Smell repo:\n"
        "  cd /path/to/Smell && pip install -e .\n"
        "Then run this backend from the same venv as AromaGen."
    ) from e

logging.basicConfig(level=logging.INFO, format="%(asctime)s [smell1-backend] %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("backend_smell1")

app = Flask(__name__)
CORS(app)

DEVICE_ADDRESS = os.environ.get("BLE_DEVICE_ADDRESS") or None
MAX_SCENT_ID = int(os.environ.get("SMELL1_MAX_SCENT_ID", "6"))

_ble_loop: asyncio.AbstractEventLoop | None = None
_ble_thread: threading.Thread | None = None
_ble_ready = threading.Event()
_ble_lock: asyncio.Lock | None = None
_controller: PumpValveController | None = None
_device_address: str | None = None


def _valve_kwargs(scent_id: int, on: bool) -> dict:
    return {f"valve{i}": on and (i == scent_id) for i in range(1, 7)}


async def _all_off() -> None:
    assert _controller is not None
    await _controller.set_state(
        pump=False,
        valve1=False,
        valve2=False,
        valve3=False,
        valve4=False,
        valve5=False,
        valve6=False,
    )


def _validate_scent_id(scent_id: int) -> Optional[str]:
    if not isinstance(scent_id, int) or scent_id < 1 or scent_id > 12:
        return "Invalid scent_id. Must be between 1 and 12."
    if scent_id > MAX_SCENT_ID:
        return (
            f"scent_id {scent_id} is not wired on this smell1 board "
            f"(only slots 1–{MAX_SCENT_ID}). Load the odorant on a lower slot "
            "or update cartridge_sets.json location fields."
        )
    return None


def _start_ble_loop() -> asyncio.AbstractEventLoop:
    global _ble_loop, _ble_thread, _ble_lock

    if _ble_loop is not None:
        return _ble_loop

    def _runner() -> None:
        global _ble_loop, _ble_lock
        _ble_loop = asyncio.new_event_loop()
        asyncio.set_event_loop(_ble_loop)
        _ble_lock = asyncio.Lock()
        _ble_ready.set()
        _ble_loop.run_forever()

    _ble_thread = threading.Thread(target=_runner, daemon=True, name="smell1-ble")
    _ble_thread.start()
    if not _ble_ready.wait(timeout=10.0):
        raise RuntimeError("BLE I/O thread failed to start")
    assert _ble_loop is not None
    return _ble_loop


def run_on_ble_loop(coro, timeout: float = 120.0):
    loop = _start_ble_loop()
    future = asyncio.run_coroutine_threadsafe(coro, loop)
    return future.result(timeout=timeout)


async def _connect_at(address: str) -> PumpValveController:
    global _controller
    if _controller is None:
        _controller = PumpValveController(address)
    else:
        _controller.address = address
    await _controller.connect()
    return _controller


async def _ensure_connected() -> PumpValveController:
    global _controller, _device_address

    if _controller is not None and _controller.client and _controller.client.is_connected:
        return _controller

    tried: set[str] = set()
    for address in (DEVICE_ADDRESS, _device_address):
        if not address or address in tried:
            continue
        tried.add(address)
        try:
            await _connect_at(address)
            _device_address = address
            log.info("Connected to %s @ %s", DEVICE_NAME, address)
            return _controller
        except Exception as e:
            log.warning("Connect to %s failed (%s); will scan if needed", address, e)
            if _controller and _controller.client:
                try:
                    await _controller.disconnect()
                except Exception:
                    pass
            _controller = None

    log.info("Scanning for %s (macOS needs bleak address, not esptool MAC)…", DEVICE_NAME)
    device = await find_device(DEVICE_NAME, timeout=15.0)
    _device_address = device.address
    await _connect_at(_device_address)
    log.info("Connected to %s @ %s", DEVICE_NAME, _device_address)
    return _controller


async def _play_pulse(scent_id: int, duration: float) -> None:
    duration_f = float(duration)
    ctrl = await _ensure_connected()
    await ctrl.set_state(pump=True, **_valve_kwargs(scent_id, True))
    log.info("Pulse slot %d for %.2fs (pump + valve%d)", scent_id, duration_f, scent_id)
    try:
        await asyncio.sleep(duration_f)
    finally:
        await _all_off()


async def play_scent_async(scent_id: int, duration: float) -> dict:
    global _controller
    err = _validate_scent_id(scent_id)
    if err:
        return {"status": "error", "message": err}
    assert _ble_lock is not None
    async with _ble_lock:
        try:
            await _play_pulse(scent_id, duration)
            return {"status": "success", "message": f"Scent {scent_id} for {duration}s"}
        except Exception as e:
            log.error("play_scent failed: %s", e)
            if _controller and _controller.client:
                try:
                    await _controller.disconnect()
                except Exception:
                    pass
            _controller = None
            return {"status": "error", "message": str(e)}


async def play_sequence_async(sequence: list) -> dict:
    assert _ble_lock is not None
    async with _ble_lock:
        try:
            await _ensure_connected()
            log.info("Sequence of %d pulses", len(sequence))
            for item in sequence:
                scent_id = int(item.get("scent_id", item.get("id", 1)))
                duration = float(item.get("duration", 5))
                err = _validate_scent_id(scent_id)
                if err:
                    return {"status": "error", "message": err}
                await _play_pulse(scent_id, duration)
            return {"status": "success", "message": "Sequence completed"}
        except Exception as e:
            log.error("play_sequence failed: %s", e)
            return {"status": "error", "message": str(e)}


@app.route("/play_scent", methods=["POST"])
def play_scent():
    data = request.get_json(force=True, silent=True) or {}
    scent_id = data.get("scent_id", 1)
    duration = data.get("duration", 5)
    if not isinstance(duration, (int, float)) or duration <= 0 or duration > 60:
        return jsonify({"status": "error", "message": "Invalid duration (0 < d <= 60)"}), 400
    result = run_on_ble_loop(play_scent_async(int(scent_id), float(duration)))
    if result.get("status") == "error":
        return jsonify(result), 500
    return jsonify(result)


@app.route("/play_sequence", methods=["POST"])
def play_sequence():
    data = request.get_json(force=True, silent=True) or {}
    sequence = data.get("sequence", [])
    if not sequence:
        return jsonify({"status": "error", "message": "No sequence provided"}), 400
    result = run_on_ble_loop(play_sequence_async(sequence))
    return jsonify(result)


@app.route("/health", methods=["GET"])
def health():
    return jsonify(
        {
            "status": "ok",
            "message": "smell1 backend",
            "device_name": DEVICE_NAME,
            "max_scent_id": MAX_SCENT_ID,
        }
    )


@app.route("/warmup", methods=["POST"])
def warmup():
    try:
        run_on_ble_loop(_ensure_connected(), timeout=60.0)
        return jsonify({"status": "success", "message": "BLE link ready"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


@app.route("/test_connection", methods=["GET"])
def test_connection():
    try:
        run_on_ble_loop(_ensure_connected(), timeout=60.0)
        return jsonify({"status": "success", "message": f"Connected ({DEVICE_NAME})"})
    except Exception as e:
        return jsonify({"status": "error", "message": str(e)}), 500


if __name__ == "__main__":
    log.info("smell1 BLE backend on :5001 (max scent_id=%d)", MAX_SCENT_ID)
    if DEVICE_ADDRESS:
        log.info("Pinned address: %s", DEVICE_ADDRESS)
    app.run(debug=False, host="0.0.0.0", port=5001)