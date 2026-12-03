#!/usr/bin/env python3
"""Export KV pilot recognition JSONL to CSV (Excel) and optional .xlsx if openpyxl is installed."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aromagen.agents.pilot_recognition_store import STORE_PATH, load_trials  # noqa: E402

COLUMNS = [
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
    "recorded_at_utc",
    "ts",
]


def rows_for_export(trials: list) -> list:
    out = []
    for row in trials:
        from datetime import datetime, timezone

        ts = row.get("ts")
        recorded = ""
        if ts:
            try:
                recorded = datetime.fromtimestamp(int(ts) / 1000.0, tz=timezone.utc).isoformat()
            except (TypeError, ValueError, OSError):
                recorded = str(ts)
        out.append({k: row.get(k, "") for k in COLUMNS})
        if not out[-1].get("recorded_at_utc"):
            out[-1]["recorded_at_utc"] = recorded
    return out


def write_csv(path: Path, trials: list) -> None:
    rows = rows_for_export(trials)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(path: Path, trials: list) -> bool:
    try:
        from openpyxl import Workbook
    except ImportError:
        return False
    rows = rows_for_export(trials)
    wb = Workbook()
    ws = wb.active
    ws.title = "pilot_trials"
    ws.append(COLUMNS)
    for row in rows:
        ws.append([row.get(c, "") for c in COLUMNS])
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="Export pilot recognition times for analysis")
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=ROOT / "aromagen" / "data" / "exports",
    )
    args = parser.parse_args()
    trials = load_trials()
    if not trials:
        print("No rows in", STORE_PATH)
        return
    csv_path = args.out_dir / "pilot_recognition_times.csv"
    xlsx_path = args.out_dir / "pilot_recognition_times.xlsx"
    write_csv(csv_path, trials)
    print("Wrote", len(trials), "rows →", csv_path)
    if write_xlsx(xlsx_path, trials):
        print("Wrote", xlsx_path)
    else:
        print("openpyxl not installed — open the CSV in Excel or: pip install openpyxl")


if __name__ == "__main__":
    main()