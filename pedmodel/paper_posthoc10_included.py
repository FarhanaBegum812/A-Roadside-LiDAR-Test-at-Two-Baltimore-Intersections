"""Tenth post hoc round, parts B and C (PROTOCOL 2026-12-31). Saved files only, no simulation.

  py -3.12 tools/pedmodel/paper_posthoc10_included.py

B. Second site: the 5,383 eligible main-population crossings, replayed (3,132) vs not (2,251), by crosswalk, walking
   direction, hour band and crossing duration (t_out - t_in).
C. Curb-entry difference (local minus published absolute error, paired approach-start runs) with each crosswalk x direction
   cell weighted by its share of all 5,383 crossings; 95 % interval from 2,000 whole-day resamples (seed 2026), cell means
   and shares recomputed in each resample.
Output: output/posthoc10_2026-12-31/summary_BC.json, table_B.csv
"""
import glob
import json
import os

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ARG = os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27")
OUT = os.path.join(HERE, "output", "posthoc10_2026-12-31")
NAME = {"roadA_pos": "A1", "roadA_neg": "A2", "roadB_pos": "B1", "roadB_neg": "B2"}
HOURS = [(0, 5, "00-05"), (6, 9, "06-09"), (10, 14, "10-14"), (15, 18, "15-18"), (19, 23, "19-23")]
DUR = [0, 10, 15, 20, 30, np.inf]


def population():
    cr = pd.read_csv(os.path.join(ARG, "crossings_argonne.csv"))
    rows = []
    for cw in sorted(NAME):
        e = pd.read_csv(os.path.join(ARG, cw, "eligibility.csv"))
        e = e[e.eligible & ~e.event_hour].copy(); e["cw"] = cw
        c = cr[cr.crosswalk == cw][["t_in", "t_out", "direction"]].drop_duplicates()   # one exact duplicate row (A2, 21 Nov)
        m = e.merge(c, on=["t_in", "t_out"], how="left")
        assert len(m) == len(e) and m.direction.notna().all(), cw
        runs = set(pd.read_csv(os.path.join(ARG, cw, "runs_L_frozen_approach.csv")).episode_id)
        m["replayed"] = m.episode_id.isin(runs)
        rows.append(m)
    P = pd.concat(rows, ignore_index=True)
    assert len(P) == 5383 and P.episode_id.is_unique
    P["dur_s"] = P.t_out - P.t_in
    P["hour_band"] = pd.cut(P.hour_local, [h[0] - .5 for h in HOURS] + [23.5], labels=[h[2] for h in HOURS])
    P["dur_band"] = pd.cut(P.dur_s, DUR, right=False, labels=["<10", "10-15", "15-20", "20-30", ">=30"])
    P["crosswalk"] = P.cw.map(NAME)
    return P


def table_b(P):
    out = []
    for var in ["crosswalk", "direction_label", "hour_band", "dur_band"]:
        g = P.groupby([var, "replayed"], observed=False).size().unstack(fill_value=0)
        for k, r in g.iterrows():
            out.append({"variable": var, "level": str(k), "replayed_n": int(r.get(True, 0)), "not_replayed_n": int(r.get(False, 0)),
                        "replayed_pct": round(100 * r.get(True, 0) / (P.replayed.sum()), 1),
                        "not_replayed_pct": round(100 * r.get(False, 0) / ((~P.replayed).sum()), 1),
                        "share_replayed_in_level_pct": round(100 * r.get(True, 0) / max(r.sum(), 1), 1)})
    T = pd.DataFrame(out)
    dur = {k: {"median": round(float(g.dur_s.median()), 2), "q1": round(float(g.dur_s.quantile(.25)), 2),
               "q3": round(float(g.dur_s.quantile(.75)), 2)} for k, g in P.groupby("replayed")}
    return T, dur


def paired():
    out = []
    for cw in sorted(NAME):
        L = pd.read_csv(os.path.join(ARG, cw, "runs_L_frozen_approach.csv"))
        Zp = pd.read_csv(os.path.join(ARG, cw, "runs_Z_published_approach.csv"))
        M = L.merge(Zp, on=["episode_id", "seed"], suffixes=("_L", "_Z"))
        M = M[M.sim_t_in_err_L.notna() & M.sim_t_in_err_Z.notna()]
        out.append(pd.DataFrame({"cw": cw, "episode_id": M.episode_id, "day": M.episode_id.str[:10],
                                 "d": M.sim_t_in_err_L.abs() - M.sim_t_in_err_Z.abs()}))
    return pd.concat(out, ignore_index=True)


def reweighted(D, P):
    """cell means of replayed paired runs, weighted by each cell's share of all crossings in P"""
    cm = D.groupby(["cw", "direction"]).d.mean()
    sh = P.groupby(["cw", "direction"]).size() / len(P)
    if not set(sh.index) <= set(cm.index):
        return np.nan
    return float((cm.reindex(sh.index) * sh).sum())


def main():
    os.makedirs(OUT, exist_ok=True)
    P = population()
    P["direction_label"] = P.crosswalk + " " + P.direction
    T, dur = table_b(P)
    T.to_csv(os.path.join(OUT, "table_B.csv"), index=False)
    D = paired().merge(P[["episode_id", "direction"]], on="episode_id", how="left")
    assert D.direction.notna().all()
    est = reweighted(D, P)
    days = np.array(sorted(P.day_local.unique()))
    GP = {d: g for d, g in P.groupby("day_local")}; GD = {d: g for d, g in D.groupby("day")}
    rng = np.random.default_rng(2026); bs, empty = [], 0
    for _ in range(2000):
        pick = rng.choice(days, len(days))
        Pb = pd.concat([GP[d] for d in pick]); Db = pd.concat([GD[d] for d in pick if d in GD])
        v = reweighted(Db, Pb)
        if np.isnan(v):
            empty += 1
        else:
            bs.append(v)
    cells = {}
    for (cw, dr), g in D.groupby(["cw", "direction"]):
        tot = int(((P.cw == cw) & (P.direction == dr)).sum()); rep = int(g.episode_id.nunique())
        gd = {d: x.d.to_numpy() for d, x in g.groupby("day")}; kd = np.array(sorted(gd))
        r2 = np.random.default_rng(2026)
        b = [np.mean(np.concatenate([gd[d] for d in r2.choice(kd, len(kd))])) for _ in range(2000)]
        cells[f"{NAME[cw]} {dr}"] = {"crossings": tot, "replayed": rep, "paired_runs": int(len(g)), "mean_s": round(float(g.d.mean()), 2),
                                    "day_boot_95": [round(float(x), 2) for x in np.quantile(b, [.025, .975])], "days": int(len(kd))}
    res = {"B_counts": {"all": int(len(P)), "replayed": int(P.replayed.sum()), "not_replayed": int((~P.replayed).sum())},
           "B_duration_s": {("replayed" if k else "not_replayed"): v for k, v in dur.items()},
           "C_pooled_s": round(float(D.d.mean()), 3), "C_reweighted_s": round(est, 3),
           "C_day_boot_95": [round(float(x), 2) for x in np.quantile(bs, [.025, .975])], "C_resamples_used": len(bs),
           "C_resamples_with_empty_cell": empty, "C_days": int(len(days)), "C_cells": cells}
    json.dump(res, open(os.path.join(OUT, "summary_BC.json"), "w"), indent=1)
    print(json.dumps(res, indent=1)); print(T.to_string(index=False))


if __name__ == "__main__":
    main()
