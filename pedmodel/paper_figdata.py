"""Data for the paper figures (cached under output/paper/figdata/). Reads saved runs and contexts; the trajectory panel
replays saved crossing/seed pairs with the frozen parameters (deterministic, no fitting).

  py -3.12 pedmodel/paper_figdata.py

- argonne_geo.npz: geometry-week walking / moving-vehicle points (as argonne_setup.py)
- cycles.json: one daytime signal cycle per site (states of phases 1-8 from the archive columns)
- entry_cycle.csv: per J1 run (main population), cycle position of the recorded and simulated curb entry =
  time since the last start of P green, from the crossing's stored signal history
- trajectories.json: illustrative crossings (January, main population): for each recorded entry stage, the crossing
  whose paired J1 difference is closest to that stage's median; recorded path and seed-0 runs of both arms
"""
import glob
import json
import os
import pickle
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402

OUT = os.path.join(HERE, "output", "paper", "figdata"); os.makedirs(OUT, exist_ok=True)
JAN = os.path.join(HERE, "output", "phase7_january_2026-11-24_22-04")
ARG = os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27")
FZ = json.load(open(os.path.join(HERE, "output", "frozen_model_2026-11-24_14-33", "frozen_model.json")))


def p_starts(sig, P):
    t = np.array([s[0] for s in sig]); on = np.array([P <= set(x for x in s[1].split("-") if x and x != "none") for s in sig])
    return t[1:][~on[:-1] & on[1:]] if len(t) > 1 else np.zeros(0)


def cyc_pos(starts, x):
    if not np.isfinite(x):
        return np.nan
    j = np.searchsorted(starts, x, "right") - 1
    return float(x - starts[j]) if j >= 0 else np.nan


def entry_cycle(site, run_dir, ctx_dirs, P_of):
    rows = []
    for side, cdir in ctx_dirs.items():
        L = pd.read_csv(os.path.join(run_dir, side, "runs_L_frozen_approach.csv") if side else os.path.join(run_dir, "runs_L_frozen_approach.csv"))
        Z = pd.read_csv(os.path.join(run_dir, side, "runs_Z_published_approach.csv") if side else os.path.join(run_dir, "runs_Z_published_approach.csv"))
        el = pd.read_csv(os.path.join(run_dir, side, "eligibility.csv") if side else os.path.join(run_dir, "eligibility.csv"))
        main = set(el.episode_id[el.eligible & ~el.event_hour.astype(bool)])
        J = L.merge(Z, on=["episode_id", "seed"], suffixes=("_L", "_Z")); J = J[J.episode_id.isin(main)]
        need = set(J.episode_id); sig = {}
        for f in glob.glob(os.path.join(cdir, "*.pkl")):
            for e in pickle.load(open(f, "rb"))["episodes"]:
                if e["episode_id"] in need:
                    sig[e["episode_id"]] = p_starts(e["signal"], P_of(side))
        for r in J.itertuples():
            st = sig.get(r.episode_id, np.zeros(0))
            rows.append({"site": site, "crosswalk": side or "north", "episode_id": r.episode_id, "seed": r.seed,
                         "obs": cyc_pos(st, r.obs_t_in_L), "L": cyc_pos(st, r.sim_t_in_L), "Z": cyc_pos(st, r.sim_t_in_Z),
                         "obs_label": r.obs_label_L, "err_L": r.sim_t_in_err_L, "err_Z": r.sim_t_in_err_Z})
    return rows


def one_cycle(f, P):
    d = pd.read_csv(f, usecols=["time", "green", "yellow"], dtype=str, keep_default_na=False).drop_duplicates("time")
    t = A.epoch(d.time); G = [set(x for x in g.split("-") if x) for g in d.green]; Y = [set(x for x in y.split("-") if x) for y in d.yellow]
    on = np.array([P <= g for g in G]); s = np.where(~on[:-1] & on[1:])[0] + 1
    i0, i1 = s[0], s[1]
    out = {"t": [float(t[k] - t[i0]) for k in range(i0, i1 + 1)], "G": [sorted(G[k]) for k in range(i0, i1 + 1)], "Y": [sorted(Y[k]) for k in range(i0, i1 + 1)]}
    return out


def trajectories():
    import replay as R
    import zeng2017 as Z
    arms = {k: Z.Params(**FZ["arms"][k]) for k in ("L_frozen", "Z_published")}
    L = pd.read_csv(os.path.join(JAN, "runs_L_frozen_approach.csv")); Zr = pd.read_csv(os.path.join(JAN, "runs_Z_published_approach.csv"))
    el = pd.read_csv(os.path.join(JAN, "eligibility.csv")); main = set(el.episode_id[el.eligible & ~el.event_hour.astype(bool)])
    J = L[L.seed == 0].merge(Zr[Zr.seed == 0], on=["episode_id", "seed"], suffixes=("_L", "_Z")); J = J[J.episode_id.isin(main)].dropna(subset=["sim_t_in_err_L", "sim_t_in_err_Z"])
    J["d"] = J.sim_t_in_err_L.abs() - J.sim_t_in_err_Z.abs(); picks = []
    for lab in ("after X, before P", "P green", "after P, before X", "X green"):
        g = J[J.obs_label_L == lab]
        if len(g):
            picks.append(g.iloc[int(np.argmin(np.abs(g.d - g.d.median())))].episode_id)
    out = []
    cw = None
    for eid in picks:
        f = os.path.join(HERE, "_jan2026", "_cache", "ctx", eid[:13] + ".pkl")
        ep = [e for e in pickle.load(open(f, "rb"))["episodes"] if e["episode_id"] == eid][0]
        cw = Z.Crosswalk.from_json(R.CWS[R.SIDE], ep["direction"])
        S = ep["subject"]; prog = lambda x, y: (((np.c_[x, y] - cw.p0) @ cw.d) - cw.near) * cw.sign   # noqa: E731
        rec = {"t": S[:, 0].tolist(), "s": prog(S[:, 1], S[:, 2]).tolist()}
        runs = {}; others = {}
        for k, prm in arms.items():
            r, path = R.simulate(ep, prm, 0, FZ["R_red_median_s"], "approach", None, "entry", return_path=True)
            runs[k] = {"t": path[:, 0].tolist(), "s": prog(path[:, 1], path[:, 2]).tolist(), "t_in": r["sim_t_in"]}
            obs_t_in = r["obs_t_in"]; label = r["obs_label"]
            for sd in (1, 2):
                r2, p2 = R.simulate(ep, prm, sd, FZ["R_red_median_s"], "approach", None, "entry", return_path=True)
                others.setdefault(k, []).append({"t": p2[:, 0].tolist(), "s": prog(p2[:, 1], p2[:, 2]).tolist(), "t_in": r2["sim_t_in"]})
        sw = R.SigWin(ep["signal"], FZ["R_red_median_s"]); grid = np.arange(obs_t_in - 60, obs_t_in + 40, 0.5)
        out.append({"episode_id": eid, "obs_label": label, "t_in": obs_t_in, "length": float(abs(cw.far - cw.near)),
                    "median": [float((m - cw.near) * cw.sign) for m in cw.median] if cw.median else None,
                    "recorded": rec, "runs": runs, "runs_other_seeds": others, "stage_t": grid.tolist(), "stage": [sw.stage(x) for x in grid]})
    return out


if __name__ == "__main__":
    import argonne_reader as AR
    import argonne_setup as AS
    if not os.path.exists(os.path.join(OUT, "argonne_geo.npz")):
        with Pool(8) as pool:
            r = [x for x in pool.map(AS.geo_points, AR.files("geometry"), chunksize=4) if x is not None]
        np.savez_compressed(os.path.join(OUT, "argonne_geo.npz"), W=np.vstack([x[0] for x in r])[:, :2], V=np.vstack([x[1] for x in r])[:, :2])
    cyc = {"hillen": one_cycle(os.path.join(A.ARCHIVE, "2025-11", "2025-11-12 12-00 - SENSOR_A_ID.csv"), {"4", "8"}),
           "argonne": one_cycle(os.path.join(AR.ROOT, "2025-11-12 12-00 - SENSOR_B_ID.csv"), {"4", "8"})}
    json.dump(cyc, open(os.path.join(OUT, "cycles.json"), "w"))
    cw = AR.crosswalks()["mapping"]
    rows = entry_cycle("Hillen", JAN, {"": os.path.join(HERE, "_jan2026", "_cache", "ctx")}, lambda s: {"4", "8"})
    rows += entry_cycle("Argonne", ARG, {s: os.path.join(AR.BASE, "_cache", "ctx", s) for s in cw}, lambda s: set(cw[s]["P"]))
    pd.DataFrame(rows).to_csv(os.path.join(OUT, "entry_cycle.csv"), index=False)
    json.dump(trajectories(), open(os.path.join(OUT, "trajectories.json"), "w"))
    print("figure data ->", OUT)
