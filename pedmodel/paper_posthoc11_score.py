"""Eleventh post hoc round, scoring (PROTOCOL 2026-12-31): refitted-inputs curb decision on the test crossings.

  py -3.12 tools/pedmodel/paper_posthoc11_score.py

Checks that local and pub reproduce the archived approach runs exactly, then reports refit - published and local - refit
(absolute curb-entry error, pairs where both entered, 2,000 resamples of whole crossings, seed 2026), per site and per
second-site crosswalk, with MAE, share within 2 s, median signed error, stage shares and non-entries per model.
Output: output/posthoc11_2026-12-31/summary_refit.json
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

root = Path(__file__).resolve().parent
out = root / "output"
OUT = out / "posthoc11_2026-12-31"
SIDES = ["roadA_pos", "roadA_neg", "roadB_pos", "roadB_neg"]
NAME = {"roadA_pos": "A1", "roadA_neg": "A2", "roadB_pos": "B1", "roadB_neg": "B2"}
STAGES = ["P green", "after X, before P", "after P, before X", "X green"]

r = pd.read_csv(OUT / "refit_runs.csv", float_precision="round_trip")
assert len(r) == 3845 * 9 and not r.duplicated(["episode_id", "seed", "model"]).any()

# reproduction of the archived runs
maxdiff, labdiff = 0.0, 0
for s in ["jan", *SIDES]:
    d = out / "phase7_january_2026-11-24_22-04" if s == "jan" else out / "phase7_argonne_2026-11-25_13-27" / s
    for m, f in [("local", "runs_L_frozen_approach.csv"), ("pub", "runs_Z_published_approach.csv")]:
        a = pd.read_csv(d / f, float_precision="round_trip").set_index(["episode_id", "seed"])
        b = r[(r.side == s) & (r.model == m)].set_index(["episode_id", "seed"])
        a = a.loc[b.index]
        diff = (a.sim_t_in_err - b.err).abs()
        assert (a.sim_t_in_err.isna() == b.err.isna()).all()
        maxdiff = max(maxdiff, float(diff.max(skipna=True)))
        labdiff += int((a.sim_label != b.sim_label).sum())
print("reproduction: max |diff|", maxdiff, "label mismatches", labdiff)
assert maxdiff == 0.0 and labdiff == 0


def boot(v, n=2000, seed=2026):
    g = v.groupby(level=0).agg(["sum", "count"]).to_numpy()
    rng = np.random.default_rng(seed); est = []
    for _ in range(n // 50):
        b = g[rng.integers(len(g), size=(50, len(g)))].sum(axis=1); est.extend(b[:, 0] / b[:, 1])
    lo, hi = np.quantile(est, [.025, .975])
    return [round(float(v.mean()), 2), round(float(lo), 2), round(float(hi), 2)]


W = r.pivot_table(index=["episode_id", "seed"], columns="model", values="err", dropna=False)
L = r.pivot_table(index=["episode_id", "seed"], columns="model", values="sim_label", aggfunc="first", dropna=False)
side = r.drop_duplicates("episode_id").set_index("episode_id").side
obs = r[r.model == "local"].drop_duplicates("episode_id").set_index("episode_id").obs_label
res = {"reproduction_max_abs_diff": maxdiff, "groups": {}}
groups = [("Cold Spring", ["jan"]), ("Argonne, all four", SIDES)] + [(NAME[s], [s]) for s in SIDES]
for gname, ss in groups:
    ix = W.index.get_level_values(0).map(side).isin(ss)
    w, lab = W[ix], L[ix]
    ep = w.index.get_level_values(0).unique()
    g = {"crossings": int(len(ep))}
    for A, B in [("refit", "pub"), ("local", "refit"), ("local", "pub")]:
        v = (w[A].abs() - w[B].abs()).dropna()
        g[f"{A}_minus_{B}"] = boot(v) + [int(len(v))]
    for m in ["local", "refit", "pub"]:
        e = w[m]
        g[m] = {"MAE": round(float(e.abs().mean()), 2), "within_2s_pct": round(float((e.abs() <= 2).mean() * 100), 1),
                "median_signed": round(float(e.median()), 2), "non_entries": int(e.isna().sum()),
                "stage_pct": {st: round(float((lab[m] == st).mean() * 100), 1) for st in STAGES}}
    g["recorded_stage_pct"] = {st: round(float((obs.loc[ep] == st).mean() * 100), 1) for st in STAGES}
    res["groups"][gname] = g
    print(gname, g["crossings"], "refit-pub", g["refit_minus_pub"], "local-refit", g["local_minus_refit"],
          "local-pub", g["local_minus_pub"])
    print("   MAE / within2 / median:", {m: (g[m]["MAE"], g[m]["within_2s_pct"], g[m]["median_signed"]) for m in ["local", "refit", "pub"]})
    print("   X green %:", {m: g[m]["stage_pct"]["X green"] for m in ["local", "refit", "pub"]}, "rec", g["recorded_stage_pct"]["X green"])
json.dump(res, open(OUT / "summary_refit.json", "w"), indent=1)
