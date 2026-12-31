"""Phase 5 step 3 (C4) scoring, PROTOCOL "Step 3 rules" item 5. Primary: far-lane entry time error over all eligible
crossings, paired against A0 (mean difference in |error| per run, 95 % bootstrap over crossings). Then recorded
stoppers (continuous median stop >= 1 s) and walk-throughs separately, stop rate and stop duration (simulated vs
recorded), restart stage shares, curb-to-curb time, position RMSE, incomplete runs.

  py -3.12 pedmodel/step3_compare.py --ref A0=<dir> --runs A1=<dir> A2=<dir> --out <file.md>
"""
import argparse

import numpy as np

from step2_compare import KEY, boot, load

LABELS = ["P green", "after X, before P", "after P, before X", "X green"]


def strata(D):
    st = D.obs_two_stage.astype(bool)
    return (("all crossings", np.ones(len(D), bool)), ("recorded stoppers", st), ("recorded walk-throughs", ~st))


def q(v):
    v = v.dropna()
    return f"{v.median():.1f} ({v.quantile(.1):.1f}, {v.quantile(.9):.1f})" if len(v) else "-"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--ref", required=True); ap.add_argument("--runs", nargs="+", required=True)
    ap.add_argument("--out", required=True); a = ap.parse_args()
    arms = [a.ref.split("=", 1)] + [s.split("=", 1) for s in a.runs]; arms = [(n, load(d)) for n, d in arms]
    rn, R = arms[0]; obs = R.drop_duplicates("episode_id")
    md = [f"{obs.episode_id.nunique()} crossings x {R.seed.nunique()} seeds; recorded stoppers {obs.obs_two_stage.mean():.1%} of crossings. "
          "Errors simulated - recorded, s. Far-lane entry = crossing the far refuge edge (primary).", "",
          "| arm | crossings | runs | no far-lane entry | far-lane err median | abs median | p10 / p90 | within 2 s | curb-to-curb abs median | position RMSE m |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for n, D in arms:
        for g, m in strata(D):
            d = D[m]; v = d.sim_t_far_err.dropna()
            md.append(f"| {n} | {g} | {len(d)} | {int((~d.far_lane).sum())} | {v.median():.2f} | {v.abs().median():.2f} | "
                      f"{v.quantile(.1):.1f} / {v.quantile(.9):.1f} | {np.mean(v.abs() <= 2):.1%} | {d.cross_err.abs().median():.2f} | {d.pos_rmse_m.median():.2f} |")
    md += ["", f"Paired against {rn}: mean over runs of |error| in the arm minus |error| in {rn} (negative = closer to the recording); "
           "runs without the outcome in either arm left out (count shown).", "",
           "| arm | crossings | far-lane entry: runs | mean diff s | 95 % CI | curb-to-curb: runs | mean diff s | 95 % CI | position RMSE diff m | 95 % CI |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for n, D in arms[1:]:
        J = R.merge(D, on=KEY, suffixes=("_r", "_x"))
        assert (J.obs_t_far_r.fillna(-1) == J.obs_t_far_x.fillna(-1)).all()
        J["obs_two_stage"] = J.obs_two_stage_r
        for g, m in strata(J):
            j = J[m]
            r1 = boot(j.abs_far_x - j.abs_far_r, j.episode_id); r2 = boot(j.abs_cross_x - j.abs_cross_r, j.episode_id)
            r3 = boot(j.pos_rmse_m_x - j.pos_rmse_m_r, j.episode_id)
            md.append(f"| {n} | {g} | {int((j.abs_far_x - j.abs_far_r).notna().sum())} | {r1[0]:+.2f} | {r1[1]:+.2f} to {r1[2]:+.2f} | "
                      f"{int((j.abs_cross_x - j.abs_cross_r).notna().sum())} | {r2[0]:+.2f} | {r2[1]:+.2f} to {r2[2]:+.2f} | "
                      f"{r3[0]:+.2f} | {r3[1]:+.2f} to {r3[2]:+.2f} |")
    md += ["", "Median stops (first continuous stop >= 1 s on the refuge). Stop rate = share of runs (recorded: of crossings); "
           "duration = stop start to restart, median (p10, p90) s.", "",
           "| arm | group | stop rate recorded | simulated | stop duration recorded | simulated | simulated stops among recorded stoppers | among walk-throughs |",
           "|---|---|---|---|---|---|---|---|"]
    for n, D in arms:
        st = D.obs_two_stage.astype(bool); ss = D.sim_med_stop_s.notna()
        for g, m in strata(D):
            d = D[m]
            md.append(f"| {n} | {g} | {d.obs_med_stop_s.notna().mean():.1%} | {d.sim_med_stop_s.notna().mean():.1%} | "
                      f"{q(d.drop_duplicates('episode_id').obs_med_stop_s)} | {q(d.sim_med_stop_s)} | "
                      f"{ss[m & st].mean() if (m & st).any() else np.nan:.1%} | {ss[m & ~st].mean() if (m & ~st).any() else np.nan:.1%} |")
    md += ["", "Restart stage (share of first stops that end in each vehicle stage):", "",
           "| arm | " + " | ".join(LABELS) + " | stops |", "|---" * (len(LABELS) + 2) + "|"]
    o = obs[obs.obs_restart_label.notna()].obs_restart_label
    md.append("| recorded | " + " | ".join(f"{np.mean(o == L_):.1%}" for L_ in LABELS) + f" | {len(o)} |")
    for n, D in arms:
        s = D[D.sim_restart_label.notna()].sim_restart_label
        if len(s):
            md.append(f"| {n} | " + " | ".join(f"{np.mean(s == L_):.1%}" for L_ in LABELS) + f" | {len(s)} |")
    open(a.out, "w", encoding="utf-8").write("\n".join(md) + "\n"); print("\n".join(md))


if __name__ == "__main__":
    main()
