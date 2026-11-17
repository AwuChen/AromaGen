"""Export the unlocked 20/20/19 cut as tidy CSVs for mixed models."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from prelim_2019_cut import condition, fpnum, load_feedback, load_trials, to_int

OUT = Path(__file__).parent


def main():
    trials = load_trials()
    _, fb = load_feedback()
    counts = defaultdict(int)
    for t in trials:
        counts[t["fp"]] += 1

    by = defaultdict(list)
    for r in fb:
        n = fpnum(r.get("participant_name") or "")
        c = condition(n, counts)
        if not c:
            continue
        key = (c, n, str(r.get("trial_index") or "").strip())
        by[key].append(
            {
                "round": to_int(r.get("round_number")),
                "sim": to_int(r.get("similarity_rating")),
                "target": r.get("target"),
            }
        )

    acc_path = OUT / "cut_2019_accuracy.csv"
    sim_path = OUT / "cut_2019_similarity_long.csv"
    with acc_path.open("w", encoding="utf-8") as fa, sim_path.open(
        "w", encoding="utf-8"
    ) as fs:
        fa.write("fp,cond,target,cluster,correct,fam,conf,sim_t0,sim_final,refined\n")
        fs.write("fp,cond,target,cluster,time,similarity,refined\n")
        for t in trials:
            # match feedback by fp + we don't have trial_index on trials dict
            # join by fp+target (one target per person)
            keys = [k for k in by if k[0] == t["cond"] and k[1] == t["fp"]]
            # pick the row whose target matches
            chosen = None
            for k in keys:
                rounds = sorted(
                    [x for x in by[k] if x["round"] is not None],
                    key=lambda x: x["round"],
                )
                if not rounds:
                    continue
                if (rounds[0].get("target") or "") == t["target"]:
                    chosen = rounds
                    break
            sim0 = simf = None
            refined = 0
            if chosen:
                sim0 = chosen[0]["sim"]
                simf = chosen[-1]["sim"]
                refined = int(chosen[-1]["round"] > 0)
            fa.write(
                f"{t['fp']},{t['cond']},{_csv(t['target'])},{_csv(t['cluster'])},"
                f"{int(t['correct'])},{t['fam']},{t['conf']},{sim0},{simf},{refined}\n"
            )
            if sim0 is not None:
                fs.write(
                    f"{t['fp']},{t['cond']},{_csv(t['target'])},{_csv(t['cluster'])},"
                    f"t0,{sim0},{refined}\n"
                )
            if t["cond"] != "Vanilla" and simf is not None:
                fs.write(
                    f"{t['fp']},{t['cond']},{_csv(t['target'])},{_csv(t['cluster'])},"
                    f"final,{simf},{refined}\n"
                )

    print("wrote", acc_path.name, sim_path.name)


def _csv(s: str) -> str:
    s = s.replace('"', '""')
    if any(c in s for c in ",\n\""):
        return f'"{s}"'
    return s


if __name__ == "__main__":
    main()
