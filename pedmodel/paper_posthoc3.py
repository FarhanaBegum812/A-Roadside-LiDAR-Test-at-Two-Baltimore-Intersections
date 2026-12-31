"""Third post-hoc round for the manuscript revision (v11): descriptives from saved locked runs only; no decision changes.

  py -3.12 pedmodel/paper_posthoc3.py   -> output/paper/posthoc/posthoc3.json

1. Replay end vs stored signal window: approach-start runs end 89 s after the physical far-curb exit, while the stored
   window ends 90 s after the extracted exit; count crossings where the run end is later, and J1 curb entries after it.
2. Denominators of Table 4 ("within 2 s") and Table 5 (three-arm far-lane subset) vs the pairwise J2/J3 counts.
3. Development walking chain (far-lane entry MAE) with the destination rule of each replay.
4. Second site: pooled J1 with the two walking directions of each crosswalk weighted equally (crosswalk shares of
   paired runs kept), with a whole-day bootstrap (2,000 resamples, seed 2026).
"""
import glob
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
O = os.path.join(HERE, "output")
JAN = os.path.join(O, "phase7_january_2026-11-24_22-04")
ARG = os.path.join(O, "phase7_argonne_2026-11-25_13-27")
A1 = "roadA_pos"


def elig(dirs):
    E = pd.concat([pd.read_csv(os.path.join(d, "eligibility.csv")) for d in dirs]).drop_duplicates("episode_id")
    E["event_hour"] = E.get("event_hour", False)
    return E.set_index("episode_id")


def runs(dirs, arm, start, main):
    R = pd.concat([pd.read_csv(os.path.join(d, f"runs_{arm}_{start}.csv")) for d in dirs])
    return R[R.episode_id.isin(main)]


def window_check(dirs):
    E = elig(dirs); out = {}
    main = set(E.index[E.eligible.astype(bool) & ~E.event_hour.fillna(False).astype(bool)])
    for arm in ("L_frozen", "Z_published"):
        for nm, keep in (("main", main), ("all eligible", set(E.index[E.eligible.astype(bool)]))):
            R = runs(dirs, arm, "approach", keep).join(E[["t_out"]], on="episode_id")
            cache_end = R.t_out + 90.0
            run_end = R.obs_t_in + R.obs_cross_s + 89.0
            per = R.assign(o=run_end > cache_end).groupby("episode_id").o.first()
            late = R[R.sim_t_in > cache_end]
            out[f"{arm} | {nm}"] = {"crossings": int(len(per)), "run_end_after_window": int(per.sum()),
                                    "J1_entries_after_window": int(len(late)),
                                    "max_entry_after_window_s": round(float((late.sim_t_in - late.t_out - 90).max()), 2) if len(late) else None}
    return out


def table_counts(dirs, j3_dirs):
    E = elig(dirs); main = set(E.index[E.eligible.astype(bool) & ~E.event_hour.fillna(False).astype(bool)])
    L = runs(dirs, "L_frozen", "approach", main); Z = runs(dirs, "Z_published", "approach", main)
    res = {}
    for nm, R in (("L_frozen", L), ("Z_published", Z)):
        e = R.sim_t_in_err.abs()
        res[f"Table 4 within 2 s, {nm}"] = {"runs": int(len(R)), "entered": int(e.notna().sum()), "within": int((e <= 2).sum()),
                                            "share_of_entered": round(float((e <= 2).sum() / e.notna().sum()), 4),
                                            "share_of_all": round(float((e <= 2).sum() / len(R)), 4)}
    M = L.merge(Z, on=["episode_id", "seed"], suffixes=("_L", "_Z"))
    P = M[M.sim_t_in_err_L.notna() & M.sim_t_in_err_Z.notna()]
    res["J1 pairs"] = {"runs": int(len(P)), "crossings": int(P.episode_id.nunique()),
                       "L_within": int((P.sim_t_in_err_L.abs() <= 2).sum()), "Z_within": int((P.sim_t_in_err_Z.abs() <= 2).sum()),
                       "dropped": int(len(M) - len(P)),
                       "dropped_L_within": int((M[M.sim_t_in_err_Z.isna()].sim_t_in_err_L.abs() <= 2).sum())}
    A = {a: runs(j3_dirs, a, "entry", main).set_index(["episode_id", "seed"]).sim_t_far_err.abs()
         for a in ("L_frozen", "Z_published", "L_plus_C4_A3")}
    D = pd.DataFrame(A); three = D.dropna()
    j2 = D[["L_frozen", "Z_published"]].dropna(); j3 = D[["L_frozen", "L_plus_C4_A3"]].dropna()
    res["far-lane"] = {"three_arm_runs": int(len(three)),
                       "J2_on_three_arm": round(float((three.L_frozen - three.Z_published).mean()), 4),
                       "J3_on_three_arm": round(float((three.L_plus_C4_A3 - three.L_frozen).mean()), 4),
                       "J2_runs": int(len(j2)), "J2": round(float((j2.L_frozen - j2.Z_published).mean()), 4),
                       "J3_runs": int(len(j3)), "J3": round(float((j3.L_plus_C4_A3 - j3.L_frozen).mean()), 4)}
    return res


def dev_walk():
    rows = {}
    for d in ("replay_walk_beijing_s2_2026-11-24_11-24", "replay_walk_local_s2_2026-11-24_11-26",
              "replay_walk_local_tauemp_s2_2026-11-24_11-28", "replay_c2_0_recheck_2026-11-24_13-53",
              "replay_c2_loc_s2_2026-11-24_14-06"):
        r = pd.read_csv(os.path.join(O, d, "runs.csv")); c = json.load(open(os.path.join(O, d, "config.json")))
        rows[d] = {"dest_rule": c.get("dest_rule"), "tau_empirical": bool(c.get("tau_empirical")), "per_fold_params": bool(c.get("by_fold")),
                   "far_lane_mae": round(float(r.sim_t_far_err.abs().mean()), 3), "runs": int(r.sim_t_far_err.notna().sum())}
    return rows


def direction_weighted():
    P = []
    for cw in sorted(os.path.basename(d) for d in glob.glob(os.path.join(ARG, "road*"))):
        L = pd.read_csv(os.path.join(ARG, cw, "runs_L_frozen_approach.csv"))
        Z = pd.read_csv(os.path.join(ARG, cw, "runs_Z_published_approach.csv"))
        M = L.merge(Z, on=["episode_id", "seed"], suffixes=("_L", "_Z"))
        M = M[M.sim_t_in_err_L.notna() & M.sim_t_in_err_Z.notna()]
        P.append(pd.DataFrame({"cw": cw, "dir": M.direction_L, "day": M.episode_id.str[:10],
                               "d": M.sim_t_in_err_L.abs() - M.sim_t_in_err_Z.abs()}))
    P = pd.concat(P)

    def rew(Q):
        sh = Q.groupby("cw").size() / len(Q)
        return float(sum(sh[c] * g.groupby("dir").d.mean().mean() for c, g in Q.groupby("cw")))

    days = np.array(sorted(P.day.unique())); G = {d: g for d, g in P.groupby("day")}
    rng = np.random.default_rng(2026)
    bs = [rew(pd.concat([G[d] for d in rng.choice(days, len(days))])) for _ in range(2000)]
    a1 = P[P.cw == A1]
    return {"pooled": round(float(P.d.mean()), 3), "paired_runs": int(len(P)), "direction_weighted": round(rew(P), 3),
            "day_bootstrap_95": [round(float(x), 2) for x in np.quantile(bs, [.025, .975])], "days": int(len(days)),
            "A1_pooled": round(float(a1.d.mean()), 3), "A1_direction_weighted": round(float(a1.groupby("dir").d.mean().mean()), 3),
            "by_crosswalk_direction": {f"{c} {d}": {"mean": round(float(g.d.mean()), 2), "runs": int(len(g))}
                                       for (c, d), g in P.groupby(["cw", "dir"])}}


def main():
    argd = sorted(glob.glob(os.path.join(ARG, "road*")))
    res = {"window": {"first site": window_check([JAN]), "second site": window_check(argd)},
           "tables": {"first site": table_counts([JAN], [JAN]), "second site (J1 all four; far-lane A1)": table_counts(argd, [os.path.join(ARG, A1)])},
           "development walking": dev_walk(), "second site direction-weighted J1": direction_weighted()}
    os.makedirs(os.path.join(O, "paper", "posthoc"), exist_ok=True)
    json.dump(res, open(os.path.join(O, "paper", "posthoc", "posthoc3.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
