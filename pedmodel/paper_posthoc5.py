"""Eighth post-hoc round (PROTOCOL, rules written 2026-11-30 before these runs). Companion of paper_posthoc4.py; the
frozen files, replay.py and all earlier runs are unchanged.

 1. Walk with ONE parallel phase (S_P1 / S_P2 = sorted(P)[0] / sorted(P)[1]): go when that phase is green; otherwise
    t_R = time since that phase last ended (NaN if it did not end inside the window, read as t_s = 0 as in the main
    harness); R = median red of that single phase over the site's test-crossing signal windows (each cycle once).
    Local and published coefficients unchanged; reported per crosswalk.
 2. Curb-rule baselines per crosswalk at the second site (saved runs).
 3. Baselines on two subsets (saved runs): approach start more than 5 s before the recorded entry; approach start
    outside P green (as-run signal).
 4. Wait-for-green with the published walking parameters (B_wait_Zwalk), against the published model.
 5. Non-entry counts (runs without a simulated curb entry) for every arm.
  py -3.12 pedmodel/paper_posthoc5.py [--workers 20]  -> output/paper/posthoc/posthoc5/posthoc5.json
"""
import argparse
import json
import os
import pickle
import sys
import time
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import paper_posthoc4 as P4  # noqa: E402
import argonne_reader as AR  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402

OUT = os.path.join(HERE, "output", "paper", "posthoc", "posthoc5"); os.makedirs(OUT, exist_ok=True)


class OnePhase(R.SigWin):
    PH = None

    def __init__(self, sig, Rr):
        super().__init__(sig, Rr)
        ph = self.PH
        self.one = np.array([ph in g for g in self.g], bool)
        o = self.one
        self.o_end = self.t[1:][o[:-1] & ~o[1:]] if len(o) > 1 else np.zeros(0)

    def at(self, t):
        i = int(np.searchsorted(self.t, t, "right") - 1)
        if i < 0:
            return False, float("nan"), set()
        if self.one[i]:
            return True, float("nan"), self.g[i]
        j = np.searchsorted(self.o_end, t, "right") - 1
        return False, (float(t - self.o_end[j]) if j >= 0 else float("nan")), self.g[i]


def _set(ph):
    OnePhase.PH = ph; R.SigWin = OnePhase


def init_jan(prm, Rr, ph):
    R._init_run(prm, Rr, 3, None, None, "approach", None, "entry")
    if ph:
        _set(ph)


def init_arg(side, prm, Rr, ph):
    AR.init_run(side, prm, Rr, 3, "approach", "entry")
    if ph:
        _set(ph)


def single_red(I, ph):
    u = {}
    for f in I.file.unique():
        for e in pickle.load(open(f, "rb"))["episodes"]:
            t = np.array([s[0] for s in e["signal"]]); o = np.array([ph in (set(s[1].split("-")) - {"none"}) for s in e["signal"]], bool)
            if len(o) < 2:
                continue
            on = t[1:][~o[:-1] & o[1:]]; off = t[1:][o[:-1] & ~o[1:]]
            j = np.searchsorted(on, off); ok = j < len(on)
            for a, b in zip(off[ok], on[j[ok]]):
                if 0 < b - a < 300:
                    u[round(float(a), 1)] = b - a
    return float(np.median(list(u.values()))), len(u)


def start_green(I, D):
    """True where the approach start falls in P green (as-run signal)"""
    E = {}
    for f in I.file.unique():
        for e in pickle.load(open(f, "rb"))["episodes"]:
            E[e["episode_id"]] = e["signal"]
    out = []
    for eid, t0 in zip(D.episode_id, D.t_start):
        out.append(bool(R.SigWin(E[eid], 86.0).at(t0)[0]) if eid in E else False)
    return np.array(out)


def summary(D):
    s = P4.summary(D); s["not_entered"] = s["runs"] - s["entered"]; return s


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=20); a = ap.parse_args()
    fz, bad = P4.JRun.frozen_check()
    if bad:
        raise SystemExit(f"frozen files changed: {bad}")
    P = {k: Z.Params(**v) for k, v in fz["arms"].items()}; L, Zp = P["L_frozen"], P["Z_published"]
    cwj = AR.crosswalks(); res = {"meta": {}}; W = {}
    for site, side in [("first", None)] + [("second", s) for s in cwj["crosswalks"]]:
        t0 = time.time()
        if side is None:
            I = P4.jan_index(); Rr = float(fz["R_red_median_s"]); init = init_jan; mk = lambda prm, Rx, ph: (prm, Rx, ph)  # noqa: E731
            locked = P4.JAN; tag = "jan"; cw = "north"
        else:
            AR.set_side(side); I = P4.arg_index(side); Rr = float(cwj["mapping"][side]["R"]); init = init_arg
            mk = lambda prm, Rx, ph, s=side: (s, prm, Rx, ph)  # noqa: E731
            locked = os.path.join(P4.ARG, side); tag = side; cw = {"roadA_pos": "A1", "roadA_neg": "A2", "roadB_pos": "B1", "roadB_neg": "B2"}[side]
        keep = set(I.episode_id); tasks = [(f, set(g.episode_id)) for f, g in I.groupby("file")]
        arms = {k: pd.read_csv(os.path.join(locked, f"runs_{k}_approach.csv")) for k in ("L_frozen", "Z_published")}
        arms = {k: v[v.episode_id.isin(keep)] for k, v in arms.items()}
        for b in ("B_arrive", "B_wait", "B_const"):
            arms[b] = pd.read_csv(os.path.join(P4.OUT, f"runs_{tag}_{b}.csv"))
        arms["B_wait_Zwalk"] = P4.go(init, mk(replace(Zp, **P4.ZERO, d3=-20.0), Rr, None), tasks, a.workers, os.path.join(OUT, f"runs_{tag}_B_wait_Zwalk.csv"), side)
        meta = {"R": Rr}
        for k, ph in enumerate(sorted(R.P_PH)):
            Rs, n = single_red(I, ph); meta[f"S_P{k + 1}"] = {"phase": ph, "R_single": Rs, "cycles": n}
            for nm, prm in (("L_frozen", L), ("Z_published", Zp)):
                arms[f"{nm}|S_P{k + 1}"] = P4.go(init, mk(prm, Rs, ph), tasks, a.workers, os.path.join(OUT, f"runs_{tag}_{nm}_S_P{k + 1}.csv"), side)
        g = start_green(I, arms["L_frozen"]); sg = dict(zip(zip(arms["L_frozen"].episode_id, arms["L_frozen"].seed), g))
        for k_, v in arms.items():
            v = v.copy(); v["cw"] = cw
            v["early5"] = (v.obs_t_in - v.t_start) > 5.0
            v["start_green"] = [sg.get(x, False) for x in zip(v.episode_id, v.seed)]
            W.setdefault((site, k_), []).append(v)
        res["meta"][cw] = meta
        print(f"{tag}: {len(keep)} crossings, {(time.time() - t0) / 60:.1f} min", flush=True)
    W = {k: pd.concat(v, ignore_index=True) for k, v in W.items()}
    rules = ("Z_published", "B_arrive", "B_wait", "B_const")
    for site in ("first", "second"):
        S = {k[1]: v for k, v in W.items() if k[0] == site}; r = {}
        groups = [("all", None)] + ([(c, c) for c in ("A1", "A2", "B1", "B2")] if site == "second" else [])
        for gname, c in groups:
            f = (lambda D: D) if c is None else (lambda D, c=c: D[D.cw == c])
            r[gname] = {"summary": {k: summary(f(S[k])) for k in ("L_frozen",) + rules + ("B_wait_Zwalk",)},
                        "paired": {f"L_frozen - {b}": P4.paired(f(S["L_frozen"]), f(S[b])) for b in rules}}
            r[gname]["paired"]["Z_published - B_wait_Zwalk"] = P4.paired(f(S["Z_published"]), f(S["B_wait_Zwalk"]))
            r[gname]["paired"]["Z_published - B_wait"] = P4.paired(f(S["Z_published"]), f(S["B_wait"]))
            for k in (1, 2):
                r[gname]["paired"][f"L_frozen - Z_published | S_P{k}"] = P4.paired(f(S[f"L_frozen|S_P{k}"]), f(S[f"Z_published|S_P{k}"]))
                r[gname]["summary"][f"L_frozen|S_P{k}"] = summary(f(S[f"L_frozen|S_P{k}"])); r[gname]["summary"][f"Z_published|S_P{k}"] = summary(f(S[f"Z_published|S_P{k}"]))
        for nm, col, val in (("start more than 5 s before entry", "early5", True), ("start outside P green", "start_green", False)):
            f = lambda D, col=col, val=val: D[D[col] == val]  # noqa: E731
            r[nm] = {"summary": {k: summary(f(S[k])) for k in ("L_frozen",) + rules},
                     "paired": {f"L_frozen - {b}": P4.paired(f(S["L_frozen"]), f(S[b])) for b in rules}}
        res[site] = r
    json.dump(res, open(os.path.join(OUT, "posthoc5.json"), "w"), indent=1, default=float)
    print(json.dumps(res["meta"], indent=1))
    for site in ("first", "second"):
        for g, v in res[site].items():
            print(f"== {site} | {g}")
            for k, s in v["summary"].items():
                print(f"   {k:24s} runs {s['runs']:5d} not entered {s['not_entered']:4d} mean {s['mean_abs_s']:6.2f} median {s['median_abs_s']:6.2f} within2 {s['within_2s']:.3f}")
            for k, d in v["paired"].items():
                print(f"   {k:38s} {d['est']:+.2f} ({d['lo']:+.2f} to {d['hi']:+.2f}) {d['crossings']}")


if __name__ == "__main__":
    main()
