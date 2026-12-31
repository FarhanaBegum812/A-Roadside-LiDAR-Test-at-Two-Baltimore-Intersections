"""Phase 5 arrival decision test (PROTOCOL "Arrival decision test", detailed rules 2026-11-24).

  py -3.12 tools/pedmodel/calibrate_arrival.py

Rows = the step 1 curb decision table (same exclusions, labels, inputs). Approach seen = first stored track sample
outside the 4 m zone. Arrival model: k = 0 decisions of approach-seen pedestrians. Waiting model: all k >= 1 decisions.
Baseline B0: step 1 local + cue (one model on all decisions). Held-out folds as in step 1.

Output: output/phase5_arrival_<date>/ arrival.md, arrival_params.json (by_fold: waiting d0,d1,d3,d4,d5 + arrival
d0a,d1a,d3a,d4a,d5a + arr_on), approach_seen.csv
"""
import json
import os
import pickle
import sys
from datetime import datetime
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import calibrate_curb as CC  # noqa: E402
import folds as FO  # noqa: E402
import phase3_behavior as P3  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

SEEN_CACHE = os.path.join(HERE, "_cache_archive", "curb_approach_seen.csv")


def _file(path):
    ctx = pickle.load(open(path, "rb")); out = []
    for ep in ctx["episodes"]:
        cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
        S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]; sp = np.hypot(S[:, 3], S[:, 4])
        prog = ((np.c_[x, y] - cw.p0) @ cw.d - cw.near) * cw.sign
        z = np.where(prog > -CC.PRM.decide_zone)[0]
        slow1 = bool(len(z)) and bool(((t >= t[z[0]]) & (t < t[z[0]] + 1.0) & (sp < 0.3)).any())
        out.append({"episode_id": ep["episode_id"], "first_prog": float(prog[0]),
                    "approach_seen": bool(prog[0] <= -CC.PRM.decide_zone), "slow_first_s": slow1})
    return out


def approach_seen():
    if os.path.exists(SEEN_CACHE):
        return pd.read_csv(SEEN_CACHE)
    files = [os.path.join(RP.CTX, f) for f in sorted(os.listdir(RP.CTX)) if f.endswith(".pkl")]
    rows = []
    with Pool(20) as pool:
        for r in pool.imap_unordered(_file, files):
            rows += r
    A = pd.DataFrame(rows); A.to_csv(SEEN_CACHE, index=False)
    return A


def metrics(p, y):
    p = np.clip(np.asarray(p, float), 1e-12, 1 - 1e-12); y = np.asarray(y, float)
    return {"n": len(y), "ll": float(np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))), "brier": float(np.mean((p - y) ** 2)),
            "pred": float(p.mean()), "rec": float(y.mean()), "acc": float(np.mean((p >= 0.5) == (y == 1)))}


def main():
    import statsmodels.api as sm
    D, _ = CC.build()
    D = D[[(d, h) not in P3.EVENT_HOURS and d not in P3.EVENT_DAYS for d, h in zip(D.day, D.hour)]].copy()
    F = FO.load()["fold_of_day"]; D["fold"] = D.day.map(F)
    A = approach_seen().set_index("episode_id")
    D = D.join(A[["approach_seen", "slow_first_s"]], on="episode_id")
    assert D.approach_seen.notna().all()
    D["approach_seen"] = D.approach_seen.astype(bool)
    L = float(D.length.iloc[0]); X = CC.design(D, True); cols = list(X.columns)
    arr = (D.k == 0) & D.approach_seen; wai = D.k >= 1; first_in = (D.k == 0) & ~D.approach_seen
    out = os.path.join(HERE, "output", "phase5_arrival_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    groups = {"approach-seen first decisions (arrival model vs B0)": (arr, "arr"),
              "inside-zone first decisions (waiting model vs B0; in neither fit)": (first_in, "wai"),
              "later decisions k >= 1 (waiting model vs B0)": (wai, "wai")}
    P = {k: np.full(len(D), np.nan) for k in ("b0", "arr", "wai")}
    res = {"by_fold": {}, "rule": "PROTOCOL Arrival decision test, detailed rules 2026-11-24"}
    for f in range(FO.load()["k"]):
        tr, te = (D.fold != f).values, (D.fold == f).values
        fits = {"b0": sm.Logit(D.go[tr].astype(float), X[tr]).fit(disp=0),
                "arr": sm.Logit(D.go[tr & arr.values].astype(float), X[tr & arr.values]).fit(disp=0),
                "wai": sm.Logit(D.go[tr & wai.values].astype(float), X[tr & wai.values]).fit(disp=0)}
        for k, fit in fits.items():
            P[k][te] = fit.predict(X[te]).values
        w = CC.as_params(fits["wai"].params[cols].values, cols, L); a = CC.as_params(fits["arr"].params[cols].values, cols, L)
        res["by_fold"][str(f)] = {**w, **{k + "a": v for k, v in a.items()}, "arr_on": True,
                                  "n_train_arr": int((tr & arr.values).sum()), "n_train_wai": int((tr & wai.values).sum())}
    fa = {k: sm.Logit(D.go[m].astype(float), X[m]).fit(disp=0) for k, m in
          (("b0", np.ones(len(D), bool)), ("arr", arr.values), ("wai", wai.values))}
    res["all_days"] = {k: {"coef": fa[k].params[cols].round(4).tolist(), "se": fa[k].bse[cols].round(4).tolist()} for k in fa}
    res["cols"] = cols
    ne = D.episode_id.nunique(); n_seen = D[D.k == 0].approach_seen.sum()
    md = ["# Phase 5 arrival decision test: fit (north crosswalk, development data, held-out folds)", "",
          f"{ne:,} red arrivals with a curb decision, {len(D):,} decisions. Approach seen (first track sample outside "
          f"the 4 m zone): {int(n_seen):,}; started inside the zone: {int(ne - n_seen):,}. Arrival model rows: {int(arr.sum()):,}; "
          f"waiting model rows (k >= 1): {int(wai.sum()):,}; inside-zone first decisions (in neither fit): {int(first_in.sum()):,}.", "",
          f"First-decision 'go' labels with a sample below 0.3 m/s in the first second (label rule unchanged): approach seen "
          f"{int((arr & (D.go == 1) & D.slow_first_s).sum())}, inside zone {int((first_in & (D.go == 1) & D.slow_first_s).sum())}.", "",
          "| decisions | n | LL/decision B0 | new | Brier B0 | new | go share predicted B0 | new | recorded | accuracy at 0.5 B0 | new |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    res["heldout"] = {}
    for g, (m, k) in groups.items():
        m = m.values; b = metrics(P["b0"][m], D.go[m]); n = metrics(P[k][m], D.go[m]); res["heldout"][g] = {"b0": b, "new": n}
        md.append(f"| {g} | {b['n']:,} | {b['ll']:.3f} | {n['ll']:.3f} | {b['brier']:.3f} | {n['brier']:.3f} | {b['pred']:.1%} | "
                  f"{n['pred']:.1%} | {b['rec']:.1%} | {b['acc']:.1%} | {n['acc']:.1%} |")
    md += ["", "Held-out LL per first decision by fold (approach seen): " + ", ".join(
        f"fold {f}: B0 {metrics(P['b0'][(arr & (D.fold == f)).values], D.go[(arr & (D.fold == f)).values])['ll']:.3f} / arrival "
        f"{metrics(P['arr'][(arr & (D.fold == f)).values], D.go[(arr & (D.fold == f)).values])['ll']:.3f}" for f in range(FO.load()["k"])), "",
           "Coefficients, all development days (se):", "", "| input | B0 (all decisions) | arrival model | waiting model |", "|---|---|---|---|"]
    for i, c in enumerate(cols):
        md.append(f"| {c} | " + " | ".join(f"{fa[k].params[c]:.3f} ({fa[k].bse[c]:.3f})" for k in ("b0", "arr", "wai")) + " |")
    by = D[arr].groupby("label").agg(n=("go", "size"), go=("go", "mean"))
    md += ["", "Approach-seen first decisions by stage at the decision:", "", "| stage | n | recorded go |", "|---|---|---|"] + \
          [f"| {i} | {int(r.n):,} | {r.go:.1%} |" for i, r in by.iterrows()]
    NL = chr(10)
    open(os.path.join(out, "arrival.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    json.dump(res, open(os.path.join(out, "arrival_params.json"), "w"), indent=1)
    D[["episode_id", "k", "go", "label", "approach_seen", "fold"]].assign(p_b0=P["b0"], p_arr=P["arr"], p_wai=P["wai"]).to_csv(
        os.path.join(out, "decisions.csv"), index=False)
    print(NL.join(md)); print("->", out)


if __name__ == "__main__":
    main()
