"""C2 for the frozen model (PROTOCOL "C2 rules", author's decision 2026-11-24): the same grid rule as c2_grid.py, once
on all development days: all recorded-affected crossings of the sample, all-days walking parameters, 3 seeds.

  py -3.12 pedmodel/c2_alldays.py --base <C2-0 replay dir> --walk <walk_params.json> --out <phase5_c2 dir>
Writes <out>/c2_alldays.json and c2_alldays.md.
"""
import argparse
import json
import os
import sys
from multiprocessing import Pool

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c2_grid as CG  # noqa: E402
import replay as RP  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--base", required=True); ap.add_argument("--walk", required=True)
    ap.add_argument("--out", required=True); a = ap.parse_args()
    B = pd.read_csv(os.path.join(a.base, "runs.csv")).drop_duplicates("episode_id"); aff = B[B.obs_affected.astype(bool)]
    jobs = {}
    for e in aff.episode_id:
        jobs.setdefault(e[:13] + ".pkl", {})[e] = ["all"]
    walk = {"all": json.load(open(a.walk))["all_days"]}
    rows = []
    with Pool(20, initializer=CG._init, initargs=(walk, RP.red_duration_median())) as pool:
        for r in pool.imap_unordered(CG._file, [(os.path.join(RP.CTX, k), v) for k, v in jobs.items()]):
            rows += r
    G = pd.DataFrame(rows); G.to_csv(os.path.join(a.out, "c2_alldays_runs.csv"), index=False)
    S = G.groupby(["A", "B"]).agg(obj=("abs_cross", "mean"), runs=("abs_cross", "size")).reset_index().sort_values(["obj", "A", "B"])
    best = S.iloc[0]; z = S[(S.A == 0) & (S.B == 0)].obj.iloc[0]; pub = S[(S.A == 0.05) & (S.B == 0.08)].obj.iloc[0]
    res = {"sig_on": True, "sig_A": float(best.A), "sig_B": float(best.B), "objective": float(best.obj), "objective_no_force": float(z),
           "objective_nagoya": float(pub), "crossings": int(len(aff)), "runs": int(best.runs),
           "rule": "PROTOCOL C2 rules; all development days (frozen model)"}
    json.dump(res, open(os.path.join(a.out, "c2_alldays.json"), "w"), indent=1)
    piv = S.pivot(index="A", columns="B", values="obj")
    md = [f"# C2 all-days choice (frozen model): A_s = {best.A}, B_s = {best.B}", "",
          f"{len(aff)} recorded-affected crossings, {int(best.runs)} runs; objective (mean |curb-to-curb error| s) {best.obj:.3f}; "
          f"no force {z:.3f}; Nagoya {pub:.3f}.", "", "| A_s \\ B_s | " + " | ".join(str(b) for b in piv.columns) + " |",
          "|---|" + "---|" * len(piv.columns)] + [f"| {i} | " + " | ".join(f"{v:.3f}" for v in r) + " |" for i, r in piv.iterrows()]
    NL = chr(10); open(os.path.join(a.out, "c2_alldays.md"), "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md))


if __name__ == "__main__":
    main()
