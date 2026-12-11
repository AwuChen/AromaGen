# Extended setup & troubleshooting

## Install

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
pip install -r aromagen/agents/requirements.txt
cp .env.example .env
```

## BLE device not found

1. Device powered on, within range, not paired elsewhere
2. Device name contains `wear` (case-insensitive)
3. Run `python scan_devices.py`
4. Change keyword in `backend.py` → `DEVICE_NAME_KEYWORD` if needed

## smell1-PCB1 (ESP32 pump + 6 valves)

The default `backend.py` talks to the lab **neck-worn** device (`wear` in the name, Nordic UART).
**smell1** boards advertise as **`PumpValveController`** and use the protocol in the [Smell](https://github.com/sosucat/Smell) repo.

1. Flash `smell1_control_ble.ino`, remove **`Resp_boot`** (GPIO9 strap) so the app runs.
2. In the AromaGen venv, upgrade pip, then install Smell (same venv):
   ```bash
   source venv/bin/activate
   python3 -m pip install --upgrade pip
   pip install -e /path/to/Smell
   ```
   If editable install fails on an old pip, run `pip install hatchling` once and retry.
3. Start **`backend_smell1.py`** on port **5001** instead of `backend.py`:
   ```bash
   export BLE_DEVICE_ADDRESS=70:af:09:34:d4:a8   # optional; from Smell: pixi run scan
   ./scripts/start_ble_smell1.sh
   ```
4. Start AI + UI as usual (`./scripts/start_ai_backend.sh`, `./start_frontend.sh` → http://localhost:8080).

**Cartridge mapping:** `cartridge_sets.json` uses `location` **1–12**; smell1 hardware has **6 valves**. Load odorants on valves 1–6 and keep `location` **1–6** for those bases (or set `SMELL1_MAX_SCENT_ID=6`). On the demo UI, use **Base 6 / Base 12** so compose and Play only use slots 1–6 on smell1. Composes that reference slots 7–12 will error on smell1 unless you switch to Base 12 on a 12-slot device.

## AI backend errors

- Confirm `OPENAI_API_KEY` in `.env`
- Check port 8000 free: `lsof -ti:8000 | xargs kill -9`
- Logs: uvicorn output in terminal

## Paths

| Resource | Default path |
|----------|--------------|
| Scent catalog | `aromagen/scent_classification.json` |
| Dialogue logs | `aromagen/data/dialogue/` |
| Learned examples | `aromagen/data/learned_examples.json` |
| Prompts | `aromagen/agents/prompts/` |

Override with environment variables — see `.env.example`.
