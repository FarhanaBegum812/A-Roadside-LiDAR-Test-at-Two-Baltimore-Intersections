"""Phase 5 step 3 (C4): fit the median decision (PROTOCOL "Step 3 rules", written 2026-11-24 before any fit).

  py -3.12 pedmodel/calibrate_median.py            decision table (cached) + A1 and A2 fits by whole-day fold

Rows (development data, north, event hours and Dec 19 out, side entries out, both curbs and the far-lane entry seen):
  arrival  = crossing the near refuge edge in the walking direction; y = 1 if no continuous stop (< 0.3 m/s, >= 1 s)
             inside the refuge before the far-lane entry;
  waiting  = for a stopper, every second from 1 s after the stop starts while still stopped; y = 1 if the stop ends
             within that second (restart = first sample after the stop). Only the first stop is used.
Inputs at each row, as the simulator sees them: t_s = min(t_R, R - t_R) (0 on P green), M_veh = nearest vehicle within
35 m stopped (< 0.5 m/s), P green (ASSUMED phases 4 and 8), vehicle stage, arrival indicator.
A1 = const + arrival + t_s + M_veh + P green; A2 = A1 + (after X, before P) + (after P, before X), X green = reference.
Stopping location per fold and direction = training median distance from the stop start to the far refuge edge.

Output: output/phase5_median_gap_<date>/ median.md, median_A1/A2/A3.json (by_fold, all_days), decisions.csv
(step 3 outputs, A1/A2 only, are in output/phase5_median_2026-11-24; step 3b adds A3 = A2 + far-lane gap, median_gap.py)
"""
import json
import math
import os
import pickle
import sys
from datetime import datetime
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import folds as FO  # noqa: E402
import median_gap as MG  # noqa: E402
import phase3_behavior as P3  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

PRM = Z.Params()
CACHE = os.path.join(HERE, "_cache_archive", "median_decisions_v2.csv")   # v2: + far-lane gap (step 3b)
COLS = {"A1": ["const", "arrival", "t_s", "m_veh", "green"], "A2": ["const", "arrival", "t_s", "m_veh", "green", "cue0", "cue1"],
        "A3": ["const", "arrival", "t_s", "m_veh", "green", "cue0", "cue1", "gap"]}
PNAME = {"const": "m_const", "arrival": "m_arr", "t_s": "m_ts", "m_veh": "m_veh", "green": "m_green", "cue0": "m_c0", "cue1": "m_c1", "gap": "m_gap"}
CUES = ("after X, before P", "after P, before X")


def inputs(ep, V, sw, R, tau, p, cw):
    green, t_red, _ = sw.at(tau)
    tR = t_red if (np.isfinite(t_red) and not green) else 0.0
    m_veh, dmin = 0, np.inf; vp, vv = [], []
    for a in V:
        if a[0, 0] <= tau <= a[-1, 0]:
            j = min(int(np.searchsorted(a[:, 0], tau)), len(a) - 1)
            d = math.hypot(a[j, 1] - p[0], a[j, 2] - p[1])
            if d <= PRM.view_r and d < dmin:
                dmin = d; m_veh = int(math.hypot(a[j, 3], a[j, 4]) < PRM.veh_moving)
            vp.append([np.interp(tau, a[:, 0], a[:, c]) for c in (1, 2)]); vv.append([np.interp(tau, a[:, 0], a[:, c]) for c in (3, 4)])
    return {"t": tau, "green": int(green), "t_s": min(tR, max(R - tR, 0.0)), "m_veh": m_veh, "label": RP.stage_label(sw, tau),
            "gap": MG.far_lane_gap(np.array(vp), np.array(vv), cw)}   # step 3b: state interpolated at tau (no look-ahead)


def rows_of(ep, R):
    d, h = ep["episode_id"][:10], int(ep["episode_id"][11:13])
    if d in P3.EVENT_DAYS or (d, h) in P3.EVENT_HOURS or d == "2025-12-19":
        return [], "event"
    cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
    S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]; sp = np.hypot(S[:, 3], S[:, 4])
    o = RP.summarize_path(t, x, y, sp, cw)
    if not (np.isfinite(o["t_in"]) and np.isfinite(o["t_out"]) and np.isfinite(o["t_far"])):
        return [], "incomplete track"
    s = (np.c_[x, y] - cw.p0) @ cw.d; l = (np.c_[x, y] - cw.p0) @ cw.n
    k_in = int(np.searchsorted(t, o["t_in"]))
    if ((s[:k_in] - cw.near) * cw.sign > 0).any() or abs(np.interp(o["t_in"], t, l)) > cw.half + 3:
        return [], "side entry"
    ne, fe = Z.median_edges(cw)
    t_arr = RP.cross_time(t, s, ne, cw.sign, after=o["t_in"])
    if not np.isfinite(t_arr):
        return [], "no refuge arrival"
    sw = RP.SigWin(ep["signal"], R); V = [RP.absolute(v["a"], ep) for v in ep["vehs"]]
    P = lambda q: (float(np.interp(q, t, x)), float(np.interp(q, t, y)))   # noqa: E731
    m = (s > cw.median[0]) & (s < cw.median[1]) & (sp < 0.3) & (t >= t_arr) & (t <= o["t_far"])
    idx = np.where(m)[0]
    runs = [r for r in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1) if len(r) and t[r[-1]] - t[r[0]] >= 1.0] if len(idx) else []
    base = {"episode_id": ep["episode_id"], "direction": ep["direction"]}
    out = [{**base, "arrival": 1, "k": 0, "y": int(not runs), "stop_dist": np.nan, **inputs(ep, V, sw, R, t_arr, P(t_arr), cw)}]
    if runs:
        r = runs[0]; t0 = t[r[0]]; tre = t[min(r[-1] + 1, len(t) - 1)]
        out[0]["stop_dist"] = float((fe - s[r[0]]) * cw.sign)
        k = 1
        while t0 + k < tre:
            tau = t0 + k
            out.append({**base, "arrival": 0, "k": k, "y": int(tre <= tau + 1), "stop_dist": np.nan, **inputs(ep, V, sw, R, tau, P(tau), cw)})
            k += 1
    return out, "used"


def _file(path):
    R = RP.red_duration_median(); ctx = pickle.load(open(path, "rb")); rows, why = [], []
    for ep in ctx["episodes"]:
        r, w = rows_of(ep, R); rows += r; why.append(w)
    return rows, why


def build():
    if os.path.exists(CACHE):
        return pd.read_csv(CACHE), None
    files = [os.path.join(RP.CTX, f) for f in sorted(os.listdir(RP.CTX)) if f.endswith(".pkl")]
    rows, why = [], []
    with Pool(20) as pool:
        for r, w in pool.imap_unordered(_file, files):
            rows += r; why += w
    D = pd.DataFrame(rows).sort_values(["episode_id", "k"]).reset_index(drop=True)
    D["day"] = D.episode_id.str[:10]
    D.to_csv(CACHE, index=False)
    from collections import Counter
    return D, Counter(why)


def design(D, arm):
    X = pd.DataFrame({"const": 1.0, "arrival": D.arrival.astype(float), "t_s": D.t_s.astype(float), "m_veh": D.m_veh.astype(float),
                      "green": D.green.astype(float), "cue0": (D.label == CUES[0]).astype(float), "cue1": (D.label == CUES[1]).astype(float), "gap": D.gap.astype(float) if "gap" in D else np.nan},
                     index=D.index)
    return X[COLS[arm]]


def loglik(beta, X, y):
    z = np.clip(X.values @ beta, -50, 50); p = 1 / (1 + np.exp(-z))
    return float(np.sum(y * np.log(p) + (1 - y) * np.log(1 - p))), p


def stop_dists(D):
    a = D[(D.arrival == 1) & D.stop_dist.notna()]
    g = a.groupby("direction").stop_dist.median()
    return {"med_stop_pos": float(g.get("p0->p1", PRM.med_stop_pos)), "med_stop_neg": float(g.get("p1->p0", PRM.med_stop_neg))}


def main():
    import statsmodels.api as sm
    D, why = build()
    F = FO.load()["fold_of_day"]; k = FO.load()["k"]; D["fold"] = D.day.map(F)
    out = os.path.join(HERE, "output", "phase5_median_gap_" + datetime.now().strftime("%Y-%m-%d"))   # step 3b output (A1-A3)
    os.makedirs(out, exist_ok=True)
    A = D[D.arrival == 1]; W = D[D.arrival == 0]
    AR = list(COLS); p_ = float(D[D.arrival == 1].y.mean()); q_ = float(D[D.arrival == 0].y.mean())
    md = ["# Phase 5 step 3 / 3b (C4): median decision fit, north, development data", "",
          f"{len(A):,} refuge arrivals ({int((A.y == 0).sum()):,} stops, {1 - A.y.mean():.1%}); {len(W):,} waiting seconds "
          f"({int(W.y.sum()):,} restarts). " + (f"Episodes: {dict(why)}." if why else "(decision table from cache)"), "",
          "Held-out folds (each fitted on the other four): log-likelihood per decision, arrivals and waiting seconds separately.", "",
          "| fold | arrivals | waiting s | " + " | ".join(f"LL/arrival {a}" for a in AR) + " | " + " | ".join(f"LL/waiting s {a}" for a in AR)
          + " | stop distance p0->p1 / p1->p0 m |", "|---" * (4 + 2 * len(AR)) + "|"]
    res = {a: {"arm": a, "by_fold": {}} for a in COLS}; ll = {a: {"arr": 0.0, "wait": 0.0} for a in COLS}; pred = {a: np.zeros(len(D)) for a in COLS}
    for f in range(k):
        tr, te = (D.fold != f).values, (D.fold == f).values; sd = stop_dists(D[tr]); cells = []
        for a in COLS:
            X = design(D, a); fit = sm.Logit(D.y[tr].astype(float), X[tr]).fit(disp=0)
            b = fit.params[COLS[a]].values; _, p = loglik(b, X[te], D.y[te]); pred[a][te] = p
            yy = D.y[te].values; arr = D.arrival[te].values == 1
            la = float(np.sum(yy[arr] * np.log(p[arr]) + (1 - yy[arr]) * np.log(1 - p[arr])))
            lw = float(np.sum(yy[~arr] * np.log(p[~arr]) + (1 - yy[~arr]) * np.log(1 - p[~arr])))
            ll[a]["arr"] += la; ll[a]["wait"] += lw; cells.append((la / arr.sum(), lw / (~arr).sum()))
            res[a]["by_fold"][str(f)] = {"med_on": True, **{PNAME[c]: float(v) for c, v in zip(COLS[a], b)}, **sd,
                                         "se": dict(zip([PNAME[c] for c in COLS[a]], map(float, fit.bse[COLS[a]]))), "n_train": int(tr.sum())}
        nA = int((te & (D.arrival == 1).values).sum()); nW = int((te & (D.arrival == 0).values).sum())
        md.append(f"| {f} | {nA:,} | {nW:,} | " + " | ".join(f"{c[0]:.3f}" for c in cells) + " | " + " | ".join(f"{c[1]:.3f}" for c in cells)
                  + f" | {sd['med_stop_pos']:.2f} / {sd['med_stop_neg']:.2f} |")
    md += ["", "Pooled held-out LL per decision: arrivals " + ", ".join(f"{a} {ll[a]['arr'] / len(A):.3f}" for a in AR)
           + f" (base rate {p_ * np.log(p_) + (1 - p_) * np.log(1 - p_):.3f}); waiting seconds " + ", ".join(f"{a} {ll[a]['wait'] / len(W):.3f}" for a in AR)
           + f" (base rate {q_ * np.log(q_) + (1 - q_) * np.log(1 - q_):.3f}).", "",
           "Calibration on held-out folds: predicted vs recorded proceed rate by vehicle stage.", "",
           "| decision | stage | n | recorded | " + " | ".join(AR) + " |", "|---" * (4 + len(AR)) + "|"]
    for nm, msk in (("arrival (continue)", D.arrival == 1), ("waiting (restart within 1 s)", D.arrival == 0)):
        for lab, g in D[msk].groupby("label"):
            i = g.index
            md.append(f"| {nm} | {lab} | {len(g):,} | {g.y.mean():.3f} | " + " | ".join(f"{pred[a][i].mean():.3f}" for a in AR) + " |")
    md += ["", "| coefficient | " + " | ".join(f"{a} all days (se)" for a in AR) + " |", "|---" * (1 + len(AR)) + "|"]
    fa = {}
    for a in COLS:
        X = design(D, a); fa[a] = sm.Logit(D.y.astype(float), X).fit(disp=0)
        res[a]["all_days"] = {"med_on": True, **{PNAME[c]: float(v) for c, v in zip(COLS[a], fa[a].params[COLS[a]])}, **stop_dists(D)}
    for c in COLS[AR[-1]]:
        cell = lambda a: f"{fa[a].params[c]:.3f} ({fa[a].bse[c]:.3f})" if c in COLS[a] else ""   # noqa: E731
        md.append(f"| {PNAME[c]} ({c}) | " + " | ".join(cell(a) for a in AR) + " |")
    NL = chr(10)
    open(os.path.join(out, "median.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    for a in COLS:
        json.dump(res[a], open(os.path.join(out, f"median_{a}.json"), "w"), indent=1)
    D.to_csv(os.path.join(out, "decisions.csv"), index=False)
    print(NL.join(md)); print("->", out)


if __name__ == "__main__":
    main()
