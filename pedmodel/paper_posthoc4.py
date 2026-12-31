"""Seventh post-hoc round (PROTOCOL, rules written 2026-11-30 before these runs): curb-rule baselines and
pedestrian-signal scenarios on the two locked test sets. Companion runner: replay.py, the frozen files and the locked
runs are not changed; the scenario signal is swapped in inside the worker processes only.

  py -3.12 pedmodel/paper_posthoc4.py [--workers 8]   -> output/paper/posthoc/posthoc4/ (runs_*.csv, posthoc4.json)
"""
import argparse
import glob
import json
import os
import sys
import time
import zlib
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import argonne_reader as AR  # noqa: E402
import argonne_run as ARun  # noqa: E402
import january_reader as JR  # noqa: E402
import january_run as JRun  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402
from step2_compare import KEY, boot  # noqa: E402

O = os.path.join(HERE, "output")
JAN = os.path.join(O, "phase7_january_2026-11-24_22-04")
ARG = os.path.join(O, "phase7_argonne_2026-11-25_13-27")
OUT = os.path.join(O, "paper", "posthoc", "posthoc4"); os.makedirs(OUT, exist_ok=True)
D3_CONST = -2.192564736658172           # logit(0.10042), 40,460 development curb decisions (event hours and days out)
ZERO = dict(d0=0.0, d1=0.0, d2=0.0, d4=0.0, d5=0.0)
SCEN = ["S_E3", "S_E7", "S_W7", "S_H50"]


# ---- scenario signal (worker side)
class ScenSigWin(R.SigWin):
    MODE = None

    def __init__(self, sig, Rr):
        super().__init__(sig, Rr)
        p = np.asarray(self.pall, bool)
        self.p_on = self.t[1:][~p[:-1] & p[1:]] if len(p) > 1 else np.zeros(0)
        if len(p) and p[0]:                                     # window starts inside P green: its start is unknown
            self.p_on = np.r_[self.t[0] - 1e6, self.p_on]
        m = self.MODE
        if m == "S_H50":
            self.shown = np.array([zlib.crc32(str(int(round(s))).encode()) % 2 == 0 for s in self.p_on], bool)

    def _last_on(self, t):
        j = np.searchsorted(self.p_on, t, "right") - 1
        return j

    def at(self, t):
        green, t_red, g = super().at(t)
        m = self.MODE
        if m in ("S_E3", "S_E7"):
            s = 3.0 if m == "S_E3" else 7.0
            k = np.searchsorted(self.p_on, t, "right")
            if not green and k < len(self.p_on) and self.p_on[k] - t <= s:
                return True, float("nan"), g
            return green, t_red, g
        if m == "S_W7":
            j = self._last_on(t)
            if j < 0:
                return green, t_red, g
            w_end = self.p_on[j] + 7.0
            if green and t < w_end:
                return True, float("nan"), g
            return False, float(t - w_end), g
        if m == "S_H50":
            j = self._last_on(t)
            if green and j >= 0 and not self.shown[j]:
                green = False
            # t_R from the end of the last walk shown
            ends = self.p_end
            shown_ends = [e for e in ends if e <= t and self._shown_before(e)]
            if green:
                return True, float("nan"), g
            if shown_ends:
                return False, float(t - shown_ends[-1]), g
            return False, float("nan"), g
        return green, t_red, g

    def _shown_before(self, e):
        j = np.searchsorted(self.p_on, e, "right") - 1
        return j >= 0 and bool(self.shown[j])


def init_jan(prm, Rr, mode):
    R._init_run(prm, Rr, 3, None, None, "approach", None, "entry")
    if mode:
        ScenSigWin.MODE = mode; R.SigWin = ScenSigWin


def init_arg(side, prm, Rr, mode):
    AR.init_run(side, prm, Rr, 3, "approach", "entry")
    if mode:
        ScenSigWin.MODE = mode; R.SigWin = ScenSigWin


# ---- inputs
def jan_index():
    U, _, _ = JR.load_unknown()
    flags = {tuple(x) for x in json.load(open(os.path.join(JAN, "run_log.json")))["event_hours"]}
    I = JRun.index(U, flags)
    return I[I.eligible & ~I.event_hour]


def arg_index(side):
    U = np.array(json.load(open(AR.UNKNOWN))["intervals_epoch_s"], float).reshape(-1, 2)
    flags = {tuple(x) for x in json.load(open(os.path.join(ARG, "run_log.json")))["event_hours"]}
    AR.set_side(side); key = R.code_key(); d = os.path.join(ARun.CACHE, "ctx", side)
    I = ARun.index(AR.test_jobs(), d, key, U, flags)
    return I[I.eligible & ~I.event_hour]


def p_green_median(I):
    import pickle
    d = []
    for f in I.file.unique():
        for e in pickle.load(open(f, "rb"))["episodes"]:
            t = np.array([s[0] for s in e["signal"]]); p = np.array([R.P_PH <= (set(s[1].split("-")) - {"none"}) for s in e["signal"]], bool)
            if len(p) < 2:
                continue
            on = t[1:][~p[:-1] & p[1:]]; off = t[1:][p[:-1] & ~p[1:]]
            j = np.searchsorted(off, on); ok = j < len(off); d += list(off[j[ok]] - on[ok])
    d = np.array(d); d = d[(d > 0) & (d < 200)]
    return float(np.median(d))


def go(init, initargs, tasks, workers, path, side=None):
    if os.path.exists(path):
        return pd.read_csv(path)
    rows = []
    with Pool(workers, initializer=init, initargs=initargs) as pool:
        for r in pool.imap_unordered(R.run_file, tasks):
            rows += r
    D = pd.DataFrame(rows)
    if side:
        D["crosswalk"] = side
    D.to_csv(path + ".part", index=False); os.replace(path + ".part", path)
    return D


def summary(D):
    e = D.sim_t_in_err.abs()
    return {"runs": int(len(D)), "entered": int(e.notna().sum()), "mean_abs_s": float(e.mean()), "median_abs_s": float(e.median()),
            "within_2s": float((e <= 2).sum() / e.notna().sum())}


def paired(A, B):
    J = A.merge(B, on=KEY, suffixes=("_a", "_b"))
    d = J.sim_t_in_err_a.abs() - J.sim_t_in_err_b.abs(); est, lo, hi = boot(d, J.episode_id)
    return {"est": est, "lo": lo, "hi": hi, "runs": int(d.notna().sum()), "crossings": int(J.episode_id[d.notna()].nunique())}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=8); a = ap.parse_args()
    fz, bad = JRun.frozen_check()
    if bad:
        raise SystemExit(f"frozen files changed: {bad}")
    P = {k: Z.Params(**v) for k, v in fz["arms"].items()}; L, Zp = P["L_frozen"], P["Z_published"]
    base = {"B_arrive": replace(L, **ZERO, d3=20.0), "B_wait": replace(L, **ZERO, d3=-20.0), "B_const": replace(L, **ZERO, d3=D3_CONST)}
    cwj = AR.crosswalks(); res = {"meta": {"d3_const": D3_CONST}}
    sites = [("first", None)] + [("second", s) for s in cwj["crosswalks"]]
    W = {}
    for site, side in sites:
        t0 = time.time()
        if side is None:
            I = jan_index(); Rr = float(fz["R_red_median_s"]); init = init_jan; mk = lambda prm, Rx, m: (prm, Rx, m)  # noqa: E731
            locked = {k: pd.read_csv(os.path.join(JAN, f"runs_{k}_approach.csv")) for k in ("L_frozen", "Z_published")}
        else:
            if not os.path.exists(os.path.join(ARG, side, "runs_L_frozen_approach.csv")):
                continue
            I = arg_index(side); Rr = float(cwj["mapping"][side]["R"]); init = init_arg; mk = lambda prm, Rx, m, s=side: (s, prm, Rx, m)  # noqa: E731
            locked = {k: pd.read_csv(os.path.join(ARG, side, f"runs_{k}_approach.csv")) for k in ("L_frozen", "Z_published")}
        keep = set(I.episode_id); tasks = [(f, set(g.episode_id)) for f, g in I.groupby("file")]
        tag = "jan" if side is None else side
        gmed = p_green_median(I) if side is None else (AR.set_side(side) or p_green_median(I))
        res["meta"][f"{tag} P green median s"] = gmed; res["meta"][f"{tag} R"] = Rr
        arms = {k: v[v.episode_id.isin(keep)] for k, v in locked.items()}
        for b, prm in base.items():
            arms[b] = go(init, mk(prm, Rr, None), tasks, a.workers, os.path.join(OUT, f"runs_{tag}_{b}.csv"), side)
        for s in SCEN:
            Rx = {"S_E3": Rr - 3, "S_E7": Rr - 7, "S_W7": Rr + gmed - 7, "S_H50": Rr}[s]
            for nm, prm in (("L_frozen", L), ("Z_published", Zp)):
                arms[f"{nm}|{s}"] = go(init, mk(prm, Rx, s), tasks, a.workers, os.path.join(OUT, f"runs_{tag}_{nm}_{s}.csv"), side)
        for k, v in arms.items():
            v = v.copy(); v["crosswalk"] = tag; W.setdefault((site, k), []).append(v)
        print(f"{tag}: {len(keep)} crossings, {(time.time() - t0) / 60:.1f} min", flush=True)
    W = {k: pd.concat(v, ignore_index=True) for k, v in W.items()}
    for site in ("first", "second"):
        S = {k[1]: v for k, v in W.items() if k[0] == site}
        r = {"summary": {k: summary(v) for k, v in S.items()}}
        for b in base:
            r[f"L_frozen - {b}"] = paired(S["L_frozen"], S[b]); r[f"Z_published - {b}"] = paired(S["Z_published"], S[b])
        r["L_frozen - Z_published (as run)"] = paired(S["L_frozen"], S["Z_published"])
        for s in SCEN:
            r[f"L_frozen - Z_published | {s}"] = paired(S[f"L_frozen|{s}"], S[f"Z_published|{s}"])
        res[site] = r
    json.dump(res, open(os.path.join(OUT, "posthoc4.json"), "w"), indent=1, default=float)
    for site in ("first", "second"):
        print(f"== {site}")
        for k, v in res[site]["summary"].items():
            print(f"  {k:28s} n={v['runs']:5d} entered={v['entered']:5d} mean={v['mean_abs_s']:6.2f} median={v['median_abs_s']:6.2f} within2={v['within_2s']:.3f}")
        for k, v in res[site].items():
            if k != "summary":
                print(f"  {k:40s} {v['est']:+.2f} ({v['lo']:+.2f} to {v['hi']:+.2f}) {v['crossings']} crossings")


if __name__ == "__main__":
    main()
