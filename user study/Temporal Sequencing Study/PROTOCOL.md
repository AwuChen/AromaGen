# Temporal Sequencing Study — next AromaGen iteration

**Status:** protocol of record for the post–Final User Study harness iteration. Not yet IRB-submitted. Do not put admin tokens in this file.

**Builds on:** Final User Study (`user study/Final User Study/CURRENT_PROTOCOL.md`), which established **cluster-level association** with on-device **ratio-weighted sequential pulses** (not 1-to-1 indistinguishability from physical cups).

**Code:** pulse schedules and phased playback via `POST /playback/expand` and optional `pulse_schedule` on `/compose` / `/feedback`. Harness state: `aromagen/agents/smell_context.py` (logged with playback when `session_id` is passed).

---

## Motivation

Natural olfaction is **sequential**: each sniff samples air over time; repeated sniffs build an evolving percept. Perfumery and AromaGen’s own revision prompts already describe **Opening / Heart / Closing** arcs, while hardware historically used **even interleave** only (`expand_to_pulse_sequence`). Operator dialogue logs show timing-aware refinement (e.g. bringing a note **earlier in the sequence**).

This iteration treats smell as a **program in time**: same 12-D recipe can differ in **when** each odorant is emitted; one continuous train can present **two identifiable episodes** (A then B); **transition bridges** augment handoffs; **counter-segments** and **air clearance** address relabeling and odor budget under load.

---

## Claim hygiene (what each track earns)

| Track | Claim (only after data) |
| --- | --- |
| **1 — Temporal scheduling** | For a **fixed** recipe, pulse **schedule** modulates similarity / salience beyond ratio alone. |
| **2 — Continuous A→B** | In **one uninterrupted** train, participants can report **two distinct smells** in order (segmentation), especially for **related** cluster pairs. |
| **3 — Transition masking** | A **bridge** in the handoff window improves reachability of B (similarity, identifiability tradeoffs) vs abrupt A\|B. |
| **4 — Counter + clearance** | Under an **odor budget**, counter-segments can steer away from an undesired direction; **strong** residuals may require **air clearance** (pause, vent, or future scrubber channel), not perfume alone. |

Do not merge Track 3–4 with static-mixture **masking threshold** psych (Jofish line) unless explicitly modeled.

---

## Shared methods

### Hardware and delivery

- 12-slot wearable; **one odorant active at a time** (sequential BLE playback).
- Default pulse timing: `PULSE_SECONDS`, `PULSE_ROUNDS` (see `aromagen/agents/settings.py`).
- **Pulse schedules (Track 1):** `even` (baseline interleave), `front` (salience in first third of timeline), `back` (salience in last third). Same **pulse counts per odorant** as `even` unless a condition explicitly varies mass (pre-register).
- **Phased trains (Tracks 2–4):** concatenated segments via `POST /playback/expand`; optional **bridge** segment; optional **clearance pause** (seconds) between segments (experimenter-timed or logged pause metadata until device pause items exist).

### Odor budget (all tracks)

Pre-register caps to limit overstimulation:

- Max **channel-seconds** per trial (sum of pulse durations).
- Max trials per hour; **≥10 s ISI** between major trials (match Final study where applicable).
- **10-minute outdoor break** every 50 minutes for long sessions (match expert elicitation practice in Final protocol).
- Collect **comfort / intensity** 1–7 every trial (new column).

### Stimuli

- **Frozen recipes** from expert table (`EXPERT_RATIOS`) or pre-generated LLM outputs (fixed JSON per target). Do **not** re-compose live during schedule comparisons.
- Cluster labels: same 12 clusters as Final study / `AGENTS.md` locked CHI names.
- **Related pairs** for Track 2–3 (e.g. Citrus→Floral, Herbal→Floral): pre-curated list in study sheet.
- **Contrast pairs** for boundary tests (e.g. Putrid & Decay→Sweet & Gourmand): expect segmentation failure or dominance; report as boundary.

### Randomization and blinding

- Within-subject counterbalancing of schedule order (Track 1).
- Blindfolded participant; experimenter operates device and logs sheet.
- Condition codes on sheet; participant sees trial index only.

### Core measures (reuse + extend Final study)

- **Similarity** 1–7 to physical referent (when cup available) or to **declared target label**.
- **3-AFC** where applicable (cluster or descriptor level).
- **Confidence** 1–7.
- **Track 2+:** post-train **“one smell or two?”**; **segment ID** (“mostly A / mostly B / mixed”) at defined time points or immediately after each segment boundary (experimenter cue).
- **Track 3+:** **identifiability** of outgoing note mid-transition (forced choice among 3 odor names or clusters).
- **Track 4:** similarity to **undesired** vs **intended** descriptor; comfort/intensity.

### Analysis (planned)

- Mixed models: participant random effect; fixed effects for schedule, pair type (related vs contrast), bridge presence.
- Report **total pulses** and **channel-seconds** as covariates or matching constraint.
- Scripts live under `data_analysis_users/` when CSV export exists (not yet).

---

## Track 1 — Temporal scheduling (pilot first)

**Hypothesis:** For fixed 12-D targets, `front` vs `back` vs `even` changes 7-pt similarity and/or “where label dominated” responses.

**Design:**

- 8–12 targets (one per cluster subset), **within-subject**.
- Conditions: `even`, `front`, `back` (matched pulse counts).
- Optional: diagnostic note named in protocol (e.g. lavender-forward targets).

**Primary outcome:** similarity to referent.

**Secondary:** dominant segment (start / middle / end / whole).

**Feasibility:** No LLM in critical path; facilitator uses frozen recipe + `/playback/expand` or compose with `pulse_schedule`.

### Track 1b — Time-to-Lavender (accent ramp pilot)

**Question:** From a **base** train (noise, floral, or near-Lavender), how much **accent** must be added in the pulse timeline, and **how long** after ramp start, until the participant recognizes Lavender?

**Stimulus API:** `POST /playback/ramp` with `playback_meta.accent_ramp` (per-pulse target fraction, `ramp_start_pulse`).

**Difficulty arms:** hard (no-Lavender noise) → medium (floral base) → easy (small delta). Full procedure: [TRACK1_pilot_time_to_lavender.md](./TRACK1_pilot_time_to_lavender.md). Example JSON under `stimuli/`.

---

## Track 2 — Continuous A→B (two smells, one train)

**Hypothesis:** One `play_sequence` with phased segment A then segment B yields **two identifiable episodes** for **related** pairs; contrast pairs show predictable breakdown.

**Design:**

- Segment A recipe fixed duration (pulse budget); segment B immediately follows (no vent between segments).
- Control: **static blend** vector (barycentric mix of A and B) with matched total channel-seconds (optional baseline).

**Primary outcomes:**

- Segment identification accuracy (A at end of A; B at end of train).
- “Two smells vs one smell” response.

**Harness:** Log `segment_boundaries` from `/playback/expand`; optional `session_id` updates smell context after playback.

---

## Track 3 — Transition masking (augmentation)

**Hypothesis:** Insert **bridge** (related, low-diagnostic notes, mass-matched) between A and B improves end similarity to B and/or reduces stuck identifiability of A vs no bridge.

**Design:** 2×2 on Track 2 related pairs: bridge absent vs present; factorial with abrupt vs phased B start.

**Range metric (pre-specified):** Count of pair targets where end similarity ≥ threshold (e.g. 5/7) with bridge but below threshold without, under matched odor budget.

---

## Track 4 — Counter-segment and clearance

**Hypothesis:** Under strict odor budget, **counter-segments** reduce similarity to an **undesired** probe and increase similarity to an **intended** relabel for a **small** set of cluster probes; **clearance** (mandatory pause + vent, or future dedicated scrubber emission) required when counter-perfume alone raises intensity or fails on strong residuals.

**Design:**

- Low-mass trials only in v1.
- Conditions: (1) counter-segment only; (2) counter + **clearance pause** (logged seconds); (3) yoked mass control without counter.
- Do not claim full “cancellation” until subtraction is shown vs yoked control.

**Hardware note:** Perfumed / Clean notes (e.g. Benz Sal) are **cover/mask**, not proven air neutralization. Document clearance as **ventilation interval** until a scrubber agent exists.

---

## Implementation phases (engineering)

| Phase | Deliverable |
| --- | --- |
| **P0** | `pulse_schedule.py`, `/playback/expand`, tests, protocol (this file) |
| **P1** | `pulse_schedule` on compose/feedback; JSONL logs schedule + boundaries |
| **P2** | `smell_context` updated on `/device/play_sequence` with `session_id` |
| **P3** | UI / Apps Script study sheet for Track 1–2 trials |
| **P4** | Simulator replay (Paul Level B) before cartridge-heavy Track 3–4 |

---

## Relation to CHI paper

Final User Study remains the **association / condition** eval. This iteration is **harness + temporal control** contribution: making NL-refine practical under cartridge and adaptation constraints. Results feed Discussion and a dedicated **Temporal Sequencing** subsection or follow-on study section; do not retroactively rewrite Final 20/20/19 identification numbers.

---

## Citations (in-repo only for now)

- Final User Study protocol: `user study/Final User Study/CURRENT_PROTOCOL.md`
- Design notes: MAS Thesis `notes/paul-smell-kv-cache-cancellation-2026-10-27.md` (speculative harness; not measured)
