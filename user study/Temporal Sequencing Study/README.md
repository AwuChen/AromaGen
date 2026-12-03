# Temporal Sequencing Study

Next AromaGen iteration after the Final User Study (3-AFC / 12 clusters).

**Protocol of record:** [PROTOCOL.md](./PROTOCOL.md)

**API (agents, port 8000):**

- `POST /playback/expand` — build phased pulse trains (schedules, A→B segments, optional bridge).
- `POST /playback/ramp` — hold on base/noise, then linear Lavender (accent) ramp for time-to-recognition pilot.
- Optional `pulse_schedule` on `/compose` and `/feedback` (`even` | `front` | `back`).
- Pass `session_id` on `/device/play_sequence` query string to accumulate harness state (see `aromagen/agents/smell_context.py`).

**Env:** `PULSE_SCHEDULE` default for compose when request omits schedule; see `.env.example`.

**KV-cache pilot setup:** [KV_CACHE_PILOT_SETUP.md](./KV_CACHE_PILOT_SETUP.md)

**Pilot UI:** Master demo → **http://127.0.0.1:8080/ramp_demo/** (tab *KV-cache pilot*; `./scripts/start_master_demo.sh`). Standalone: `./scripts/start_ramp_demo.sh` → :8083. Playback uses `POST /device/play_sequence?session_id=` for linger state.

**Git:** Work on branch `feature/temporal-sequencing` only. Do **not** commit `aromagen/ui/simplex/` or axis UI here. Simplex navigation lives on `feature/navigation-simplex-ui-framing` / `feature/axis-mixer-ui` (`notes/ui-comparison-branches.md`).
