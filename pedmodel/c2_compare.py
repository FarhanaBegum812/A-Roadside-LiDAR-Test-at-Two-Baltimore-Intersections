"""C2 scoring (PROTOCOL "C2 rules"). Primary: |curb-to-curb time error|, arm paired against C2-0 over all eligible
crossings (mean per run, 95 % bootstrap over crossings). Then recorded-affected crossings; zone at the end of P green;
far-lane time after it; far-lane entry; position RMSE; speed 3 s before / after; chosen parameters.

  py -3.12 pedmodel/c2_compare.py --ref C2-0=<dir> --runs C2-pub=<dir> C2-loc=<dir> --grid <phase5_c2 dir> --out <file.md>
"""
import argparse
import json
import os

import numpy as np
import pandas as pd

from step2_compare import KEY, boot, load

ZONES = ["near lanes", "median", "far lanes", "past the far curb"]


def strata(D):
    a = D.obs_affected.astype(bool).values
    return (("all eligible crossings", np.ones(len(D), bool)), ("recorded-affected", a), ("not affected", ~a))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ref", required=True); ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--grid", required=True); ap.add_argument("--out", required=True); a = ap.parse_args()
    arms = [a.ref.split("=", 1)] + [s.split("=", 1) for s in a.runs]; arms = [(n, load(d)) for n, d in arms]
    rn, R = arms[0]; o = R.drop_duplicates("episode_id"); aff = o[o.obs_affected.astype(bool)]
    md = [f"{o.episode_id.nunique()} crossings x {R.seed.nunique()} seeds; entered on P green {np.mean(o.obs_label == 'P green'):.1%}; "
          f"recorded-affected (entered on P green, exited after it ended) {len(aff)} ({len(aff) / len(o):.1%}). Errors simulated - recorded.", ""]
    md += ["Paired against " + rn + ": mean over runs of |error| in the arm minus in " + rn + " (negative = closer); 95 % bootstrap over crossings.", "",
           "| arm | group | runs | curb-to-curb s | 95 % CI | far-lane entry s | 95 % CI | position RMSE m | 95 % CI |", "|---|---|---|---|---|---|---|---|---|"]
    for n, D in arms[1:]:
        J = R.merge(D, on=KEY, suffixes=("_r", "_x")); assert len(J) == len(R) == len(D)
        J["obs_affected"] = J.obs_affected_r
        for g, m in strata(J):
            j = J[m]
            r1 = boot(j.abs_cross_x - j.abs_cross_r, j.episode_id); r2 = boot(j.abs_far_x - j.abs_far_r, j.episode_id)
            r3 = boot(j.pos_rmse_m_x - j.pos_rmse_m_r, j.episode_id)
            md.append(f"| {n} | {g} | {int((j.abs_cross_x - j.abs_cross_r).notna().sum())} | {r1[0]:+.3f} | {r1[1]:+.3f} to {r1[2]:+.3f} | "
                      f"{r2[0]:+.3f} | {r2[1]:+.3f} to {r2[2]:+.3f} | {r3[0]:+.3f} | {r3[1]:+.3f} to {r3[2]:+.3f} |")
    md += ["", "Recorded-affected crossings:", "",
           "| arm | curb-to-curb err median | abs median | no far-curb crossing | far-lane time after P green end, median s | speed 3 s before | 3 s after | after - before |",
           "|---|---|---|---|---|---|---|---|"]
    A = R[R.obs_affected.astype(bool)].drop_duplicates("episode_id")
    md.append(f"| recorded | | | | {A.obs_far_after_T.median():.2f} | {A.obs_speed_before_T.median():.2f} | {A.obs_speed_after_T.median():.2f} | "
              f"{(A.obs_speed_after_T - A.obs_speed_before_T).median():+.2f} |")
    for n, D in arms:
        d = D[D.obs_affected.astype(bool)]
        md.append(f"| {n} | {d.cross_err.median():.2f} | {d.cross_err.abs().median():.2f} | {int(d.sim_cross_s.isna().sum())} | "
                  f"{d.sim_far_after_T.median():.2f} | {d.sim_speed_before_T.median():.2f} | {d.sim_speed_after_T.median():.2f} | "
                  f"{(d.sim_speed_after_T - d.sim_speed_before_T).median():+.2f} |")
    md += ["", "Speed change at the end of P green (median of after - before, m/s), recorded-affected, by recorded zone at that moment:", "",
           "| zone | crossings | recorded | " + " | ".join(n for n, _ in arms) + " |", "|---|---|---|" + "---|" * len(arms)]
    for z in ZONES[:3]:
        ids = set(A.episode_id[A.obs_zone_T == z])
        cells = []
        for n, D in arms:
            d = D[D.episode_id.isin(ids)]; cells.append(f"{(d.sim_speed_after_T - d.sim_speed_before_T).median():+.2f}")
        aa = A[A.episode_id.isin(ids)]
        md.append(f"| {z} | {len(ids)} | {(aa.obs_speed_after_T - aa.obs_speed_before_T).median():+.2f} | " + " | ".join(cells) + " |")
    md += ["", "Position at the end of P green, recorded-affected (recorded: crossings; simulated: runs):", "",
           "| | " + " | ".join(ZONES) + " |", "|---|" + "---|" * len(ZONES)]
    md.append("| recorded | " + " | ".join(f"{np.mean(A.obs_zone_T == z):.1%}" for z in ZONES) + " |")
    for n, D in arms:
        d = D[D.obs_affected.astype(bool)]
        md.append(f"| {n} | " + " | ".join(f"{np.mean(d.sim_zone_T == z):.1%}" for z in ZONES) + " |")
    P = json.load(open(os.path.join(a.grid, "c2_loc_params.json")))["by_fold"]
    md += ["", "C2-loc chosen per held-out fold (grid objective on the training crossings, s):", "",
           "| fold | A_s | B_s | objective | no force | Nagoya |", "|---|---|---|---|---|---|"] + \
          [f"| {f} | {p['sig_A']} | {p['sig_B']} | {p['objective']:.3f} | {p['objective_no_force']:.3f} | {p['objective_nagoya']:.3f} |" for f, p in P.items()]
    NL = chr(10)
    open(a.out, "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md)); print("->", a.out)


if __name__ == "__main__":
    main()
