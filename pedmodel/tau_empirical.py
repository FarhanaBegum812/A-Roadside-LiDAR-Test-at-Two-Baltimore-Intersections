"""Phase 5 step 2, tau sensitivity (PROTOCOL scoring amendment 2026-11-23): write the converged tau estimates of each
training fold (same sample as step 2a: calibrate_walk.tau_sample) so replay.py --tau-empirical can resample them per
pedestrian instead of drawing from N(tau_mu, tau_sd) floored at tau_min. No floor is applied: these are fitted values.

  py -3.12 pedmodel/tau_empirical.py --out pedmodel/output/phase5_walk_2026-11-23_02-32/tau_empirical.json
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import calibrate_walk as CW  # noqa: E402
import folds as FO  # noqa: E402


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--out", required=True); a = ap.parse_args()
    D = CW.build_table(); TS = CW.tau_sample(D); k = FO.load()["k"]
    res = {"source": "calibrate_walk.tau_sample (standing one-stage starts, no footprint within 5 m, no moving vehicle within 10 m, "
                     "converged, not at a bound)", "by_fold": {}, "all_days": sorted(float(v) for v in TS.tau)}
    for f in range(k):
        res["by_fold"][str(f)] = sorted(float(v) for v in TS[TS.fold != f].tau)
    json.dump(res, open(a.out, "w"), indent=1)
    for f, v in [*res["by_fold"].items(), ("all", res["all_days"])]:
        below = sum(x < 0.5 for x in v)
        print(f"fold {f}: n {len(v)}, mean {sum(v) / len(v):.2f}, median {v[len(v) // 2]:.2f}, min {v[0]:.2f}, max {v[-1]:.2f}, below 0.5 s {below}")


if __name__ == "__main__":
    main()
