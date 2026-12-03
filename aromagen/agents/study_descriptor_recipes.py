"""Final User Study descriptor recipes — same policy as multimodal RAG compose.

1. Exact match on interaction_log session blocks (highest-similarity round per session).
2. Else feedback sheet: per (participant, trial, target) keep best-similarity round with a composition;
   for a descriptor, return the trial block with the highest that best-similarity.
"""
from __future__ import annotations

import csv
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from .interaction_retrieval import (
    canonicalize_odorant_name,
    find_exact_session_block,
    parse_ratio_string,
)
from .settings import DATA_ROOT, settings

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FEEDBACK_CSV = (
    REPO_ROOT
    / "data_analysis_users"
    / "AromaGen Final User Study - Master Data - feedback (1).csv"
)
DEFAULT_RECIPES_JSON = DATA_ROOT / "study_descriptor_recipes.json"


def _canonical_odorant_name(name: str) -> str:
    return canonicalize_odorant_name(name)


def _canonicalize_sequence(seq: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for item in seq or []:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        row["scent_name"] = canonicalize_odorant_name(str(row.get("scent_name") or ""))
        out.append(row)
    return out


def composition_dict_to_ratio_items(comp: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Turn feedback resulting_composition_json into scent_sequence dicts."""
    if not comp or not isinstance(comp, dict):
        return []
    pairs: List[tuple[str, float]] = []
    for raw_name, weight in comp.items():
        try:
            w = float(weight)
        except (TypeError, ValueError):
            continue
        if w <= 0:
            continue
        pairs.append((_canonical_odorant_name(str(raw_name)), w))
    if not pairs:
        return []
    total = sum(w for _, w in pairs)
    return [
        {"scent_name": name, "ratio": w / total if total > 0 else 0.0, "scent_duration": 1.0}
        for name, w in pairs
    ]


def _parse_json_field(raw: str) -> Optional[Dict[str, Any]]:
    if not raw or not str(raw).strip():
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except json.JSONDecodeError:
        return None


def _load_study_trial_blocks(feedback_path: Path) -> List[Dict[str, Any]]:
    if not feedback_path.exists():
        return []
    groups: Dict[tuple, Dict[str, Any]] = {}
    with feedback_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            target = (row.get("target") or "").strip()
            if not target:
                continue
            key = (
                (row.get("participant_name") or "").strip(),
                (row.get("trial_index") or "").strip(),
                target.lower(),
            )
            try:
                similarity = int(float(row.get("similarity_rating") or ""))
            except (TypeError, ValueError):
                continue
            comp = _parse_json_field(row.get("resulting_composition_json") or "")
            seq: List[Dict[str, Any]] = []
            if comp is not None:
                seq = composition_dict_to_ratio_items(comp)
            if not seq:
                ratio_text = (
                    (row.get("round_ratios_json") or "").strip()
                    or (row.get("resulting_composition_json") or "").strip()
                )
                if ratio_text and "%" in ratio_text and not ratio_text.startswith("{"):
                    parsed = parse_ratio_string(ratio_text, pulse_seconds=1.0)
                    seq = parsed
            if not seq:
                continue
            entry = groups.setdefault(
                key,
                {
                    "target": target,
                    "best_similarity": None,
                    "scent_sequence": [],
                    "source": "study_feedback",
                },
            )
            if entry["best_similarity"] is None or similarity > entry["best_similarity"]:
                entry["best_similarity"] = similarity
                entry["scent_sequence"] = seq

    return list(groups.values())


@lru_cache(maxsize=1)
def study_trial_blocks_cached() -> tuple:
    """Tuple wrapper so lru_cache works; refresh process to reload CSV."""
    path = DEFAULT_FEEDBACK_CSV
    return tuple(_load_study_trial_blocks(path))


def global_best_study_block(descriptor: str) -> Optional[Dict[str, Any]]:
    needle = (descriptor or "").strip().lower()
    if not needle:
        return None
    blocks = [b for b in study_trial_blocks_cached() if b["target"].lower() == needle]
    if not blocks:
        return None
    return max(blocks, key=lambda b: b.get("best_similarity") or 0)


def resolve_descriptor_recipe(descriptor: str) -> Optional[Dict[str, Any]]:
    """Recipe for a study descriptor — mirrors multimodal exact RAG, then study CSV."""
    target = (descriptor or "").strip()
    if not target:
        return None

    log_block = find_exact_session_block(target)
    if log_block and log_block.get("best_ratio"):
        catalog = {}  # parse_ratio_string does not need catalog
        seq = parse_ratio_string(log_block.get("best_ratio", ""), pulse_seconds=1.0)
        if seq:
            return {
                "descriptor": target,
                "source": "interaction_log_exact",
                "best_similarity": log_block.get("best_similarity"),
                "scent_sequence": seq,
            }

    static_path = DEFAULT_RECIPES_JSON
    if static_path.exists():
        try:
            data = json.loads(static_path.read_text(encoding="utf-8"))
            rec = data.get("recipes", {}).get(target) or data.get("recipes", {}).get(target.lower())
            if not rec:
                for k, v in (data.get("recipes") or {}).items():
                    if str(k).lower() == target.lower():
                        rec = v
                        break
            if rec and rec.get("scent_sequence"):
                return {
                    "descriptor": target,
                    "source": rec.get("source", "study_descriptor_recipes_json"),
                    "best_similarity": rec.get("best_similarity"),
                    "scent_sequence": _canonicalize_sequence(rec["scent_sequence"]),
                }
        except (json.JSONDecodeError, OSError) as e:
            log.warning("study_descriptor_recipes.json unreadable: %s", e)

    block = global_best_study_block(target)
    if block and block.get("scent_sequence"):
        return {
            "descriptor": block["target"],
            "source": "study_feedback_global_best",
            "best_similarity": block.get("best_similarity"),
            "scent_sequence": _canonicalize_sequence(block["scent_sequence"]),
        }
    return None


def resolve_many(descriptors: List[str]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    missing: List[str] = []
    for d in descriptors:
        key = (d or "").strip()
        if not key:
            continue
        rec = resolve_descriptor_recipe(key)
        if rec:
            out[key] = rec
        else:
            missing.append(key)
    return {"recipes": out, "missing": missing}