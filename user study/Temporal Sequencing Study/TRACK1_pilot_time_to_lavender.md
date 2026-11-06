# Track 1 pilot — time to recognize Lavender after a timed ramp

**Goal:** Measure (1) **how much** accent (Lavender) must enter the pulse train before recognition, and (2) **how long** after the ramp starts until the participant labels “Lavender” (or Floral→Lavender).

**Not a Final User Study claim** until IRB and N are set. Engineering stimulus via `POST /playback/ramp`.

---

## Difficulty ladder (pre-register one arm for first N)

| Arm | Base (`base_sequence`) | When accent enters | Typical use |
| --- | --- | --- | --- |
| **A — Hard** | Equi-ratio **noise** (no Lavender; 3–4 unrelated notes) | Facilitator triggers ramp at `hold_pulses` | “Unrecognizable → Lavender” |
| **B — Medium** | **Floral** mix (e.g. low Lavender + Rose) | Same ramp API; small `final_accent_fraction` | “Category → specific note” |
| **C — Easy** | Near-target mix (Lavender already ~15%) | Tiny ramp to expert-like ratio | Minimum delta + latency floor |

Start with **B or C** if A fails to produce any recognition within odor budget.

Example noise base (catalog names): Lemon, Clove Bud, Vanilla, Cypress — equal `ratio` 0.25 each. See `stimuli/noise_base_example.json`.

---

## Procedure (single participant trial)

1. Vent room (≥10 s; match Final study ISI spirit).
2. Start playback from frozen `POST /playback/ramp` response; log `playback_meta.accent_ramp.ramp_start_pulse` and wall-clock **t0** at first pulse.
3. **Hold:** participant hears noise only; confirm “not Lavender” (yes/no).
4. **Ramp:** accent fraction increases linearly over `ramp_pulses`; optional facilitator says “adjustment now” at `ramp_start_pulse` for triggered designs.
5. Participant presses **Recognize** (or says “Lavender”) when confident — log **t_rec** and pulse index (from event timer + `PULSE_SECONDS`).
6. Optional: continue through **tail**; 7-pt “how Lavender-like now?” at tail end.
7. Comfort/intensity 1–7.

**Primary DV:**

- **Δmass:** `final_accent_fraction` and cumulative Lavender pulses at **t_rec** (from `accent_fraction_by_pulse` + pulse index).
- **Latency:** `t_rec - t_ramp_start` (seconds) and pulses after `ramp_start_pulse`.

**Secondary:** wrong early labels, comfort, false recognition during hold.

---

## Parameter grid (pilot, within-subject)

Fix `pulse_seconds=1` initially.

| Factor | Levels |
| --- | --- |
| `hold_pulses` | 8, 16 |
| `ramp_pulses` | 8, 16, 24 |
| `final_accent_fraction` | 0.25, 0.40, 0.55 |
| `tail_pulses` | 8 |

Use a Latin square or randomize order; cap **channel-seconds per hour** per main PROTOCOL odor budget.

---

## API example

```bash
curl -s http://127.0.0.1:8000/playback/ramp -H 'Content-Type: application/json' -d @stimuli/ramp_lavender_medium.json
```

Play `pulse_sequence` via `POST /device/play_sequence?session_id=...` (demo UI or script).

---

## Analysis (pilot)

- Plot recognition latency vs `final_accent_fraction` and vs ramp slope (`final_accent_fraction / ramp_pulses`).
- Report median pulses-to-recognize and minimum fraction at first correct label.
- No inferential p-values at pilot N; descriptive + CI if N≥10.

---

## Facilitator trigger variant (your “when I decide”)

Set `hold_pulses` large in JSON; at button press, **abort** hold and call a second `/playback/ramp` with `hold_pulses=0` and pre-chosen ramp params (log two session IDs). Compare triggered vs automatic ramp in a later block.
