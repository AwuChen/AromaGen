"""Load participant 3-AFC rows from pilot_participant_responses.jsonl."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from .pilot_participant_hub import LOG_PATH as AFC_LOG_PATH

VALID_TIERS = frozenset({"intra", "adjacent", "distant"})
VALID_POLICIES = frozenset({"independent", "kv_cache", "kv_mask"})


def load_afc_events() -> List[Dict[str, Any]]:
    path = AFC_LOG_PATH
    if not path.exists():
        return []
    rows: List[Dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict) or row.get("event") != "afc":
            continue
        rows.append(row)
    return rows


def load_afc_for_chart() -> List[Dict[str, Any]]:
    """Normalized AFC rows for facilitator accuracy chart."""
    out: List[Dict[str, Any]] = []
    for row in load_afc_events():
        tier = str(row.get("navigation_tier") or "").strip()
        policy = str(row.get("emission_policy") or "independent").strip()
        if tier not in VALID_TIERS:
            continue
        if policy not in VALID_POLICIES:
            policy = "independent"
        smell = str(row.get("smell_key") or "").strip()
        if smell not in ("A", "B"):
            continue
        out.append(
            {
                "tier": tier,
                "policy": policy,
                "smell_key": smell,
                "is_correct": bool(row.get("is_correct")),
                "ts": row.get("ts"),
                "participant_id": row.get("participant_id") or "",
                "trial_index": row.get("trial_index"),
                "run_id": row.get("run_id") or "",
            }
        )
    return out


def clear_afc_log() -> None:
    if AFC_LOG_PATH.exists():
        AFC_LOG_PATH.unlink()


def _trial_smell_key(row: Dict[str, Any]) -> tuple:
    return (
        str(row.get("participant_id") or ""),
        str(row.get("run_id") or ""),
        int(row.get("trial_index") if row.get("trial_index") is not None else -1),
        str(row.get("smell_key") or ""),
    )


def index_afc_by_trial_smell(events: List[Dict[str, Any]] | None = None) -> Dict[tuple, Dict[str, Any]]:
    """Map (participant_id, run_id, trial_index, smell_key) -> latest AFC log row."""
    if events is None:
        events = load_afc_events()
    out: Dict[tuple, Dict[str, Any]] = {}
    for row in events:
        smell = str(row.get("smell_key") or "")
        if smell not in ("A", "B"):
            continue
        key = _trial_smell_key(row)
        ts = row.get("ts") or 0
        prev = out.get(key)
        if not prev or (ts or 0) >= (prev.get("ts") or 0):
            out[key] = row
    return out


def afc_fields_for_smell(afc_row: Dict[str, Any] | None, smell: str) -> Dict[str, Any]:
    """Wide CSV columns for one smell (A or B) from a participant AFC row."""
    prefix = f"afc_{smell}_"
    empty = {
        f"{prefix}opt1": "",
        f"{prefix}opt2": "",
        f"{prefix}opt3": "",
        f"{prefix}choice_index": "",
        f"{prefix}choice_label": "",
        f"{prefix}correct_index": "",
        f"{prefix}is_correct": "",
        f"{prefix}target_descriptor": "",
    }
    if not afc_row:
        return empty
    opts = afc_row.get("options") or []
    if not isinstance(opts, list):
        opts = []
    empty[f"{prefix}opt1"] = opts[0] if len(opts) > 0 else ""
    empty[f"{prefix}opt2"] = opts[1] if len(opts) > 1 else ""
    empty[f"{prefix}opt3"] = opts[2] if len(opts) > 2 else ""
    empty[f"{prefix}choice_index"] = afc_row.get("choice_index", "")
    empty[f"{prefix}choice_label"] = afc_row.get("choice_label", "")
    empty[f"{prefix}correct_index"] = afc_row.get("correct_index", "")
    is_correct = afc_row.get("is_correct")
    if is_correct is True:
        empty[f"{prefix}is_correct"] = 1
    elif is_correct is False:
        empty[f"{prefix}is_correct"] = 0
    else:
        empty[f"{prefix}is_correct"] = ""
    empty[f"{prefix}target_descriptor"] = afc_row.get("target_descriptor") or ""
    return empty


AFC_EXPORT_COLUMN_SUFFIXES = [
    "opt1",
    "opt2",
    "opt3",
    "choice_index",
    "choice_label",
    "correct_index",
    "is_correct",
    "target_descriptor",
]


def afc_export_column_names() -> List[str]:
    cols: List[str] = []
    for smell in ("A", "B"):
        for suffix in AFC_EXPORT_COLUMN_SUFFIXES:
            cols.append(f"afc_{smell}_{suffix}")
    return cols