"""Tenth post hoc round, part A scoring (PROTOCOL 2026-12-31). Reads output/posthoc10_2026-12-31/waittarget_runs.csv.

  py -3.12 tools/pedmodel/paper_posthoc10_score.py

1. Check: the 0.3 m version at the mapped line reproduces the archived per-run curb-entry errors (local and published,
   phase7 run files) to 1e-6 s; otherwise stop.
2. Per site, line and version: local MAE and local minus published / go / constant MAE, on runs where all four arms
   (and both versions) cross the line; 95 % interval from 2,000 resamples of whole crossings (seeds together), seed 2026.
   Paired change 1.8 m minus 0.3 m in each difference. Share entering; median waiting distance (last 1 s of waiting).
Output: summary_A.json, table_A.csv
"""
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "output", "posthoc10_2026-12-31")
LINES = [("m50", "-0.50"), ("m25", "-0.25"), ("base", "0.00"), ("p25", "+0.25"), ("p50", "+0.50")]
SITE = {"jan": "Cold Spring"}
ARMS = ["local", "pub", "go", "const"]


def check(D):
    worst = 0.0
    for side in D.side.unique():
        d = os.path.join(HERE, "output", "phase7_january_2026-11-24_22-04") if side == "jan" else \
            os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27", side)
        for arm, f in (("local", "runs_L_frozen_approach.csv"), ("pub", "runs_Z_published_approach.csv")):
            a = pd.read_csv(os.path.join(d, f))[["episode_id", "seed", "sim_t_in_err"]]
            b = D[(D.side == side) & (D.model == arm) & (D.version == "0.3")][["episode_id", "seed", "base"]]
            m = b.merge(a, on=["episode_id", "seed"], how="left")
            assert len(m) == len(b) and (m.base.isna() == m.sim_t_in_err.isna()).all(), (side, arm)
            worst = max(worst, float((m.base - m.sim_t_in_err).abs().max()))
    assert worst < 1e-6, f"0.3 m version does not reproduce the archive: {worst}"
    return worst


def boot(x, rng_seed=2026, B=2000):
    """mean over runs; interval from resampling whole crossings (index level 0 = episode_id)"""
    g = x.groupby(level=0).agg(["sum", "count"]).to_numpy(); n = len(g)
    rng = np.random.default_rng(rng_seed); v = []
    for _ in range(B // 50):
        b = g[rng.integers(n, size=(50, n))].sum(axis=1); v.extend(b[:, 0] / b[:, 1])
    lo, hi = np.quantile(v, [.025, .975])
    return round(float(x.mean()), 2), round(float(lo), 2), round(float(hi), 2)


def main():
    D = pd.read_csv(os.path.join(OUT, "waittarget_runs.csv"), dtype={"version": str})
    assert len(D) == 92280
    worst = check(D)
    D["site"] = D.side.map(SITE).fillna("Argonne")
    rows, extra = [], {}
    for site, S in D.groupby("site"):
        W = S.pivot_table(index=["episode_id", "seed"], columns=["version", "model"],
                          values=[c for c, _ in LINES], aggfunc="first")
        n_cross = S.episode_id.nunique()
        for col, lab in LINES:
            X = W[col]                                        # columns (version, model)
            ok = X.notna().all(axis=1)
            X = X[ok]
            for ver in ("0.3", "1.8"):
                loc = X[(ver, "local")].abs()
                r = {"site": site, "line_m": lab, "version_m": ver, "runs": int(ok.sum()),
                     "crossings": int(X.index.get_level_values(0).nunique()), "local_MAE": boot(loc)[0]}
                for arm in ARMS[1:]:
                    r[f"local_minus_{arm}"] = boot(loc - X[(ver, arm)].abs())
                rows.append(r)
            ch = {}
            for arm in ARMS[1:]:
                d3 = X[("0.3", "local")].abs() - X[("0.3", arm)].abs()
                d18 = X[("1.8", "local")].abs() - X[("1.8", arm)].abs()
                ch[f"change_in_local_minus_{arm}"] = boot(d18 - d3)
            ch["change_in_local_MAE"] = boot(X[("1.8", "local")].abs() - X[("0.3", "local")].abs())
            ch["change_in_published_MAE"] = boot(X[("1.8", "pub")].abs() - X[("0.3", "pub")].abs())
            rows.append({"site": site, "line_m": lab, "version_m": "1.8 minus 0.3", "runs": int(ok.sum()), **ch})
        ent = S.groupby(["version", "model"]).base.apply(lambda s: round(100 * s.notna().mean(), 1)).unstack()
        wd = S.groupby(["version", "model"]).wait_dist_m.median().round(2).unstack()
        extra[site] = {"crossings": int(n_cross), "entering_pct": ent.to_dict(), "median_wait_distance_m": wd.to_dict()}
    json.dump({"reproduction_max_abs_diff_s": worst, "rows": rows, "extra": extra},
              open(os.path.join(OUT, "summary_A.json"), "w"), indent=1, default=str)
    T = pd.DataFrame(rows); T.to_csv(os.path.join(OUT, "table_A.csv"), index=False)
    pd.set_option("display.width", 250); pd.set_option("display.max_columns", 20)
    print("reproduction max |diff|", worst); print(T.to_string(index=False)); print(json.dumps(extra, indent=1))


if __name__ == "__main__":
    main()
