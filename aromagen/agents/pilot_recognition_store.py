"""On-disk recognition-time rows for the KV pilot chart (survives browser cache clears)."""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Dict, List

from .pilot_afc_store import afc_export_column_names, afc_fields_for_smell, index_afc_by_trial_smell
from .settings import DATA_ROOT

STORE_PATH = DATA_ROOT / "pilot_recognition_times.jsonl"
_lock = threading.Lock()


def _row_key(row: Dict[str, Any]) -> str:
    return "|".join(
        [
            str(row.get("participant_id") or ""),
            str(row.get("run_id") or ""),
            str(row.get("trial_index") if row.get("trial_index") is not None else ""),
            str(row.get("tier") or ""),
            str(row.get("policy") or ""),
            str(row.get("preset") or ""),
            str(row.get("tA_s")),
            str(row.get("tB_s")),
            str(row.get("ts")),
        ]
    )


def load_trials() -> List[Dict[str, Any]]:
    if not STORE_PATH.exists():
        return []
    rows: List[Dict[str, Any]] = []
    with _lock:
        text = STORE_PATH.read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(row, dict):
            rows.append(row)
    return rows


def append_trial(row: Dict[str, Any]) -> bool:
    """Append one trial. Returns False if an identical row is already stored."""
    key = _row_key(row)
    with _lock:
        existing = set()
        if STORE_PATH.exists():
            for line in STORE_PATH.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    prev = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(prev, dict):
                    existing.add(_row_key(prev))
        if key in existing:
            return False
        STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with STORE_PATH.open("a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return True


def clear_trials() -> None:
    with _lock:
        if STORE_PATH.exists():
            STORE_PATH.unlink()


EXPORT_COLUMNS = [
    "participant_id",
    "run_id",
    "trial_index",
    "tier",
    "policy",
    "preset",
    "descriptor_a",
    "descriptor_b",
    "tA_s",
    "tB_s",
    "rest_before_s",
    "clearance_s",
    "mask_agent",
    "session_id",
    "ts",
] + afc_export_column_names()


def enrich_trial_row_with_afc(row: Dict[str, Any], afc_index: Dict[tuple, Dict[str, Any]]) -> Dict[str, Any]:
    base = (
        str(row.get("participant_id") or ""),
        str(row.get("run_id") or ""),
        int(row.get("trial_index") if row.get("trial_index") is not None else -1),
    )
    out = dict(row)
    for smell in ("A", "B"):
        ev = afc_index.get((*base, smell))
        out.update(afc_fields_for_smell(ev, smell))
    return out


def export_trials_csv() -> str:
    """UTF-8 BOM CSV for Excel (recognition times + 3-AFC options/choice/accuracy)."""
    import csv
    from io import StringIO

    trials = load_trials()
    afc_index = index_afc_by_trial_smell()
    rows = [enrich_trial_row_with_afc(t, afc_index) for t in trials]
    buf = StringIO()
    writer = csv.DictWriter(buf, fieldnames=EXPORT_COLUMNS, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in EXPORT_COLUMNS})
    return "\ufeff" + buf.getvalue()