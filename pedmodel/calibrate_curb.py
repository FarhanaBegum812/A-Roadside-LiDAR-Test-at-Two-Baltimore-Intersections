"""Phase 5 step 1: refit Zeng's stop/go logit (34)-(35) on the curb decisions of the north crosswalk (development data).

  py -3.12 tools/pedmodel/calibrate_curb.py            build the decision table (cached) and fit with 5 day folds

Decisions are the ones the simulator makes (zeng2017.step, ZENG_CHOICES #17): every 1 s from the first moment the
pedestrian is within 4 m of the curb, while the pedestrian green (ASSUMED: phases 4 and 8) is off, until the decision
is "go" or the green comes (censored: the model then goes on green). Recorded outcome at a decision: "go" if the person
is not standing (< 0.3 m/s) at any time between that decision and the curb entry, i.e. they set off within the next
second; somebody who never stops in the zone decides "go" at the first decision. Side entries (onto the crosswalk from
the roadway) have no curb decision and are left out (counted).
Inputs at each decision, as the simulator sees them: t_s = min(t_R, R - t_R) with R = median red length, M_veh =
nearest vehicle within 35 m stopped (< 0.5 m/s). The crosswalk length is constant at one crosswalk, so d2 stays at the
Beijing value and the intercept d3 absorbs the rest. C1: same rule and inputs, Beijing vs local parameters.

Output: output/phase5_curb_<date>/ curb.md, curb_params.json (per fold, fitted on the other folds, and on all days),
decisions.csv
"""
import json
import math
import os
import pickle
import sys
from datetime import datetime
from multiprocessing import Pool
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import folds as FO  # noqa: E402
import phase3_behavior as P3  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

TZ = ZoneInfo("America/New_York")
DEC_CACHE = os.path.join(HERE, "_cache_archive", "curb_decisions.csv")
PRM = Z.Params()


def decisions_of(ep, R):
    cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
    S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]; sp = np.hypot(S[:, 3], S[:, 4])
    obs = RP.summarize_path(t, x, y, sp, cw)
    if not (np.isfinite(obs["t_in"]) and np.isfinite(obs["t_out"])):
        return [], "no curb crossings"
    prog = ((np.c_[x, y] - cw.p0) @ cw.d - cw.near) * cw.sign
    k_in = int(np.searchsorted(t, obs["t_in"]))
    if (prog[:k_in] > 0).any():
        return [], "side entry"
    zone = np.where((prog[:k_in] > -PRM.decide_zone))[0]
    tau0 = t[zone[0]] if len(zone) else obs["t_in"]
    sw = RP.SigWin(ep["signal"], R)
    if sw.at(tau0)[0]:
        return [], "arrived on green"
    stopped = np.where((t >= tau0) & (t < obs["t_in"]) & (sp < 0.3))[0]
    t_last_stop = t[stopped[-1]] if len(stopped) else -np.inf
    V = [(RP.absolute(v["a"], ep)) for v in ep["vehs"]]
    rows, k = [], 0
    while True:
        tau = tau0 + k
        green, t_red, g = sw.at(tau)
        if green or tau > obs["t_in"] + 1:
            break
        i = int(np.clip(np.searchsorted(t, tau), 0, len(t) - 1)); p = np.array([x[i], y[i]])
        m_veh, dmin = 0, np.inf
        for a in V:
            if a[0, 0] <= tau <= a[-1, 0]:
                j = int(np.searchsorted(a[:, 0], tau)); j = min(j, len(a) - 1)
                d = math.hypot(a[j, 1] - p[0], a[j, 2] - p[1])
                if d <= PRM.view_r and d < dmin:
                    dmin = d; m_veh = int(math.hypot(a[j, 3], a[j, 4]) < PRM.veh_moving)
        tR = t_red if np.isfinite(t_red) else 0.0
        go = int(t_last_stop < tau + 1)
        rows.append({"episode_id": ep["episode_id"], "k": k, "t": tau, "go": go, "t_red": tR, "t_s": min(tR, max(R - tR, 0.0)),
                     "m_veh": m_veh, "label": RP.stage_label(sw, tau), "length": cw.length})
        if go:
            break
        k += 1
    return rows, "decisions" if rows else "entered on green"


def _file(path):
    R = RP.red_duration_median(); ctx = pickle.load(open(path, "rb")); out, why = [], []
    for ep in ctx["episodes"]:
        r, w = decisions_of(ep, R); out += r; why.append(w)
    return out, why


def build():
    if os.path.exists(DEC_CACHE):
        return pd.read_csv(DEC_CACHE), None
    files = [os.path.join(RP.CTX, f) for f in sorted(os.listdir(RP.CTX)) if f.endswith(".pkl")]
    rows, why = [], []
    with Pool(20) as pool:
        for r, w in pool.imap_unordered(_file, files):
            rows += r; why += w
    D = pd.DataFrame(rows)
    D["day"] = D.episode_id.str[:10]; D["hour"] = D.episode_id.str[11:13].astype(int)
    D.to_csv(DEC_CACHE, index=False)
    from collections import Counter
    return D, Counter(why)


CUES = ["after X, before P", "after P, before X"]          # dummies vs the conflicting-green decisions (cue test)
NAMES = {"const": "intercept", "t_s": "d0", "m_veh": "d1", "cue0": "d4", "cue1": "d5"}


def design(D, cues):
    X = pd.DataFrame({"const": 1.0, "t_s": D.t_s.astype(float), "m_veh": D.m_veh.astype(float)}, index=D.index)
    if cues:
        for i, c in enumerate(CUES):
            X[f"cue{i}"] = (D.label == c).astype(float)
    return X


def beijing(L, cols):
    b = {"const": PRM.d3 + PRM.d2 * L, "t_s": PRM.d0, "m_veh": PRM.d1}
    return np.array([b.get(c, 0.0) for c in cols])


def loglik(beta, X, go):
    z = np.clip(X.values @ beta, -50, 50); p = 1 / (1 + np.exp(-z))
    return float(np.sum(go * np.log(p) + (1 - go) * np.log(1 - p))), p


def calib(p, D):
    """predicted vs recorded go rate at the first decision, and the largest gap by signal stage (percentage points)"""
    first = (D.k == 0).values
    by = D.assign(p=p).groupby("label").agg(pred=("p", "mean"), rec=("go", "mean"))
    return float(p[first].mean()), float(D.go[first].mean()), float((by.pred - by.rec).abs().max())


def as_params(beta, cols, L):
    d = dict(zip([NAMES[c] for c in cols], map(float, beta)))
    d["d3"] = d.pop("intercept") - PRM.d2 * L
    return d


def main():
    import argparse
    import statsmodels.api as sm
    ap = argparse.ArgumentParser(); ap.add_argument("--cues", action="store_true", help="add the signal-stage cue (d4, d5)")
    cues = ap.parse_args().cues
    D, why = build()
    F = FO.load()["fold_of_day"]
    D = D[[(d, h) not in P3.EVENT_HOURS and d not in P3.EVENT_DAYS for d, h in zip(D.day, D.hour)]].copy()
    D["fold"] = D.day.map(F)
    L = float(D.length.iloc[0]); X_all = design(D, cues); cols = list(X_all.columns)
    out = os.path.join(HERE, "output", ("phase5_curb_cues_" if cues else "phase5_curb_") + datetime.now().strftime("%Y-%m-%d_%H-%M"))
    os.makedirs(out, exist_ok=True)
    res = {"cues": cues, "by_fold": {}, "beijing": as_params(beijing(L, cols), cols, L), "d2": PRM.d2, "length": L}
    lab = "local + signal-stage cue" if cues else "local"
    md = [f"# Phase 5 step 1: curb decision (stop/go logit), {lab}, north crosswalk, development data", "",
          f"{D.episode_id.nunique():,} pedestrians who reached the curb zone on red; {len(D):,} decisions; "
          f"{int(D.go.sum()):,} set off before the green ({D.groupby('episode_id').go.max().mean():.1%}). "
          + (f"Episodes by outcome: {dict(why)}." if why else ""), "",
          f"Held-out folds (fitted on the other four): log-likelihood per decision; go rate at the first decision (the curb "
          f"arrival) predicted vs recorded; largest gap between predicted and recorded go rate over the signal stages. "
          f"Beijing = Zeng (2017) Table 7 with the same inputs.", "",
          f"| fold | decisions | LL/decision Beijing | LL/decision {lab} | go at arrival: Beijing | {lab} | recorded | largest stage gap: Beijing | {lab} |",
          "|---|---|---|---|---|---|---|---|---|"]
    tot = {"b": 0.0, "l": 0.0, "n": 0}
    for f in range(FO.load()["k"]):
        tr, te = D.fold != f, D.fold == f
        fit = sm.Logit(D.go[tr].astype(float), X_all[tr]).fit(disp=0)
        b_loc = fit.params[cols].values
        llb, pb_ = loglik(beijing(L, cols), X_all[te], D.go[te]); lll, pl_ = loglik(b_loc, X_all[te], D.go[te])
        fb, rec, gb = calib(pb_, D[te]); fl, _, gl = calib(pl_, D[te])
        tot["b"] += llb; tot["l"] += lll; tot["n"] += int(te.sum())
        res["by_fold"][str(f)] = {**as_params(b_loc, cols, L), "se": fit.bse[cols].tolist(), "n_train": int(tr.sum())}
        md.append(f"| {f} | {int(te.sum()):,} | {llb / te.sum():.3f} | {lll / te.sum():.3f} | {fb:.1%} | {fl:.1%} | {rec:.1%} | "
                  f"{100 * gb:.1f} pts | {100 * gl:.1f} pts |")
    fa = sm.Logit(D.go.astype(float), X_all).fit(disp=0)
    res["all_days"] = {**as_params(fa.params[cols].values, cols, L), "se": fa.bse[cols].tolist()}
    md += ["", f"Pooled held-out LL per decision: Beijing {tot['b'] / tot['n']:.3f}, {lab} {tot['l'] / tot['n']:.3f}.", "",
           f"| coefficient | Beijing (Zeng 2017 Table 7) | {lab}, all development days (se) |", "|---|---|---|"]
    desc = {"const": f"d2 x length + d3 (length {L:.1f} m)", "t_s": "d0 (t_s = min(t_R, R - t_R))", "m_veh": "d1 (nearest vehicle stopped)",
            "cue0": "d4 (after X, before P)", "cue1": "d5 (after P, before X)"}
    bj = beijing(L, cols)
    for c, b in zip(cols, bj):
        md.append(f"| {desc[c]} | {b:.2f} | {fa.params[c]:.3f} ({fa.bse[c]:.3f}) |")
    g = D.groupby("label").agg(decisions=("go", "size"), go_rate=("go", "mean"))
    md += ["", "Decisions by vehicle signal stage:", "", "| stage at the decision | decisions | share go |", "|---|---|---|"] +           [f"| {i} | {int(r.decisions):,} | {r.go_rate:.1%} |" for i, r in g.iterrows()]
    NL = chr(10)
    open(os.path.join(out, "curb.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    json.dump(res, open(os.path.join(out, "curb_params.json"), "w"), indent=1)
    D.to_csv(os.path.join(out, "decisions.csv"), index=False)
    print(NL.join(md)); print("->", out)


if __name__ == "__main__":
    main()
