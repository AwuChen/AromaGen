# KV pilot — performance-based stimulus selection

**Frozen:** 2026-12-03 (stimulus set v2 in `aromagen/ui/ramp_demo/kv_presets.js`).

**Purpose:** Pick A→B presets intentionally from Final User Study outcomes, not at random. Tier rules define *which pairs are allowed*; Final Study metrics define *which descriptors we prefer* within each tier.

---

## Data sources (analytic cut)

| Input | Path |
| --- | --- |
| Identification accuracy | `data_analysis_users/figures_target_accuracy.csv` (derived from master trials; **20 / 20 / 20** cut; hold out FP42; FP65 last Vanilla excluded — same bookkeeping as `data_analysis_users/mixed_model_analysis.R`) |
| Pre-feedback similarity (t₀) | `data_analysis_users/AromaGen Final User Study - Master Data - feedback (1).csv`, `round_number == 0` |
| Cluster taxonomy | `user study/Final User Study/pilot_config.py` `CLUSTERS` |
| Frozen recipes | `aromagen/data/study_descriptor_recipes.json` (must exist for every descriptor) |

**Rule:** Selection uses **Final Study only**. Do not add or drop pairs based on KV pilot recognition times.

---

## Tier eligibility (unchanged)

| Tier | Rule |
| --- | --- |
| **Intra** | A and B in the **same** cluster (all pairs here: **Floral**) |
| **Adjacent** | A and B in **different** clusters; cross-neighbor / related transitions (Citrus, Herbal → Floral) |
| **Distant** | A and B in **distant** clusters (Putrid, Roasted, Chemical, Spice → Floral or Fermented-anchored B) |

---

## Within-tier prioritization

Among eligible descriptors we favored those in the **upper band** of Final Study **3-AFC accuracy** and **t₀ similarity** (see `figures_target_accuracy.csv` and feedback means). Tie-breakers: recipe in study bank, prior device validation in lab pilot, spread of B targets (Lavender / rose / jasmine tea).

**Distant tier:** All five A-side descriptors had **≥73%** identification in the analytic cut (replaced **Cinnamon roll** 28.6% and removed weak **Basil** from adjacent). No dedicated low-acc boundary pair in v2 — add one in v3 only with pre-registration if contrast failures are a primary DV.

---

## Selected pairs (v2)

### Intra (Floral)

| A | B | Rationale (Final Study) |
| --- | --- | --- |
| peony and rose oil shampoo | jasmine tea | Top acc **94.1%**; high t₀ sim |
| jasmine tea | peony and rose oil shampoo | Reverse; Floral coverage |
| peony and rose oil shampoo | rose | High-acc Floral endpoints |
| Lavender | jasmine tea | Strong t₀ sim for Lavender |
| rose | Lavender | Core Floral swap |

### Adjacent

| A | B | Rationale |
| --- | --- | --- |
| mango | rose | **93.8%** acc (Citrus) |
| Orange | Lavender | **84.6%** acc |
| Peppermint tea | rose | **78.6%** acc (Herbal) |
| Mint chewing gum | jasmine tea | **78.6%** acc (Herbal) |
| Lime soda (Sprite) | Lavender | **76.5%** acc (replaces Lemonade / Basil) |

### Distant

| A | B | Rationale |
| --- | --- | --- |
| Black pepper | Lavender | **86.7%** acc; Spice → Floral (replaces Cinnamon roll) |
| durian | rose | **80.0%** acc; Putrid → Floral |
| Blue cheese | jasmine tea | **81.2%** acc |
| Bacon | rose | **73.3%** acc; Roasted → Floral |
| Whiskey | jasmine tea | **75.0%** acc; Chemical → Floral |

---

## Removed from v1 → v2

| Removed | Why |
| --- | --- |
| Basil → Orange | Low identification (**47.1%**) |
| Lemonade → jasmine tea | Lower acc (**64.3%**) vs Lime soda (**76.5%**) |
| Cinnamon roll → Lavender | Lowest acc in prior set (**28.6%**) |
| Lavender ↔ Peppermint intra-style adjacent | Replaced with higher-acc Herbal → Floral |

---

## Assignment across participants

Still **15 presets total**, **5 per tier**; each participant runs a **subset** (see `KV_PILOT_RUN_PROTOCOL.md`). Cohort rotation unchanged — only stimulus labels changed.

---

## Regenerate UI cache after descriptor edits

```bash
# optional, if API cache stale:
python3 scripts/export_study_descriptor_recipes.py
```

Restart demo stack; hard-refresh `kv_presets.js` in the browser.