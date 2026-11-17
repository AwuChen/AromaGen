"""20/20/19 preliminary cut of the Final User Study trials CSV.

AI+RAG: FP1-21 except FP4 (7 trials).
Expert: FP22-41 (hold out FP42, the extra Expert session).
Vanilla: complete 12-trial sessions in FP43-64 (drop FP44; 48 and 49 have no rows).

Source: AromaGen Final User Study - Master Data - trials.csv
This file has no similarity or feedback columns. Do not invent those.
"""

from __future__ import annotations

import csv
import math
import re
from collections import defaultdict
from pathlib import Path

CSV_PATH = Path(__file__).with_name(
    "AromaGen Final User Study - Master Data - trials (1).csv"
)

DROP_EXPERT_EXTRA = {42}
DROP_INCOMPLETE = {4, 44}
DROP_NO_ROWS = {48, 49}


def fpnum(name: str) -> int | None:
    m = re.match(r"(?i)final participant\s+(\d+)$", (name or "").strip())
    return int(m.group(1)) if m else None


def to_int(s) -> int | None:
    try:
        return int(float(str(s).strip()))
    except (TypeError, ValueError):
        return None


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    phat = k / n
    denom = 1 + z * z / n
    center = (phat + z * z / (2 * n)) / denom
    half = z * math.sqrt((phat * (1 - phat) + z * z / (4 * n)) / n) / denom
    return center - half, center + half


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def sd(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return None
    m = sum(xs) / len(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def pearson(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 3:
        return None
    mx = sum(p[0] for p in pairs) / len(pairs)
    my = sum(p[1] for p in pairs) / len(pairs)
    num = sum((p[0] - mx) * (p[1] - my) for p in pairs)
    dx = math.sqrt(sum((p[0] - mx) ** 2 for p in pairs))
    dy = math.sqrt(sum((p[1] - my) ** 2 for p in pairs))
    if dx == 0 or dy == 0:
        return None
    return num / (dx * dy)


def condition(n: int | None, counts: dict[int, int]) -> str | None:
    if n is None or counts.get(n, 0) < 12:
        return None
    if 1 <= n <= 21 and n not in DROP_INCOMPLETE:
        return "AI+RAG"
    if 22 <= n <= 42 and n not in DROP_EXPERT_EXTRA:
        return "Expert"
    if 43 <= n <= 65 and n not in DROP_INCOMPLETE and n not in DROP_NO_ROWS:
        return "Vanilla"
    return None


def load_trials(path: Path = CSV_PATH):
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    counts: dict[int, int] = defaultdict(int)
    for r in rows:
        n = fpnum(r["participant_name"])
        if n:
            counts[n] += 1
    kept = []
    for r in rows:
        n = fpnum(r["participant_name"])
        c = condition(n, counts)
        if not c:
            continue
        kept.append(
            {
                "fp": n,
                "cond": c,
                "target": r["target"],
                "cluster": r["cluster"],
                "correct": str(r["is_correct"]).strip().upper() == "TRUE",
                "fam": to_int(r["familiarity_1to7"]),
                "conf": to_int(r["confidence_1to7"]),
            }
        )
    return kept


def acc(trials):
    n = len(trials)
    k = sum(1 for t in trials if t["correct"])
    lo, hi = wilson(k, n)
    return {
        "n_part": len({t["fp"] for t in trials}),
        "n_trials": n,
        "k": k,
        "acc": k / n,
        "wilson_lo": lo,
        "wilson_hi": hi,
        "conf_m": mean([t["conf"] for t in trials]),
        "fam_m": mean([t["fam"] for t in trials]),
        "r_conf": pearson(
            [t["conf"] for t in trials],
            [1.0 if t["correct"] else 0.0 for t in trials],
        ),
        "r_fam": pearson(
            [t["fam"] for t in trials],
            [1.0 if t["correct"] else 0.0 for t in trials],
        ),
    }


def combined_conf_fam(trials):
    """Analyst method: rescale 1-7 to 0-1, average the two, then mean over trials."""
    scores = []
    for t in trials:
        if t["conf"] is None or t["fam"] is None:
            continue
        scores.append(0.5 * ((t["conf"] - 1) / 6 + (t["fam"] - 1) / 6))
    return mean(scores)


FEEDBACK_CANDIDATES = [
    Path(__file__).with_name("AromaGen Final User Study - Master Data - feedback (1).csv"),
    Path(__file__).with_name("feedback.csv"),
]


def load_feedback():
    for path in FEEDBACK_CANDIDATES:
        if path.exists():
            with path.open(newline="", encoding="utf-8") as f:
                return path, list(csv.DictReader(f))
    return None, []


def refinement(trials, feedback_rows):
    """Analyst method: trial went past round 0; sim at round 0 vs last round."""
    counts = defaultdict(int)
    for t in trials:
        counts[t["fp"]] += 1

    def row_fp(r):
        return fpnum(r.get("participant_name") or "")

    def row_cond(r):
        return condition(row_fp(r), counts)

    by_trial = defaultdict(list)
    for r in feedback_rows:
        c = row_cond(r)
        if not c:
            continue
        key = (c, row_fp(r), str(r.get("trial_index") or "").strip())
        rnd = to_int(r.get("round_number"))
        sim = to_int(r.get("similarity_rating"))
        if rnd is None:
            continue
        by_trial[key].append((rnd, sim))

    out = {}
    for c in ["AI+RAG", "Expert", "Vanilla"]:
        keys = [k for k in by_trial if k[0] == c]
        n_trials_cut = sum(1 for t in trials if t["cond"] == c)
        n_with_fb = len(keys)
        past0 = sum(1 for k in keys if max(x[0] for x in by_trial[k]) > 0)
        s0, sf = [], []
        for k in keys:
            rounds = sorted(by_trial[k], key=lambda x: x[0])
            if rounds[0][1] is not None:
                s0.append(rounds[0][1])
            if rounds[-1][1] is not None:
                sf.append(rounds[-1][1])
        out[c] = {
            "n_cut_trials": n_trials_cut,
            "n_with_feedback_rows": n_with_fb,
            "n_past_round0": past0,
            "pct_past_round0": past0 / n_with_fb if n_with_fb else None,
            "sim_t0": mean(s0),
            "sim_final": mean(sf),
        }
    return out


def main():
    trials = load_trials()
    conds = ["AI+RAG", "Expert", "Vanilla"]
    print("Cut: 20/20/19 (drop FP4, FP42, FP44; 48 and 49 absent)")
    print(f"Source: {CSV_PATH.name}")
    print()
    print("=== 1. Accuracy (is_correct) ===")
    for c in ["All"] + conds:
        ts = trials if c == "All" else [t for t in trials if t["cond"] == c]
        a = acc(ts)
        print(
            f"{c:8} N={a['n_part']:2d}  {a['k']}/{a['n_trials']}  "
            f"{a['acc']*100:.1f}%  Wilson {a['wilson_lo']*100:.1f}–{a['wilson_hi']*100:.1f}"
        )
    print()
    print("=== 2. Confidence / familiarity (analyst method) ===")
    for c in conds:
        ts = [t for t in trials if t["cond"] == c]
        a = acc(ts)
        print(
            f"{c:8} combined={combined_conf_fam(ts):.2f}  "
            f"conf={a['conf_m']:.2f}/7  fam={a['fam_m']:.2f}/7  "
            f"r(conf,correct)={a['r_conf']:.2f}  r(fam,correct)={a['r_fam']:.2f}"
        )
    print()
    print("=== 3. Refinement (needs feedback sheet) ===")
    path, fb = load_feedback()
    if not fb:
        print(
            "Missing. Export the Master Data tab named `feedback` as CSV next to "
            "the trials file (AromaGen Final User Study - Master Data - feedback.csv)."
        )
        return
    print(f"Source: {path.name}  rows={len(fb)}")
    for c, d in refinement(trials, fb).items():
        pct = (
            f"{d['pct_past_round0']*100:.0f}%"
            if d["pct_past_round0"] is not None
            else "—"
        )
        print(
            f"{c:8} past round 0: {d['n_past_round0']}/{d['n_with_feedback_rows']} "
            f"({pct})  sim t0={d['sim_t0']:.2f}  sim final={d['sim_final']:.2f}  "
            f"cut trials={d['n_cut_trials']}"
        )


if __name__ == "__main__":
    main()
