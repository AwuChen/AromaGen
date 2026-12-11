#!/usr/bin/env python3
"""Export KV pilot recognition JSONL to CSV (Excel) and optional .xlsx if openpyxl is installed."""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from aromagen.agents.pilot_recognition_store import (  # noqa: E402
    EXPORT_COLUMNS,
    STORE_PATH,
    enrich_trial_row_with_afc,
    load_trials,
)
from aromagen.agents.pilot_afc_store import index_afc_by_trial_smell  # noqa: E402

COLUMNS = list(EXPORT_COLUMNS) + ["recorded_at_utc"]


def rows_for_export(trials: list, afc_index: dict) -> list:
    out = []
    from datetime import datetime, timezone

    for row in trials:
        merged = enrich_trial_row_with_afc(row, afc_index)
        ts = merged.get("ts")
        recorded = ""
        if ts:
            try:
                recorded = datetime.fromtimestamp(int(ts) / 1000.0, tz=timezone.utc).isoformat()
            except (TypeError, ValueError, OSError):
                recorded = str(ts)
        line = {k: merged.get(k, "") for k in COLUMNS}
        if not line.get("recorded_at_utc"):
            line["recorded_at_utc"] = recorded
        out.append(line)
    return out


def write_csv(path: Path, trials: list, afc_index: dict) -> None:
    rows = rows_for_export(trials, afc_index)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def write_xlsx(path: Path, trials: list, afc_index: dict) -> bool:
    try:
        from openpyxl import Workbook
    except ImportError:
        return False
    from aromagen.agents.pilot_afc_store import load_afc_events  # noqa: E402

    rows = rows_for_export(trials, afc_index)
    wb = Workbook()
    ws = wb.active
    ws.title = "pilot_trials"
    ws.append(COLUMNS)
    for row in rows:
        ws.append([row.get(c, "") for c in COLUMNS])
    afc_rows = load_afc_events()
    if afc_rows:
        ws2 = wb.create_sheet("afc_responses")
        afc_cols = [
            "participant_id",
            "run_id",
            "trial_index",
            "smell_key",
            "target_descriptor",
            "navigation_tier",
            "emission_policy",
            "opt1",
            "opt2",
            "opt3",
            "choice_index",
            "choice_label",
            "correct_index",
            "is_correct",
            "ts",
        ]
        ws2.append(afc_cols)
        for ev in afc_rows:
            opts = ev.get("options") or []
            ws2.append(
                [
                    ev.get("participant_id", ""),
                    ev.get("run_id", ""),
                    ev.get("trial_index", ""),
                    ev.get("smell_key", ""),
                    ev.get("target_descriptor", ""),
                    ev.get("navigation_tier", ""),
                    ev.get("emission_policy", ""),
                    opts[0] if len(opts) > 0 else "",
                    opts[1] if len(opts) > 1 else "",
                    opts[2] if len(opts) > 2 else "",
                    ev.get("choice_index", ""),
                    ev.get("choice_label", ""),
                    ev.get("correct_index", ""),
                    1 if ev.get("is_correct") is True else (0 if ev.get("is_correct") is False else ""),
                    ev.get("ts", ""),
                ]
            )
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
    afc_index = index_afc_by_trial_smell()
    csv_path = args.out_dir / "pilot_recognition_times.csv"
    xlsx_path = args.out_dir / "pilot_recognition_times.xlsx"
    write_csv(csv_path, trials, afc_index)
    print("Wrote", len(trials), "rows →", csv_path)
    if write_xlsx(xlsx_path, trials, afc_index):
        print("Wrote", xlsx_path)
    else:
        print("openpyxl not installed — open the CSV in Excel or: pip install openpyxl")


if __name__ == "__main__":
    main()