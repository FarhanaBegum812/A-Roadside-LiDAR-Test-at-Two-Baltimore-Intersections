"""Sensitivity of the seventh post-hoc round to two scenario-signal choices (reviewer check, 2026-11-30):
 a) S_H50b: as S_H50, but R lengthened by the site's median cycle (a hidden cycle roughly doubles the red) and an unknown
    time since the last shown walk (no shown walk end in the window) set to its lower bound, the time since the window
    opened, instead of NaN (read by the logit as t_s = 0). S_H50 and S_H50b bracket the unknown.
 b) S_W7 and S_H50 without the crossings whose window opens inside P green and whose approach starts before the window's
    first observed P-green start (their first walk start is unknown).
  py -3.12 pedmodel/paper_posthoc4_sens.py [--workers 20]  -> output/paper/posthoc/posthoc4/sens.json
"""
import argparse
import json
import os
import pickle
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paper_posthoc4 as P4  # noqa: E402
import argonne_reader as AR  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402


class H50b(P4.ScenSigWin):
    MODE = "S_H50"

    def at(self, t):
        g, tr, x = super().at(t)
        if not g and not np.isfinite(tr):
            tr = float(t - self.t[0])
        return g, tr, x


def init_jan(prm, Rr, mode):
    R._init_run(prm, Rr, 3, None, None, "approach", None, "entry"); R.SigWin = H50b


def init_arg(side, prm, Rr, mode):
    AR.init_run(side, prm, Rr, 3, "approach", "entry"); R.SigWin = H50b


def cycle_median(I):
    u = set()
    for f in I.file.unique():
        for e in pickle.load(open(f, "rb"))["episodes"]:
            t = np.array([s[0] for s in e["signal"]]); p = np.array([R.P_PH <= (set(s[1].split("-")) - {"none"}) for s in e["signal"]], bool)
            if len(p) > 1:
                u |= {round(float(x), 1) for x in t[1:][~p[:-1] & p[1:]]}
    d = np.diff(sorted(u)); d = d[(d > 30) & (d < 300)]
    return float(np.median(d))


def affected(I):
    """crossings whose window opens in P green and whose approach starts before the first observed P-green start"""
    out = set()
    for f in I.file.unique():
        for e in pickle.load(open(f, "rb"))["episodes"]:
            t = np.array([s[0] for s in e["signal"]]); p = np.array([R.P_PH <= (set(s[1].split("-")) - {"none"}) for s in e["signal"]], bool)
            if len(p) and p[0]:
                on = t[1:][~p[:-1] & p[1:]] if len(p) > 1 else np.zeros(0)
                out.add((e["episode_id"], float(on[0]) if len(on) else np.inf))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=20); a = ap.parse_args()
    fz, bad = P4.JRun.frozen_check()
    if bad:
        raise SystemExit(f"frozen files changed: {bad}")
    P = {k: Z.Params(**v) for k, v in fz["arms"].items()}
    cwj = AR.crosswalks(); W = {}; meta = {}; aff = {}
    for site, side in [("first", None)] + [("second", s) for s in cwj["crosswalks"]]:
        t0 = time.time()
        if side is None:
            I = P4.jan_index(); Rr = float(fz["R_red_median_s"]); init = init_jan; mk = lambda prm, Rx: (prm, Rx, None)  # noqa: E731
        else:
            AR.set_side(side); I = P4.arg_index(side); Rr = float(cwj["mapping"][side]["R"]); init = init_arg
            mk = lambda prm, Rx, s=side: (s, prm, Rx, None)  # noqa: E731
        tag = "jan" if side is None else side
        cyc = cycle_median(I); meta[tag] = {"cycle_median_s": cyc, "R": Rr, "R_H50b": Rr + cyc}
        tasks = [(f, set(g.episode_id)) for f, g in I.groupby("file")]
        for arm in ("L_frozen", "Z_published"):
            D = P4.go(init, mk(P[arm], Rr + cyc), tasks, a.workers, os.path.join(P4.OUT, f"runs_{tag}_{arm}_S_H50b.csv"), side)
            W.setdefault((site, f"{arm}|S_H50b"), []).append(D)
            for s in ("S_W7", "S_H50"):
                W.setdefault((site, f"{arm}|{s}"), []).append(pd.read_csv(os.path.join(P4.OUT, f"runs_{tag}_{arm}_{s}.csv")))
        A = affected(I)
        aff.setdefault(site, set())
        for arm in ("L_frozen",):
            D = pd.read_csv(os.path.join(P4.OUT, f"runs_{tag}_{arm}_S_W7.csv"))
            first_on = dict(A)
            hit = D[D.episode_id.isin(first_on) & (D.t_start < D.episode_id.map(first_on))]
            aff[site] |= set(hit.episode_id)
        print(f"{tag}: {(time.time() - t0) / 60:.1f} min, cycle {cyc:.1f} s", flush=True)
    W = {k: pd.concat(v, ignore_index=True) for k, v in W.items()}
    res = {"meta": meta, "affected_crossings": {k: len(v) for k, v in aff.items()}}
    for site in ("first", "second"):
        S = {k[1]: v for k, v in W.items() if k[0] == site}; r = {}
        r["L - Z | S_H50 (t_s = 0 when unknown; R unchanged; as reported)"] = P4.paired(S["L_frozen|S_H50"], S["Z_published|S_H50"])
        r["L - Z | S_H50b (R + cycle; unknown t_R at its lower bound)"] = P4.paired(S["L_frozen|S_H50b"], S["Z_published|S_H50b"])
        keep = lambda D: D[~D.episode_id.isin(aff[site])]  # noqa: E731
        for s in ("S_W7", "S_H50"):
            r[f"L - Z | {s}, without window-opens-in-P-green crossings"] = P4.paired(keep(S[f"L_frozen|{s}"]), keep(S[f"Z_published|{s}"]))
        res[site] = r
    json.dump(res, open(os.path.join(P4.OUT, "sens.json"), "w"), indent=1, default=float)
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
