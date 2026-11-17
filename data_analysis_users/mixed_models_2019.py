"""Unlocked 20/20/19 mixed / clustered tests.

Not CHI-final. N is not locked.

RQ1/RQ2 accuracy: GEE binomial, exchangeable, cluster = participant.
  Two-RE glmer (participant + target) needs R lme4, which is not installed.
RQ2/RQ3 similarity: linear mixed (statsmodels MixedLM) = the paper's
  stated fallback for the ordinal model.
Secondary: GEE with familiarity; MixedLM of confidence on correctness.
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.genmod.cov_struct import Exchangeable

HERE = Path(__file__).parent
LOGIT_CHANCE = math.log((1 / 3) / (2 / 3))  # qlogis(1/3)


def wald(est, se, null=0.0):
    z = (est - null) / se
    p = 2 * (1 - 0.5 * (1 + math.erf(abs(z) / math.sqrt(2))))
    return z, p


def gee_binom(formula, df, groups="fp"):
    return smf.gee(
        formula,
        groups=groups,
        data=df,
        family=sm.families.Binomial(),
        cov_struct=Exchangeable(),
    ).fit()


def print_gee(res, title):
    print(f"\n==== {title} ====")
    print(res.summary())


def main():
    acc = pd.read_csv(HERE / "cut_2019_accuracy.csv")
    long = pd.read_csv(HERE / "cut_2019_similarity_long.csv")
    acc["cond"] = pd.Categorical(acc["cond"], ["AI+RAG", "Expert", "Vanilla"])
    long["cond"] = pd.Categorical(long["cond"], ["AI+RAG", "Expert", "Vanilla"])
    long["time"] = pd.Categorical(long["time"], ["t0", "final"])

    print("UNLOCKED 20/20/19")
    print(f"N people={acc.fp.nunique()}  trials={len(acc)}")
    print(f"logit(1/3)={LOGIT_CHANCE:.4f}")
    print("Accuracy models: GEE binomial, cluster=participant (not two-RE glmer).")
    print("Similarity models: linear MixedLM, random intercept for participant.")

    # RQ1 overall
    m1 = gee_binom("correct ~ 1", acc)
    print_gee(m1, "RQ1 intercept-only GEE vs chance 1/3")
    b0 = float(m1.params["Intercept"])
    se0 = float(m1.bse["Intercept"])
    z, p = wald(b0, se0, LOGIT_CHANCE)
    print(
        f"Overall intercept={b0:.3f}  implied p={1/(1+math.exp(-b0)):.3f}  "
        f"vs logit(1/3) z={z:.2f} p={p:.4g}"
    )

    print("\nRQ1 per arm (same GEE):")
    for c in ["AI+RAG", "Expert", "Vanilla"]:
        d = acc[acc.cond == c]
        m = gee_binom("correct ~ 1", d)
        b = float(m.params["Intercept"])
        se = float(m.bse["Intercept"])
        z, p = wald(b, se, LOGIT_CHANCE)
        print(
            f"  {c:8} n={len(d)}  p_hat={1/(1+math.exp(-b)):.3f}  "
            f"z={z:.2f} p={p:.4g}"
        )

    # RQ2
    m2 = gee_binom("correct ~ C(cond, Treatment('AI+RAG'))", acc)
    print_gee(m2, "RQ2 accuracy ~ condition (GEE, ref=AI+RAG)")
    names = list(m2.params.index)
    for name in names:
        est, se = float(m2.params[name]), float(m2.bse[name])
        z, p = wald(est, se, 0 if name != "Intercept" else LOGIT_CHANCE)
        extra = "  [vs chance]" if name == "Intercept" else ""
        print(f"  {name:40} est={est:7.3f}  z={z:6.2f} p={p:.4g}{extra}")

    # pairwise via 3 two-group GEEs (same family)
    print("\nRQ2 pairwise GEE (unadjusted, then Holm):")
    pairs = [("AI+RAG", "Expert"), ("AI+RAG", "Vanilla"), ("Expert", "Vanilla")]
    raw = []
    for a, b in pairs:
        d = acc[acc.cond.isin([a, b])].copy()
        d["cond"] = pd.Categorical(d["cond"], [a, b])
        m = gee_binom("correct ~ C(cond, Treatment)", d)
        # second level vs first
        key = [k for k in m.params.index if k != "Intercept"][0]
        est, se = float(m.params[key]), float(m.bse[key])
        z, p = wald(est, se, 0)
        raw.append((f"{b} vs {a}", est, z, p))
    ps = [x[3] for x in raw]
    order = np.argsort(ps)
    holm = [None] * 3
    mtest = 3
    for rank, i in enumerate(order):
        holm[i] = min(1.0, ps[i] * (mtest - rank))
    for i, (lab, est, z, p) in enumerate(raw):
        print(
            f"  {lab:22} logit={est:7.3f}  OR={math.exp(est):.3f}  "
            f"z={z:.2f} p={p:.4g}  Holm p={holm[i]:.4g}"
        )

    # RQ2 similarity t0
    t0 = long[long.time == "t0"].copy()
    md = smf.mixedlm(
        "similarity ~ C(cond, Treatment('AI+RAG'))", t0, groups=t0["fp"]
    )
    m_sim = md.fit(reml=True)
    print("\n==== RQ2 similarity t0 linear MixedLM (participant RE) ====")
    print(m_sim.summary())

    print("\nRQ2 similarity pairwise MixedLM (unadj / Holm):")
    raw = []
    for a, b in pairs:
        d = t0[t0.cond.isin([a, b])].copy()
        d["cond"] = pd.Categorical(d["cond"], [a, b])
        m = smf.mixedlm("similarity ~ C(cond, Treatment)", d, groups=d["fp"]).fit()
        key = [k for k in m.params.index if k.startswith("C(")][0]
        est, se = float(m.params[key]), float(m.bse[key])
        z, p = wald(est, se, 0)
        raw.append((f"{b} vs {a}", est, z, p))
    ps = [x[3] for x in raw]
    order = np.argsort(ps)
    holm = [None] * 3
    for rank, i in enumerate(order):
        holm[i] = min(1.0, ps[i] * (3 - rank))
    for i, (lab, est, z, p) in enumerate(raw):
        print(f"  {lab:22} Δ={est:6.3f}  z={z:.2f} p={p:.4g}  Holm p={holm[i]:.4g}")

    # RQ3: cond is between-person so MixedLM(time*cond | fp) is singular.
    # GEE gaussian, cluster=participant. Per-arm MixedLM for the simple effect.
    ba = long[long.cond != "Vanilla"].copy()
    ba["cond"] = ba["cond"].cat.remove_unused_categories()
    m3 = smf.gee(
        "similarity ~ C(time, Treatment('t0')) * C(cond, Treatment('AI+RAG'))",
        groups="fp",
        data=ba,
        family=sm.families.Gaussian(),
        cov_struct=Exchangeable(),
    ).fit()
    print("\n==== RQ3 time * cond GEE (all trials, final=t0 if unrefined) ====")
    print(m3.summary())

    print("\nRQ3 simple Before/After by arm (all trials, MixedLM):")
    for c in ["AI+RAG", "Expert"]:
        d = ba[ba.cond == c]
        m = smf.mixedlm(
            "similarity ~ C(time, Treatment('t0'))", d, groups=d["fp"]
        ).fit()
        key = [k for k in m.params.index if k.startswith("C(")][0]
        est, se = float(m.params[key]), float(m.bse[key])
        z, p = wald(est, se, 0)
        print(f"  {c:8} Δ={est:6.3f}  z={z:.2f} p={p:.4g}")

    ba_r = ba[ba.refined == 1]
    print("\nRQ3 refined-only Before/After (MixedLM):")
    for c in ["AI+RAG", "Expert"]:
        d = ba_r[ba_r.cond == c]
        m = smf.mixedlm(
            "similarity ~ C(time, Treatment('t0'))", d, groups=d["fp"]
        ).fit()
        key = [k for k in m.params.index if k.startswith("C(")][0]
        est, se = float(m.params[key]), float(m.bse[key])
        z, p = wald(est, se, 0)
        print(f"  {c:8} n_rows={len(d)}  Δ={est:6.3f}  z={z:.2f} p={p:.4g}")

    # Secondary familiarity
    m_fam = gee_binom("correct ~ C(cond, Treatment('AI+RAG')) + fam", acc)
    print("\n==== Secondary: familiarity covariate (GEE) ====")
    print(
        f"  fam est={m_fam.params['fam']:.4f}  "
        f"p={wald(float(m_fam.params['fam']), float(m_fam.bse['fam']))[1]:.4g}"
    )

    m_conf = smf.mixedlm(
        "conf ~ correct + C(cond, Treatment('AI+RAG'))", acc, groups=acc["fp"]
    ).fit()
    print("\n==== Secondary: confidence ~ correctness (MixedLM) ====")
    print(
        f"  correct est={m_conf.params['correct']:.3f}  "
        f"p={wald(float(m_conf.params['correct']), float(m_conf.bse['correct']))[1]:.4g}"
    )

    # cluster omnibus via GEE score / Wald on cluster dummies
    m_cl = gee_binom("correct ~ C(cond, Treatment('AI+RAG')) + C(cluster)", acc)
    cl_names = [n for n in m_cl.params.index if n.startswith("C(cluster)")]
    # Wald joint
    if cl_names:
        b = m_cl.params[cl_names]
        cov = m_cl.cov_params().loc[cl_names, cl_names]
        w = float(b.T @ np.linalg.inv(cov.values) @ b)
        from scipy.stats import chi2

        df = len(cl_names)
        p = float(chi2.sf(w, df))
        print(f"\n==== Secondary: cluster omnibus Wald χ²({df})={w:.2f} p={p:.4g} ====")

    print("\nDONE. Unlocked N. Re-run after the extra Vanilla session.")
    print("Upgrade path: install R lme4 for participant+target glmer/clmm.")


if __name__ == "__main__":
    main()
