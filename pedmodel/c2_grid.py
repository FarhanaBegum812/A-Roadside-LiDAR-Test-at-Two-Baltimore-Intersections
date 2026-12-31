"""C2 local fit (PROTOCOL "C2 rules"): grid over A_s x B_s per held-out fold.

  py -3.12 pedmodel/c2_grid.py --base <replay dir of the C2-0 recheck (has obs_affected)> --walk <walk_params.json>

For held-out fold f: training crossings = recorded-affected crossings of the sample in the other folds, simulated with
fold f's walking parameters and each grid point, 3 seeds; objective = mean |curb-to-curb time error| (no far-curb
crossing within 60 s: (entry + 60 s) - recorded exit). Ties: smaller A_s, then smaller B_s.
Output: output/phase5_c2_<date>/ grid_runs.csv, grid.md, c2_loc_params.json, c2_pub_params.json
"""
import argparse
import json
import os
import pickle
import sys
import time
from dataclasses import replace
from datetime import datetime
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import folds as FO  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

A_GRID = [0.0, 0.025, 0.05, 0.1, 0.2]
B_GRID = [0.0, 0.08, 0.16, 0.32]
SEEDS = 3
_G = {}


def _init(walk, R):
    _G.update(walk=walk, R=R)


def _file(args):
    path, jobs = args                         # jobs: {episode_id: [fold f, ...]}
    ctx = pickle.load(open(path, "rb")); rows = []
    for ep in ctx["episodes"]:
        if ep["episode_id"] not in jobs:
            continue
        for f in jobs[ep["episode_id"]]:
            base = replace(Z.Params(), **_G["walk"][str(f)])
            for A in A_GRID:
                for B in B_GRID:
                    prm = replace(base, sig_on=True, sig_A=A, sig_B=B)
                    for s in range(SEEDS):
                        r = RP.simulate(ep, prm, s, _G["R"], "entry", None, "entry")
                        if r is None:
                            continue
                        err = r["cross_err"] if np.isfinite(r["cross_err"]) else RP.ENTRY_MAX_S - r["obs_cross_s"]
                        rows.append({"episode_id": ep["episode_id"], "fold_f": f, "A": A, "B": B, "seed": s,
                                     "abs_cross": abs(err), "incomplete": not np.isfinite(r["cross_err"])})
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--base", required=True); ap.add_argument("--walk", required=True)
    ap.add_argument("--workers", type=int, default=20); a = ap.parse_args()
    B0 = pd.read_csv(os.path.join(a.base, "runs.csv")).drop_duplicates("episode_id")
    aff = B0[B0.obs_affected.astype(bool)]
    fold_of_day = FO.load()["fold_of_day"]; K = FO.load()["k"]
    own = {e: int(fold_of_day[e[:10]]) for e in aff.episode_id}
    jobs = {}
    for e, g in own.items():
        jobs.setdefault(f"{e[:13].replace(' ', '_')}.pkl", {})[e] = [f for f in range(K) if f != g]
    files = sorted(os.listdir(RP.CTX))
    miss = [k for k in jobs if k not in files]
    assert not miss, f"context file names do not match episode ids: {miss[:3]}"
    walk = json.load(open(a.walk))["by_fold"]
    out = os.path.join(HERE, "output", "phase5_c2_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    n_runs = sum(len(v) for d in jobs.values() for v in d.values()) * len(A_GRID) * len(B_GRID) * SEEDS
    print(f"{len(aff)} recorded-affected crossings; {n_runs} grid runs -> {out}", flush=True)
    rows, t0 = [], time.time()
    with Pool(a.workers, initializer=_init, initargs=(walk, RP.red_duration_median())) as pool:
        for i, r in enumerate(pool.imap_unordered(_file, [(os.path.join(RP.CTX, k), v) for k, v in jobs.items()]), 1):
            rows += r
            if i % 20 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} hours, {len(rows)} runs, {(time.time() - t0) / 60:.1f} min", flush=True)
    G = pd.DataFrame(rows); G.to_csv(os.path.join(out, "grid_runs.csv"), index=False)
    S = G.groupby(["fold_f", "A", "B"]).agg(obj=("abs_cross", "mean"), runs=("abs_cross", "size"), incomplete=("incomplete", "sum")).reset_index()
    loc, md = {}, ["# C2 local fit: grid objective per held-out fold (mean |curb-to-curb error| s on the training crossings)", "",
                   f"{len(aff)} recorded-affected crossings in the sample (entered on P green, exited after it ended); "
                   f"A_s in {A_GRID} s^-2, B_s in {B_GRID} m/s2.", ""]
    for f in range(K):
        s = S[S.fold_f == f].sort_values(["obj", "A", "B"]); best = s.iloc[0]
        z = S[(S.fold_f == f) & (S.A == 0) & (S.B == 0)].obj.iloc[0]; pub = S[(S.fold_f == f) & (S.A == 0.05) & (S.B == 0.08)].obj.iloc[0]
        loc[str(f)] = {"sig_on": True, "sig_A": float(best.A), "sig_B": float(best.B), "objective": float(best.obj),
                       "objective_no_force": float(z), "objective_nagoya": float(pub), "runs": int(best.runs)}
        piv = S[S.fold_f == f].pivot(index="A", columns="B", values="obj")
        md += [f"## Fold {f}: chosen A_s = {best.A}, B_s = {best.B} (objective {best.obj:.3f} s; no force {z:.3f}; Nagoya {pub:.3f}; "
               f"{int(best.runs)} runs)", "", "| A_s \\ B_s | " + " | ".join(str(b) for b in piv.columns) + " |",
               "|---|" + "---|" * len(piv.columns)] + \
              [f"| {i} | " + " | ".join(f"{v:.3f}" for v in r) + " |" for i, r in piv.iterrows()] + [""]
    NL = chr(10)
    open(os.path.join(out, "grid.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    json.dump({"by_fold": loc, "rule": "PROTOCOL C2 rules, local fit"}, open(os.path.join(out, "c2_loc_params.json"), "w"), indent=1)
    json.dump({"by_fold": {str(f): {"sig_on": True, "sig_A": 0.05, "sig_B": 0.08} for f in range(K)},
               "rule": "PROTOCOL C2 rules, Nagoya values (Zeng et al. 2014 Table 1)"}, open(os.path.join(out, "c2_pub_params.json"), "w"), indent=1)
    print(NL.join(md)); print("->", out)


if __name__ == "__main__":
    main()
