"""Checks on the seventh post-hoc round (paper_posthoc4.py), signal side only (no pedestrian data beyond the saved runs):
 1. S_H50: share of red seconds on the approach (t_start .. simulated curb entry) with no shown walk end in the window
    (t_R = NaN, read by the logit as t_s = 0), and the same share for the as-run signal.
 2. Windows that open inside P green (sentinel start): runs whose approach overlaps the stretch before the window's first
    observed P-green start (S_W7: t_R ~ 1e6; S_H50: the sentinel cycle's shown/hidden flag is arbitrary).
 3. Median P green: weighted by overlapping crossings (as used) vs each cycle counted once.
  py -3.12 pedmodel/paper_posthoc4_check.py   -> output/paper/posthoc/posthoc4/check.json
"""
import json
import os
import pickle
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paper_posthoc4 as P4  # noqa: E402
import argonne_reader as AR  # noqa: E402
import replay as R  # noqa: E402


def episodes(I):
    out = {}
    for f in I.file.unique():
        for e in pickle.load(open(f, "rb"))["episodes"]:
            out[e["episode_id"]] = e
    return out


def scan(I, tag, side):
    E = episodes(I); res = {}
    for mode in ("S_H50", "S_W7", None):
        for arm in ("L_frozen", "Z_published"):
            if mode is None:
                if arm != "L_frozen":
                    continue
                D = pd.read_csv(os.path.join(P4.JAN if side is None else os.path.join(P4.ARG, side), "runs_L_frozen_approach.csv"))
            else:
                D = pd.read_csv(os.path.join(P4.OUT, f"runs_{tag}_{arm}_{mode}.csv"))
            D = D[D.episode_id.isin(E)]
            red = nan = 0; touched = 0; sent_runs = 0
            P4.ScenSigWin.MODE = mode
            for r in D.itertuples():
                ep = E[r.episode_id]
                sw = P4.ScenSigWin(ep["signal"], 86.0) if mode else R.SigWin(ep["signal"], 86.0)
                t1 = r.sim_t_in if np.isfinite(r.sim_t_in) else r.t_start + 120
                ts = np.arange(r.t_start, t1, 1.0)
                hit = False
                for t in ts:
                    g, tr, _ = sw.at(t)
                    if not g:
                        red += 1; nan += not np.isfinite(tr)
                # sentinel: window opened inside P green, and the approach overlaps the time before the first real P-green start
                if mode and len(sw.p_on) and sw.p_on[0] < sw.t[0] - 1e5:
                    first_real = sw.p_on[1] if len(sw.p_on) > 1 else np.inf
                    if r.t_start < first_real:
                        hit = True
                    sent_runs += 1
                touched += hit
            res[f"{mode or 'as run'} | {arm}"] = {"runs": int(len(D)), "red_seconds": int(red), "nan_t_red_share": round(nan / max(red, 1), 4),
                                                   "runs_in_window_opening_in_P_green": int(sent_runs),
                                                   "runs_whose_approach_starts_before_first_real_P_green": int(touched)}
    # P green median: weighted (as used) vs each cycle once
    on_off = []
    for e in E.values():
        t = np.array([s[0] for s in e["signal"]]); p = np.array([R.P_PH <= (set(s[1].split("-")) - {"none"}) for s in e["signal"]], bool)
        if len(p) < 2:
            continue
        on = t[1:][~p[:-1] & p[1:]]; off = t[1:][p[:-1] & ~p[1:]]
        j = np.searchsorted(off, on); ok = j < len(off)
        on_off += [(round(a, 1), b - a) for a, b in zip(on[ok], off[j[ok]])]
    d = np.array([x[1] for x in on_off]); d = d[(d > 0) & (d < 200)]
    u = {}
    for a, b in on_off:
        if 0 < b < 200:
            u[a] = b
    res["P green median s: weighted by crossings (used) / each cycle once"] = [round(float(np.median(d)), 2), round(float(np.median(list(u.values()))), 2), len(u)]
    return res


def main():
    out = {}
    out["jan"] = scan(P4.jan_index(), "jan", None)
    for side in AR.crosswalks()["crosswalks"]:
        AR.set_side(side); out[side] = scan(P4.arg_index(side), side, side)
    json.dump(out, open(os.path.join(P4.OUT, "check.json"), "w"), indent=1)
    for k, v in out.items():
        print("==", k)
        for a, b in v.items():
            print("  ", a, b)


if __name__ == "__main__":
    main()
