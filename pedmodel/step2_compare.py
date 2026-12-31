"""Phase 5 step 2: paired comparison of entry replays (same crossings, same seeds), PROTOCOL scoring amendment 2026-11-23.
Primary outcome: far-lane entry time error. Incomplete runs are split into "no far-lane entry" and "far-lane entry but
no far-curb crossing" (the far-lane deadlock). Paired differences in absolute error are run by run against a reference,
with a 95 % bootstrap interval over crossings (2,000 resamples, seed 2026). One-stage and two-stage are reported
separately; PET is a diagnostic only.

  py -3.12 pedmodel/step2_compare.py --ref local=<dir> --runs beijing=<dir> fitted=<dir> ... --out <file.md>
"""
import argparse
import os

import numpy as np
import pandas as pd

KEY = ["episode_id", "seed"]


def load(d):
    D = pd.read_csv(os.path.join(d, "runs.csv"))
    D["far_lane"] = D.sim_t_far.notna(); D["far_curb"] = D.sim_cross_s.notna()
    D["abs_far"] = D.sim_t_far_err.abs(); D["abs_cross"] = D.cross_err.abs()
    return D


def groups(D):
    return (("one-stage", ~D.obs_two_stage.astype(bool)), ("  one-stage, encounter", ~D.obs_two_stage.astype(bool) & D.encounter.astype(bool)),
            ("  one-stage, unobstructed", ~D.obs_two_stage.astype(bool) & ~D.encounter.astype(bool)), ("two-stage", D.obs_two_stage.astype(bool)))


def boot(diff, eids, B=2000, seed=2026):
    """median over runs of the per-run difference; CI by resampling crossings"""
    d = pd.DataFrame({"e": eids, "d": diff}).dropna()
    if not len(d):
        return np.nan, np.nan, np.nan
    by = [g.d.to_numpy() for _, g in d.groupby("e")]; rng = np.random.default_rng(seed); n = len(by)
    est = float(np.mean(d.d))
    bs = [np.mean(np.concatenate([by[i] for i in rng.integers(0, n, n)])) for _ in range(B)]
    return est, float(np.quantile(bs, .025)), float(np.quantile(bs, .975))


def summary(name, D):
    rows = []
    for g, m in groups(D):
        d = D[m]; v = d.sim_t_far_err.dropna(); c = d.cross_err.dropna()
        rows.append(f"| {name} | {g} | {d.episode_id.nunique()} | {len(d)} | {int((~d.far_lane).sum())} | {int((d.far_lane & ~d.far_curb).sum())} | "
                    f"{v.median():.2f} | {v.abs().median():.2f} | {v.quantile(.1):.1f} / {v.quantile(.9):.1f} | {np.mean(v.abs() <= 2):.1%} | "
                    f"{c.median():.2f} | {c.abs().median():.2f} | {d.pos_rmse_m.median():.2f} | {d.speed_rmse.median():.3f} | "
                    f"{np.mean(d.sim_min_pet[d.far_curb] < 1.5):.1%} |")
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ref", required=True); ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out", required=True); a = ap.parse_args()
    rn, rd = a.ref.split("=", 1); R = load(rd); runs = [(n, load(d)) for n, d in (s.split("=", 1) for s in a.runs)]
    md = ["Errors are simulated - recorded, seconds. Far-lane entry = crossing the far median edge (primary outcome).", "",
          "| replay | crossings | n | runs | no far-lane entry | far lane, no far curb | far-lane err median | abs median | p10 / p90 | within 2 s | "
          "curb-to-curb err median | abs median | position RMSE m | speed RMSE m/s | sim PET < 1.5 s (diag.) |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    md += summary(rn, R)
    for n, D in runs:
        md += summary(n, D)
    md += ["", f"Paired against `{rn}` (same crossing and seed): mean over runs of |error| in this replay minus |error| in `{rn}`; "
           "negative = this replay is closer to the recording. 95 % interval: bootstrap over crossings. Runs missing the outcome in "
           "either replay are left out of that row (count shown).", "",
           "| replay | crossings | far-lane entry: paired runs | mean diff s | 95 % CI | curb-to-curb: paired runs | mean diff s | 95 % CI | "
           "position RMSE: mean diff m | 95 % CI |", "|---|---|---|---|---|---|---|---|---|---|"]
    for n, D in runs:
        J = R.merge(D, on=KEY, suffixes=("_r", "_x"))
        assert (J.obs_t_far_r.fillna(-1) == J.obs_t_far_x.fillna(-1)).all(), "recorded values differ between replays"
        for g, m in groups(J.rename(columns={"obs_two_stage_r": "obs_two_stage", "encounter_r": "encounter"})):
            j = J[m]
            fa = j.abs_far_x - j.abs_far_r; cc = j.abs_cross_x - j.abs_cross_r; pr = j.pos_rmse_m_x - j.pos_rmse_m_r
            e1, l1, h1 = boot(fa, j.episode_id); e2, l2, h2 = boot(cc, j.episode_id); e3, l3, h3 = boot(pr, j.episode_id)
            md.append(f"| {n} | {g} | {int(fa.notna().sum())} | {e1:+.2f} | {l1:+.2f} to {h1:+.2f} | {int(cc.notna().sum())} | {e2:+.2f} | "
                      f"{l2:+.2f} to {h2:+.2f} | {e3:+.2f} | {l3:+.2f} to {h3:+.2f} |")
    open(a.out, "w", encoding="utf-8").write("\n".join(md) + "\n"); print("\n".join(md))


if __name__ == "__main__":
    main()
