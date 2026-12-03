#!/usr/bin/env python3
"""Export global best-similarity study recipes per descriptor (for offline KV pilot / JSON)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aromagen.agents.study_descriptor_recipes import (  # noqa: E402
    DEFAULT_FEEDBACK_CSV,
    DEFAULT_RECIPES_JSON,
    global_best_study_block,
    study_trial_blocks_cached,
)


def main() -> None:
    study_trial_blocks_cached.cache_clear()
    targets = sorted({b["target"] for b in study_trial_blocks_cached()})
    recipes = {}
    for t in targets:
        block = global_best_study_block(t)
        if block:
            recipes[t] = {
                "source": "study_feedback_global_best",
                "best_similarity": block.get("best_similarity"),
                "scent_sequence": block.get("scent_sequence"),
            }
    out = {
        "source_csv": str(DEFAULT_FEEDBACK_CSV.relative_to(ROOT)),
        "policy": "Per participant-trial block, highest similarity_rating round with composition; then global max per descriptor.",
        "recipes": recipes,
    }
    DEFAULT_RECIPES_JSON.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_RECIPES_JSON.write_text(json.dumps(out, indent=2), encoding="utf-8")
    ui_copy = ROOT / "aromagen" / "ui" / "ramp_demo" / "study_descriptor_recipes.json"
    ui_copy.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(f"Wrote {len(recipes)} descriptors → {DEFAULT_RECIPES_JSON}")
    print(f"Also copied hub fallback → {ui_copy}")


if __name__ == "__main__":
    main()