# KV-cache smell pilot — demo + study setup

**Status:** setup of record for lab pilot (not Final User Study IRB). Builds on Track 1b ramp UI and `smell_context.py`.

**Feedback integrated:** use **dispense timing** to estimate **what remains in context**, then compare **stateless** vs **state-aware** delivery before multimodal / HITL studies.

---

## What we are testing (pilot scope)

| Question | Pilot handle |
| --- | --- |
| Does **logged pulse history** yield a usable **lingering vector**? | `GET /session/{id}/smell_context` after each play |
| Does **triggered ramp** change time-to-recognize vs fixed schedule? | Track 1b buttons + `pilot_ramp` JSONL |
| **Stateless vs state-aware** emission (engineering v1) | Block B below — **delta pulses** from lingering gap (next build) |
| **Multimodal** same session | Block C — **not in v1 pilot**; demo :8080 still bypasses harness on play |

No paper claims until N and analysis are pre-registered.

---

## Stack (what you run)

```bash
./scripts/start_master_demo.sh    # or ./scripts/ensure_demo_stack.sh
```

Open **http://127.0.0.1:8080/ramp_demo/** — tab **KV-cache pilot** in the master demo hub (same as Multimodal / Simplex).

Optional standalone: `./scripts/start_ramp_demo.sh` on **:8083** (same UI files).

| Port | Role |
| --- | --- |
| **8080** | Master demo hub → `/ramp_demo/` |
| **8000** | Agents: `/playback/ramp`, `/playback/expand`, `/device/play_sequence?session_id=` |
| **5001** | BLE (only via :8000 in pilot) |

### Navigation tiers in UI

| Tier | Presets (`kv_presets.js` + `study_expert_recipes.js`) | API |
| --- | --- | --- |
| **1 Intra** | Floral cluster: Lavender (ramp within descriptor); Lavender → rose | `/playback/ramp` + `/playback/expand` |
| **2 Adjacent** | Orange → Lavender; Lavender → Peppermint tea | `/playback/expand` |
| **3 Distant** | Cinnamon roll → Lavender | `/playback/expand` — vent after trial |

**Stimulus policy:** Descriptor labels from the 50-word pool (`pilot_config.py`). **Ratios = highest logged similarity mix**, same as multimodal compose RAG (`interaction_retrieval._group_into_blocks` → `best_ratio` / `best_similarity`): try local `interaction_log.jsonl` first, else feedback master CSV (`aromagen/agents/study_descriptor_recipes.py`). Regenerate offline cache: `python3 scripts/export_study_descriptor_recipes.py` → `aromagen/data/study_descriptor_recipes.json`. Hub UI calls `GET /pilot/descriptor_recipes` on load. Not `EXPERT_RATIOS` unless no study row exists.

**Expand playback (all A→B presets):** `POST /device/warmup` before first pulse (**elapsed** starts at first pulse). **Smell A cycles** until facilitator/participant presses **Recognize smell A** → **3 s** clearance → **smell B cycles** until **Recognize smell B** (no fixed segment duration). Events: `note` `smell_A` / `smell_B`. **Intra ramp** = warmup + hold/ramp loops with trigger buttons.

**Hub live panels (expand):** *Target mix* = study best-sim recipe for the active descriptor; *Pulse now* = current odorant pulse; *Δ toward smell B* = recipe-level additions vs smell A (study mixes); *Smell context* = harness linger after each pulse.

**Recognition time by tier (hub footer):** bar chart of mean time-to-Recognize for smell A and B per navigation tier (intra / adjacent / distant); `localStorage` on the facilitator machine. Reset with *Reset data*. Still mirrored in `pilot_ramp` JSONL on recognize events (`elapsed_ms`, `note` `smell_A` / `smell_B`).

Optional: `./scripts/check_services.sh`

---

## Block A — Track 1b (current demo)

**UI:** http://127.0.0.1:8083

1. **Start trial** — builds train via `POST /playback/ramp`; new `session_id`.
2. **Hold loop** — base mix cycles until **Smell Lavender now** (human trigger).
3. **Ramp loop** — accent fraction ramps (`Lavender + Rose` vial); **Recognize Lavender** stops and logs.
4. Events → `pilot_ramp` in `aromagen/data/dialogue/`.
5. Playback → `POST /device/play_sequence?session_id=` so **linger state** updates with **catalog names**.

**Presets:** see hub UI (expert recipes above). Legacy JSON in `stimuli/` may still reference pre-study ad-hoc mixes — prefer UI presets for pilots.

**DVs (log on sheet):** trigger time, recognize time, pulse index, `accent_fraction`, comfort 1–7, preset.

---

## Block B — KV-cache comparison (setup next in demo)

**Goal:** Same target mix **A**, same start **B**, two policies:

| Condition | Policy | What participant smells |
| --- | --- | --- |
| **B0 — Stateless** | Full target pulse train every time | Ignores harness; re-emits full recipe |
| **B1 — State-aware (v1)** | Play only **gap** pulses: target vector minus `lingering_vector` (after decay) | Fewer repeats of channels already “loaded” in harness |

**Engineering (planned on `feature/temporal-sequencing`):**

- `POST /playback/delta` — input: `session_id`, `target_sequence`; output: delta `pulse_sequence` + `playback_meta.gap_vector`.
- Ramp UI: condition toggle **B0 / B1** on second trial within same session (optional vent) vs fresh session.
- Log `smell_context_before` / `after` on every play in JSONL.

**Pilot N:** within-subject, 2×2 order counterbalanced; low mass (odor budget in main PROTOCOL).

---

## Block C — Multimodal + KV (deferred)

**Gap today:** Main demo (`:8080`) plays **direct :5001**; `describe_image` / `describe_video` do not feed lingering into `/compose`.

**Setup when ready:**

1. Demo play → `/device/play_sequence?session_id=` only.
2. Same `session_id` from describe → compose → play → feedback.
3. Optional: inject `smell_context` block in `feedback_prompt.j2` (P2).

Do **not** run Block C under Final Study IRB wording until protocol addendum.

---

## Harness model (v0, honest limits)

- **Integrate:** each played pulse adds `scent_duration` to channel; normalize to `lingering_vector`.
- **Decay:** exponential between updates; `SMELL_DECAY_TAU_SECONDS` (default 30).
- **Not yet:** room clearance sensor, per-volatility τ, psych masking laws.
- **Reset:** `DELETE /session/{session_id}/smell_context` before a new trial if needed.

---

## Data artifacts

| Artifact | Path / event |
| --- | --- |
| Pilot buttons | `pilot_ramp` JSONL |
| Compose / feedback | `compose`, `feedback` (multimodal later) |
| Linger snapshot | response field `smell_context` on device play |
| Analysis export | TBD: `scripts/export_pilot_kv_cache.py` (Phase P3) |

---

## Implementation phases (demo KV pilot)

| Phase | Deliverable | Status |
| --- | --- | --- |
| **K0** | Catalog-aware lingering on device play; session reset; this doc | **Now** |
| **K1** | Ramp UI shows `lingering_vector` after each chunk | **Now** |
| **K2** | `/playback/delta` + B0/B1 toggle in ramp or small second page | **Next** |
| **K3** | Main demo harness + compose prompt block | **Multimodal study** |
| **K4** | Sheet / CSV + descriptive stats for Block A+B | **After first N** |

---

## Related

- `PROTOCOL.md` — Tracks 1–4
- `TRACK1_pilot_time_to_lavender.md` — Block A detail
- MAS Thesis `notes/paul-smell-kv-cache-cancellation-2026-10-27.md` — design map