#!/usr/bin/env python3
"""Renumber internal_02 pilot rows after facilitator/tablet refresh (trial_index + run_id)."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "aromagen" / "data"
RECOG_PATH = DATA / "pilot_recognition_times.jsonl"
RESP_PATH = DATA / "pilot_participant_responses.jsonl"
PARTICIPANT = "internal_02"
CANONICAL_RUN_ID = "run_1796421860038"


def load_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    if not path.exists():
        return rows
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = DATA / "backups" / f"pre_internal_02_repair_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(RECOG_PATH, backup_dir / RECOG_PATH.name)
    shutil.copy2(RESP_PATH, backup_dir / RESP_PATH.name)
    print("Backups →", backup_dir)

    rec_rows = load_jsonl(RECOG_PATH)
    target_trials = [r for r in rec_rows if r.get("participant_id") == PARTICIPANT]
    target_trials.sort(key=lambda r: int(r.get("ts") or 0))
    if len(target_trials) != 45:
        raise SystemExit(f"Expected 45 recognition rows for {PARTICIPANT}, got {len(target_trials)}")

    mapping: list[dict] = []
    trial_by_session: dict[str, int] = {}
    for new_idx, row in enumerate(target_trials):
        old = {
            "trial_index": row.get("trial_index"),
            "run_id": row.get("run_id"),
            "session_id": row.get("session_id"),
            "preset": row.get("preset"),
            "policy": row.get("policy"),
            "ts": row.get("ts"),
        }
        trial_by_session[str(row.get("session_id"))] = new_idx
        row["trial_index"] = new_idx
        row["run_id"] = CANONICAL_RUN_ID
        mapping.append({"new_trial_index": new_idx, **old})

    resp_rows = load_jsonl(RESP_PATH)
    events = [r for r in resp_rows if r.get("participant_id") == PARTICIPANT]
    events.sort(key=lambda r: int(r.get("ts") or 0))
    if len(events) != 180:
        raise SystemExit(f"Expected 180 response events for {PARTICIPANT}, got {len(events)}")
    chunks = [events[i : i + 4] for i in range(0, len(events), 4)]
    for i, chunk in enumerate(chunks):
        if len(chunk) != 4:
            raise SystemExit(f"Bad chunk {i} length {len(chunk)}")
        pat = [(c.get("event"), c.get("smell_key")) for c in chunk]
        if pat != [("recognize", "A"), ("afc", "A"), ("recognize", "B"), ("afc", "B")]:
            raise SystemExit(f"Bad chunk {i} pattern {pat}")
        for ev in chunk:
            ev["trial_index"] = i
            ev["run_id"] = CANONICAL_RUN_ID

    map_path = backup_dir / "internal_02_trial_index_mapping.json"
    map_path.write_text(json.dumps(mapping, indent=2), encoding="utf-8")

    write_jsonl(RECOG_PATH, rec_rows)
    write_jsonl(RESP_PATH, resp_rows)

    print(f"Updated {len(target_trials)} recognition rows and {len(events)} response events.")
    print(f"Canonical run_id: {CANONICAL_RUN_ID}")
    print(f"trial_index: 0 … {len(target_trials) - 1} by completion time (ts)")
    print("Mapping written to", map_path)


if __name__ == "__main__":
    main()