#!/usr/bin/env python3
"""Drop sandbox participant rows from pilot JSONL logs (charts + export)."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "aromagen" / "data"

# Normalized: lowercase, no underscores
REMOVE_NORMALIZED = frozenset({"test", "test02", "test4", "test5", "int01"})


def normalize_participant_id(pid: str) -> str:
    return (pid or "").strip().lower().replace("_", "")


def should_remove(row: dict) -> bool:
    return normalize_participant_id(str(row.get("participant_id") or "")) in REMOVE_NORMALIZED


def prune_file(path: Path) -> tuple[int, int]:
    rows: list[dict] = []
    removed = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        if should_remove(row):
            removed += 1
            continue
        rows.append(row)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return len(rows), removed


def main() -> None:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup_dir = DATA / "backups" / f"pre_prune_test_participants_{ts}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    targets = [
        DATA / "pilot_recognition_times.jsonl",
        DATA / "pilot_participant_responses.jsonl",
    ]
    for path in targets:
        if path.exists():
            shutil.copy2(path, backup_dir / path.name)
    print("Backups →", backup_dir)
    for path in targets:
        if not path.exists():
            print(path.name, "missing — skip")
            continue
        kept, removed = prune_file(path)
        print(f"{path.name}: removed {removed}, kept {kept}")


if __name__ == "__main__":
    main()