"""Post-hoc descriptive analyses for the manuscript revision (2026-11-28, after both locked runs were released).

Nothing here changes a locked decision. It reads saved run files and signal columns only:
  1. signal stage timing across many cycles (signal columns of the archive files; no pedestrian data)
  2. absolute errors per arm (main population), per-crosswalk curb-entry timing at the second site,
     median-decision classification, sample flow, incomplete runs, day-clustered bootstrap
  3. development split C1 vs C1 + stage terms (corrected _s2 replays, held-out folds)

  py -3.12 pedmodel/paper_posthoc.py            -> output/paper/posthoc/posthoc.json and posthoc.md
"""
import glob
import json
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import argonne_reader as AR  # noqa: E402

OUT = os.path.join(HERE, "output", "paper", "posthoc"); os.makedirs(OUT, exist_ok=True)
JAN = os.path.join(HERE, "output", "phase7_january_2026-11-24_22-04")
ARG = os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27")
SIDES = {"roadA_pos": "A1", "roadA_neg": "A2", "roadB_pos": "B1", "roadB_neg": "B2"}
KEY = ["episode_id", "seed"]


# ------------------------------------------------------------------ 1. signal stage timing
def _parse(files):
    d = pd.concat([pd.read_csv(f, usecols=["time", "green", "yellow"], dtype=str, keep_default_na=False) for f in files])
    d = d.drop_duplicates("time"); t = A.epoch(d.time); o = np.argsort(t)
    G = [frozenset(x for x in g.split("-") if x and x != "none") for g in d.green.to_numpy()[o]]
    return np.asarray(t)[o], G


def cycles_from(files, P, X):
    try:
        t, G = _parse(files)
    except Exception:
        return []
    if len(t) < 10:
        return []
    dt = np.diff(t, append=t[-1]); p_on = np.array([P <= g for g in G]); x_on = np.array([bool(X & g) for g in G])
    one = np.array([len(P & g) == 1 for g in G]); s = np.where(~p_on[:-1] & p_on[1:])[0] + 1; out = []
    for a, b in zip(s[:-1], s[1:]):
        c = t[b] - t[a]
        if not 60 <= c <= 200 or np.max(dt[a:b]) > 5:
            continue
        k = np.arange(a, b); pe = k[~p_on[k]]
        if not len(pe):
            continue
        pe = pe[0]; xk = k[(k >= pe) & x_on[k]]
        if not len(xk):
            continue
        xs, xe = xk[0], xk[-1] + 1
        out.append({"cycle": c, "P": t[pe] - t[a], "PX": t[xs] - t[pe], "X": t[xe] - t[xs], "XP": t[b] - t[xe],
                    "XP_one": float(np.sum(dt[xe:b][one[xe:b]])), "PX_one": float(np.sum(dt[pe:xs][one[pe:xs]]))})
    return out


def _job(args):
    files, pairs = args
    return {nm: cycles_from(files, P, X) for nm, (P, X) in pairs.items()}


def signal_timing():
    def pick(paths, hours=range(6, 22)):
        by = {}
        for f in paths:
            b = os.path.basename(f); day, hm = b[:10], b[11:16]
            if int(hm[:2]) in hours and hm[3:] in ("00", "05"):
                by.setdefault((day, hm[:2]), []).append(f)
        return [v for v in by.values() if len(v) == 2]
    HP = {"P=4+8": (frozenset("48"), frozenset("26"))}
    AP = {"A (P=4+8)": (frozenset("48"), frozenset("26")), "B (P=2+6)": (frozenset("26"), frozenset("48"))}
    sets = {"Hillen development Nov-Dec 2025": (pick(sorted(glob.glob(os.path.join(A.ARCHIVE, "2025-1[12]", "*.csv")))), HP),
            "Hillen January 2026": (pick(sorted(glob.glob(os.path.join(HERE, "_jan2026", "2026-01", "*.csv")))), HP),
            "Second site Nov 8-30 2025": (pick(sorted(AR.files("test"))), AP)}
    res = {}
    with Pool(8) as pool:
        for nm, (jobs, pairs) in sets.items():
            rows = {k: [] for k in pairs}
            for r in pool.imap_unordered(_job, [(j, pairs) for j in jobs], chunksize=4):
                for k, v in r.items():
                    rows[k] += v
            for k, v in rows.items():
                D = pd.DataFrame(v)
                q = lambda c: [round(float(D[c].median()), 1), round(float(D[c].quantile(.1)), 1), round(float(D[c].quantile(.9)), 1)]  # noqa: E731
                res[f"{nm} | {k}"] = {"cycles": len(D), **{c: q(c) for c in ["cycle", "P", "PX", "X", "XP", "XP_one", "PX_one"]},
                                      "share_XP_with_one_parallel_green": round(float((D.XP_one > 0.5).mean()), 3),
                                      "red_R_median": round(float((D.cycle - D.P).median()), 1)}
                print(nm, k, res[f"{nm} | {k}"], flush=True)
    return res


# ------------------------------------------------------------------ 2. run-file descriptives
def runs(site_dir, arm, start):
    fs = sorted(glob.glob(os.path.join(site_dir, "**", f"runs_{arm}_{start}.csv"), recursive=True))
    D = pd.concat([pd.read_csv(f) for f in fs], ignore_index=True)
    if "crosswalk" not in D:
        D["crosswalk"] = "north"
    E = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(site_dir, "**", "eligibility.csv"), recursive=True)]).drop_duplicates("episode_id")
    D = D.merge(E[["episode_id", "day_local", "event_hour"]], on="episode_id", how="left")
    D = D[~D.event_hour.astype(bool)].copy()
    D["abs_in"] = D.sim_t_in_err.abs(); D["abs_far"] = D.sim_t_far_err.abs(); D["abs_cross"] = D.cross_err.abs()
    return D


def dist(v):
    v = v.dropna()
    return {"n": int(len(v)), "mean": round(float(v.mean()), 2), "median": round(float(v.median()), 2), "q25": round(float(v.quantile(.25)), 2),
            "q75": round(float(v.quantile(.75)), 2), "within_2s": round(float((v <= 2).mean()), 3)}


def boot_cluster(a, b, col, cl, mask=None, B=2000, seed=2026):
    J = a.merge(b[KEY + [col]], on=KEY, suffixes=("_a", "_b"))
    if mask is not None:
        J = J[mask(J)]
    J = J.assign(d=J[f"{col}_a"] - J[f"{col}_b"]).dropna(subset=["d"])
    groups = [g.d.to_numpy() for _, g in J.groupby(cl)]; rng = np.random.default_rng(seed); n = len(groups)
    bs = [np.mean(np.concatenate([groups[i] for i in rng.integers(0, n, n)])) for _ in range(B)]
    return {"est": round(float(J.d.mean()), 2), "lo": round(float(np.quantile(bs, .025)), 2), "hi": round(float(np.quantile(bs, .975)), 2),
            "clusters": n, "runs": int(len(J))}


def site_tables(name, d, far_sides):
    L1, Z1 = runs(d, "L_frozen", "approach"), runs(d, "Z_published", "approach")
    L2, Z2, C4 = runs(d, "L_frozen", "entry"), runs(d, "Z_published", "entry"), runs(d, "L_plus_C4_A3", "entry")
    far = lambda D: D[D.crosswalk.isin(far_sides)]  # noqa: E731
    r = {"abs_error": {"J1 curb entry": {"L_frozen": dist(L1.abs_in), "Z_published": dist(Z1.abs_in)},
                       "J2 far-lane entry": {"L_frozen": dist(far(L2).abs_far), "Z_published": dist(far(Z2).abs_far), "L_plus_C4": dist(far(C4).abs_far)},
                       "curb-to-curb": {"L_frozen": dist(L2.abs_cross), "Z_published": dist(Z2.abs_cross)}}}
    r["incomplete_entry_runs"] = {nm: {"runs": int(len(D)), "no_far_lane_entry": int(far(D).sim_t_far.isna().sum()) if len(far(D)) else None,
                                       "far_lane_runs": int(len(far(D))), "no_far_curb": int(D.sim_cross_s.isna().sum())}
                                  for nm, D in (("L_frozen", L2), ("Z_published", Z2), ("L_plus_C4", C4))}
    r["approach_runs_not_entering"] = {nm: int(D.sim_t_in.isna().sum()) for nm, D in (("L_frozen", L1), ("Z_published", Z1))}
    o = L1.drop_duplicates("episode_id")
    r["flow"] = {"main_population_crossings_with_runs": int(o.episode_id.nunique()), "side_entries": int(o.side_entry.astype(bool).sum()),
                 "approach_runs": int(len(L1)), "entry_runs": int(len(L2)), "entry_crossings": int(L2.episode_id.nunique())}
    E = pd.concat([pd.read_csv(f) for f in glob.glob(os.path.join(d, "**", "eligibility.csv"), recursive=True)]).drop_duplicates("episode_id")
    r["flow"].update({"crossings_indexed": int(len(E)), "eligible": int(E.eligible.sum()), "eligible_in_flagged_hours": int((E.eligible & E.event_hour).sum())})
    # median decision classification (crossings with a far-lane outcome)
    c = far(C4)[far(C4).obs_two_stage.notna() & far(C4).sim_two_stage.notna()]
    ob, sm = c.obs_two_stage.astype(bool), c.sim_two_stage.astype(bool)
    r["C4_classification"] = {"runs": int(len(c)), "recorded_stoppers": round(float(ob.mean()), 3), "simulated_stops": round(float(sm.mean()), 3),
                              "stops_given_recorded_stopper": round(float(sm[ob].mean()), 3), "stops_given_walkthrough": round(float(sm[~ob].mean()), 3),
                              "L_frozen_stops": round(float(far(L2).sim_two_stage.astype(float).mean()), 3)}
    # day-clustered bootstrap (sensitivity; the protocol resampled crossings)
    st = lambda J: J.obs_two_stage.astype(bool)  # noqa: E731
    r["day_clustered"] = {"J1": boot_cluster(L1, Z1, "abs_in", "day_local"), "J2": boot_cluster(far(L2), far(Z2), "abs_far", "day_local"),
                          "J2 curb-to-curb": boot_cluster(L2, Z2, "abs_cross", "day_local"), "J3": boot_cluster(far(C4), far(L2), "abs_far", "day_local"),
                          "J3 stoppers": boot_cluster(far(C4), far(L2), "abs_far", "day_local", st),
                          "J3 walk-throughs": boot_cluster(far(C4), far(L2), "abs_far", "day_local", lambda J: ~st(J))}
    if len(far_sides) < 4 and name != "Hillen":
        r["per_crosswalk"] = {}
        for s, lab in SIDES.items():
            a, b = L1[L1.crosswalk == s], Z1[Z1.crosswalk == s]
            row = {"J1_day_clustered": boot_cluster(a, b, "abs_in", "day_local")}
            for nm, D in (("L_frozen", a), ("Z_published", b)):
                e = D.sim_t_in_err
                row[nm] = {"median_signed": round(float(e.median()), 2), "p10": round(float(e.quantile(.1)), 1), "p90": round(float(e.quantile(.9)), 1),
                           "share_more_than_5s_early": round(float((e < -5).mean()), 3), "mean_abs": round(float(e.abs().mean()), 2),
                           "entries_on_X_green": round(float((D.sim_label == "X green").mean()), 3)}
            row["recorded_entries_on_X_green"] = round(float((a.drop_duplicates("episode_id").obs_label == "X green").mean()), 3)
            row["side_entries"] = round(float(a.drop_duplicates("episode_id").side_entry.astype(bool).mean()), 3)
            r["per_crosswalk"][lab] = row
    return r


# ------------------------------------------------------------------ 3. development split (corrected replays)
def dev_split():
    out = {}
    for nm, pat in (("published (Zeng 2017)", "replay_zeng_published_s2_*"), ("C1: Zeng inputs, local values", "replay_C1_local_curb_s2_*"),
                    ("C1 + stage terms", "replay_curb_cue_s2_2*")):
        f = sorted(glob.glob(os.path.join(HERE, "output", pat, "runs.csv")))[0]; D = pd.read_csv(f)
        out[nm] = {"source": os.path.basename(os.path.dirname(f)), **dist(D.sim_t_in_err.abs()), "median_signed": round(float(D.sim_t_in_err.median()), 2)}
    return out


def main():
    res = {"note": "post-hoc descriptive analyses written 2026-11-28 after release; no locked decision changes",
           "dev_split": dev_split(), "Hillen": site_tables("Hillen", JAN, ["north"]), "Second site": site_tables("Second site", ARG, ["roadA_pos"])}
    json.dump(res, open(os.path.join(OUT, "posthoc_runs.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))
    if "--signal" in sys.argv:
        s = signal_timing(); json.dump(s, open(os.path.join(OUT, "posthoc_signal.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
