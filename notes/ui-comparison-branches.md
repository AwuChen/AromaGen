# UI comparison branches

Two parallel demos for CHI / lab comparison. Same triangle widget, different meaning of A/B/C.

| Branch | UI | Port | Doc |
|--------|-----|------|-----|
| `feature/navigation-simplex-ui-framing` | Anchor simplex | 8081 | `notes/navigation-simplex-ui-framing.md` |
| `feature/axis-mixer-ui` | Axis mixer | 8082 | `notes/axis-mixer-ui-framing.md` |

**Suggested git history (when you commit):**

1. On `feature/navigation-simplex-ui-framing`: commit simplex backend + `aromagen/ui/simplex/` + `scripts/start_simplex_ui.sh`.
2. `git checkout -b feature/axis-mixer-ui` (from that commit) and commit axis-only delta: `axis_mixer.py`, `aromagen/ui/axis/`, `/axis/*` routes, `scripts/start_axis_ui.sh`.

Shared pieces (both branches): `/device/play_sequence`, cartridge catalog, BLE stack.

**Temporal sequencing (separate):** branch `feature/temporal-sequencing` — `pulse_schedule.py`, `/playback/expand`, `user study/Temporal Sequencing Study/`. Do not mix Simplex/axis UI commits into that branch (backend API only may overlap).

**Run both locally:**

```bash
./start_all.sh
./scripts/start_simplex_ui.sh   # :8081
./scripts/start_axis_ui.sh      # :8082
```
