# KV-cache pilot — user study run protocol (operator)

**Companion:** hub UI at `http://127.0.0.1:8080/ramp_demo/` · setup `KV_CACHE_PILOT_SETUP.md` · Temporal Sequencing `PROTOCOL.md` (Tracks 2–4).

**Masking:** emission **KV + mask** uses **Benz Sal only** as cover (`aromagen/agents/playback_delta.py`). No other cover odorants in this build.

---

## Participant tablet

- Tab **KV participant** (or `/ramp_demo/participant.html?run_id=…`).
- Facilitator copies **Participant tablet URL** from the study run panel after **Build randomized queue & start** (same `run_id`).
- Participant sees a **timer**, **Space** = I recognize this smell, then **3-AFC** (↑/↓ to highlight a label, **Space** or **Enter** to confirm; mouse/touch still work).
- With **Participant tablet** checked on the facilitator view, **Recognize A/B** on the facilitator laptop is disabled; playback still runs on the facilitator machine.
- Responses append to `aromagen/data/pilot_participant_responses.jsonl`.

---

## Before the participant

1. Stack: `./scripts/ensure_demo_stack.sh` · device connected · vent path clear for **Distant** trials.
2. Facilitator laptop on **User study run** panel (top of ramp demo).
3. Assign **Participant ID** (e.g. `TS-P01`). Do not reuse IDs across people.
4. Defaults: **90 s** rest between trials, **180 s** after finishing each navigation condition block (Intra / Adjacent / Distant). Adjust only if protocol amendment says so; note changes in lab log.
5. **Presets per condition:** 1–5. Full **5** → up to **5 × 3 × 3 = 45** trials if every emission policy is run on every preset. For a **formative lab pilot**, use **3** presets per condition (~27 trials) or split arms across participants (see below).

---

## Randomization (built into UI)

When you click **Build randomized queue & start**:

| What | How |
| --- | --- |
| Navigation condition order | Intra / Adjacent / Distant shuffled per participant |
| Preset order within condition | 5 (or fewer) A→B pairs shuffled without replacement |
| Emission policy order within preset | Independent / KV-cache / KV + mask shuffled (never fixed to Independent first) |
| Long rest | Last trial in each navigation block uses **rest after condition** seconds |

**Lock manual tier / preset / emission** stays on for the run so the hub follows the queue.

---

## One trial (operator)

1. Read **Current trial** line (condition · descriptors · emission).
2. **Play A→B sequence** → **Recognize smell A** → **Recognize smell B** (standard clearance between A and B is in playback; extra wall-clock rest is after both recognitions).
3. Chart row + disk write happen automatically (`aromagen/data/pilot_recognition_times.jsonl`).
4. **Rest** countdown runs (vent / comfort). **Skip rest / next trial** only if protocol allows shortening (log it).
5. Repeat until **Run complete**.

Button clicks remain in `pilot_ramp` dialogue JSONL for audit (`note` includes emission suffix).

---

## Data for analysis

| Source | Contents |
| --- | --- |
| `aromagen/data/pilot_recognition_times.jsonl` | One row per finished trial: `participant_id`, `run_id`, `trial_index`, tier, policy, preset, descriptors, `tA_s`, `tB_s`, `mask_agent`, `session_id`, `ts` |
| `aromagen/data/pilot_participant_responses.jsonl` | Per smell segment: `event`=`afc` with `options` (3 labels), `choice_index`, `choice_label`, `correct_index`, `is_correct`, `target_descriptor`, tier/policy |
| Hub **Download data (CSV for Excel)** | Trial rows merged with 3-AFC columns (`afc_A_*`, `afc_B_*`: options, choice, `is_correct`) from the responses log |
| `python3 scripts/export_pilot_recognition.py` | Writes `aromagen/data/exports/pilot_recognition_times.csv` and `.xlsx` if `openpyxl` installed |

Merge CSV with dialogue logs by `session_id` / timestamp for secondary DVs (comfort, notes).

---

## Is five presets per condition enough?

**For this pilot (feasibility, counterfactual emission policies):** yes, if your goal is *within-participant* comparison of Independent vs KV vs KV+mask on a **structured** navigation design, not full coverage of the 50-descriptor Final Study pool.

**Stimulus list:** performance-informed pairs in `STIMULUS_SELECTION.md` (`kv_presets.js` v2, 2026-12-03).

**Coverage facts (from `kv_presets.js` + Final Study `pilot_config.py`):**

- **15** fixed A→B pairs total (5 per navigation tier).
- They touch **~20 unique descriptors** across **9+** of the **12** PCA clusters (Floral-heavy on Intra; Adjacent mixes Floral with Citrus/Herbal; Distant spans Sweet, Putrid, Roasted, Chemical).
- They do **not** systematically sample every cluster or all 50 words.

**Practical designs:**

| N presets / condition | Trials / participant (all 3 emissions) | Use when |
| --- | --- | --- |
| 5 | 45 | Full within-subject factorial; long session |
| 3 | 27 | Default formative pilot |
| 5 but **one emission / participant** | 15 | Counterbalance emission arm across people; keep preset coverage |

For inferential CHI claims, pre-register N, resting rules, and whether recognition time is the primary DV; expand pairs or rotate descriptors across participants if you need broader olfactory space coverage.

---

## After session

1. Download CSV (or run export script).
2. Backup `pilot_recognition_times.jsonl` and that day’s `dialogue_*.jsonl` to study storage.
3. Do **not** use **Reset data** until rows are exported if you need the chart and file to match.