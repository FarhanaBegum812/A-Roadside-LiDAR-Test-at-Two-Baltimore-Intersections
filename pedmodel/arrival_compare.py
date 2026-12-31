"""Arrival decision test scoring (PROTOCOL "Arrival decision test", detailed rules 2026-11-24).
Primary: |curb entry time error| over all crossings with a recorded curb decision (red arrivals in the step 1 table,
side entries out), paired B1 vs B0 (mean per-run difference, 95 % bootstrap over crossings). Then by simulation start
outside / inside the 4 m zone; within 2 s; error quantiles; entry stage shares; no simulated curb wait among recorded
first-decision go vs recorded waiters.

  py -3.12 pedmodel/arrival_compare.py --b0 <dir> --b1 <dir> --fit <phase5_arrival dir> --out <file.md>
"""
import argparse
import os

import numpy as np
import pandas as pd

from step2_compare import KEY, boot

LABELS = ["P green", "after X, before P", "after P, before X", "X green"]


def load(d, dec):
    D = pd.read_csv(os.path.join(d, "runs.csv"))
    D = D[~D.side_entry.astype(bool) & D.episode_id.isin(dec.index)].copy()
    D["abs_in"] = D.sim_t_in_err.abs(); D["outside"] = D.start_prog_m <= -4.0
    D["first_go"] = D.episode_id.map(dec.go).astype(int); D["no_wait"] = D.sim_waited_s < 0.5
    return D


def strata(D):
    return (("all crossings with a curb decision", np.ones(len(D), bool)), ("simulation starts outside the zone", D.outside.values),
            ("simulation starts inside the zone", ~D.outside.values))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--b0", required=True); ap.add_argument("--b1", required=True)
    ap.add_argument("--fit", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
    dec = pd.read_csv(os.path.join(a.fit, "decisions.csv")); dec = dec[dec.k == 0].set_index("episode_id")
    arms = [("B0 local + cue", load(a.b0, dec)), ("B1 arrival + waiting", load(a.b1, dec))]
    R = arms[0][1]; o = R.drop_duplicates("episode_id")
    md = [f"{o.episode_id.nunique()} crossings with a recorded curb decision x {R.seed.nunique()} seeds (side entries out); "
          f"simulation starts outside the zone for {o.outside.mean():.1%} of them. Errors simulated - recorded, s.", "",
          "| arm | group | runs | did not enter | curb entry err median | abs median | p10 / p90 | within 2 s | far-lane err abs median | position RMSE m |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for n, D in arms:
        for g, m in strata(D):
            d = D[m]; v = d.sim_t_in_err.dropna()
            md.append(f"| {n} | {g} | {len(d)} | {int(d.sim_t_in.isna().sum())} | {v.median():.2f} | {v.abs().median():.2f} | "
                      f"{v.quantile(.1):.1f} / {v.quantile(.9):.1f} | {np.mean(v.abs() <= 2):.1%} | {d.sim_t_far_err.abs().median():.2f} | "
                      f"{d.pos_rmse_m.median():.2f} |")
    J = arms[0][1].merge(arms[1][1], on=KEY, suffixes=("_r", "_x"))
    assert (J.obs_t_in_r == J.obs_t_in_x).all() and len(J) == len(arms[0][1]) == len(arms[1][1])
    J["outside"] = J.outside_r
    md += ["", "Paired B1 - B0: mean over runs of |error| (negative = B1 closer to the recording); 95 % bootstrap over crossings.", "",
           "| group | runs | curb entry: mean diff s | 95 % CI | far-lane entry: mean diff s | 95 % CI | position RMSE diff m | 95 % CI |",
           "|---|---|---|---|---|---|---|---|"]
    for g, m in strata(J):
        j = J[m]
        r1 = boot(j.abs_in_x - j.abs_in_r, j.episode_id)
        r2 = boot(j.sim_t_far_err_x.abs() - j.sim_t_far_err_r.abs(), j.episode_id)
        r3 = boot(j.pos_rmse_m_x - j.pos_rmse_m_r, j.episode_id)
        md.append(f"| {g} | {int((j.abs_in_x - j.abs_in_r).notna().sum())} | {r1[0]:+.2f} | {r1[1]:+.2f} to {r1[2]:+.2f} | "
                  f"{r2[0]:+.2f} | {r2[1]:+.2f} to {r2[2]:+.2f} | {r3[0]:+.2f} | {r3[1]:+.2f} to {r3[2]:+.2f} |")
    md += ["", "Entry stage shares (recorded vs simulated), all crossings with a curb decision:", "",
           "| arm | " + " | ".join(LABELS) + " | did not enter |", "|---|" + "---|" * (len(LABELS) + 1)]
    md.append("| recorded | " + " | ".join(f"{np.mean(o.obs_label == l):.1%}" for l in LABELS) + " | 0.0% |")
    for n, D in arms:
        md.append(f"| {n} | " + " | ".join(f"{np.mean(D.sim_label == l):.1%}" for l in LABELS) + f" | {np.mean(D.sim_label == 'did not enter'):.1%} |")
    md += ["", "No simulated curb wait (< 0.5 s in the wait state) by the recorded first decision:", "",
           "| arm | group | recorded first-decision go: runs | no simulated wait | recorded waiters: runs | no simulated wait |",
           "|---|---|---|---|---|---|"]
    for n, D in arms:
        for g, m in strata(D):
            d = D[m]; gg = d[d.first_go == 1]; ww = d[d.first_go == 0]
            md.append(f"| {n} | {g} | {len(gg)} | {gg.no_wait.mean():.1%} | {len(ww)} | {ww.no_wait.mean():.1%} |")
    NL = chr(10)
    open(a.out, "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md)); print("->", a.out)


if __name__ == "__main__":
    main()
