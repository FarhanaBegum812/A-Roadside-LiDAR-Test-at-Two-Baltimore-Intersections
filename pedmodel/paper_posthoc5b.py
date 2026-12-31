"""Eighth post-hoc round, part b (PROTOCOL): crosswalk length L in the published curb logit taken as a STAGE length.
Zeng et al. (2017) could not be consulted for how L is defined at a median, so the published model is rerun with
L = the shorter stage of each median crosswalk (north: 8.0 m of 27.0 m; A1: 8.5 m of 26.5 m), the setting most favourable
to the published model (d2 < 0, so a shorter L raises its go probability): d3' = d3 + d2 (L_stage - L_full).
Crosswalks without a median (A2, B1, B2) are unaffected.  Reported: L_frozen minus this arm, curb entry.
  py -3.12 pedmodel/paper_posthoc5b.py [--workers 20]  -> output/paper/posthoc/posthoc5/posthoc5b.json
"""
import argparse
import json
import os
import sys
from dataclasses import replace

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paper_posthoc4 as P4  # noqa: E402
import paper_posthoc5 as P5  # noqa: E402
import argonne_reader as AR  # noqa: E402
import zeng2017 as Z  # noqa: E402

STAGES = {"jan": (27.0, 8.0), "roadA_pos": (26.5, 8.5)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=20); a = ap.parse_args()
    fz, bad = P4.JRun.frozen_check()
    if bad:
        raise SystemExit(f"frozen files changed: {bad}")
    Zp = Z.Params(**fz["arms"]["Z_published"]); cwj = AR.crosswalks(); res = {}
    for tag, (Lf, Ls) in STAGES.items():
        prm = replace(Zp, d3=Zp.d3 + Zp.d2 * (Ls - Lf))
        if tag == "jan":
            I = P4.jan_index(); Rr = float(fz["R_red_median_s"]); init, args, side, locked = P5.init_jan, (prm, Rr, None), None, P4.JAN
        else:
            AR.set_side(tag); I = P4.arg_index(tag); Rr = float(cwj["mapping"][tag]["R"]); init, args, side, locked = P5.init_arg, (tag, prm, Rr, None), tag, os.path.join(P4.ARG, tag)
        tasks = [(f, set(g.episode_id)) for f, g in I.groupby("file")]
        D = P4.go(init, args, tasks, a.workers, os.path.join(P5.OUT, f"runs_{tag}_Z_stageL.csv"), side)
        keep = set(I.episode_id)
        L = pd.read_csv(os.path.join(locked, "runs_L_frozen_approach.csv")); L = L[L.episode_id.isin(keep)]
        Zl = pd.read_csv(os.path.join(locked, "runs_Z_published_approach.csv")); Zl = Zl[Zl.episode_id.isin(keep)]
        res[tag] = {"L_full": Lf, "L_stage": Ls, "d3_shift": Zp.d2 * (Ls - Lf),
                    "summary_stageL": P5.summary(D), "summary_published": P5.summary(Zl),
                    "L_frozen - Z_stageL": P4.paired(L, D), "L_frozen - Z_published": P4.paired(L, Zl)}
        print(tag, json.dumps(res[tag], default=float), flush=True)
    json.dump(res, open(os.path.join(P5.OUT, "posthoc5b.json"), "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
