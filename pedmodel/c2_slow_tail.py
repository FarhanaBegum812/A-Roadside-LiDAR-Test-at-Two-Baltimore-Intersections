"""C2 diagnostic (after the C2 result; descriptive, changes nothing): why are some baseline (C2-0) runs of
recorded-affected crossings much slower than the recording? For each affected crossing and seed, re-simulate C2-0
with the path and measure, on the roadway after the end of P green: time below 0.5 m/s, where it happens (zone), and
the distance to the nearest vehicle footprint / moving vehicle during it; the same for the recording.

  py -3.12 pedmodel/c2_slow_tail.py --base <C2-0 replay dir> --walk <walk_params.json> --out <file.md>
"""
import argparse, json, os, pickle, sys
from dataclasses import replace
from multiprocessing import Pool
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import folds as FO, replay as RP, zeng2017 as Z  # noqa: E401,E402
_G = {}


def _init(g):
    _G.update(g)


def slow_stats(t, x, y, sp, ep, cw, T, t_out):
    m = (t >= T) & (t <= (t_out if np.isfinite(t_out) else t[-1]))
    if m.sum() < 2:
        return 0.0, None, np.nan, np.nan
    dt = np.median(np.diff(t[m])); slow = m & (sp < 0.5)
    if not slow.any():
        return 0.0, None, np.nan, np.nan
    da, dm = RP.veh_dist(ep, t[slow], x[slow], y[slow])
    s = (np.c_[x[slow], y[slow]] - cw.p0) @ cw.d
    zones = pd.Series([RP._zone(cw, float(v)) for v in s]).value_counts()
    return float(slow.sum() * dt), zones.index[0], float(np.median(da)), float(np.median(np.minimum(dm, 99)))


def _file(args):
    path, todo = args; ctx = pickle.load(open(path, "rb")); rows = []
    for ep in ctx["episodes"]:
        if ep["episode_id"] not in todo:
            continue
        f = str(_G["fold"][ep["episode_id"][:10]]); prm = replace(Z.Params(), **_G["walk"][f])
        cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"]); S = ep["subject"]; T = todo[ep["episode_id"]]
        obs = RP.summarize_path(S[:, 0], S[:, 1], S[:, 2], np.hypot(S[:, 3], S[:, 4]), cw)
        o = slow_stats(S[:, 0], S[:, 1], S[:, 2], np.hypot(S[:, 3], S[:, 4]), ep, cw, T, obs["t_out"])
        for s in range(3):
            res = RP.simulate(ep, prm, s, _G["R"], "entry", None, "entry", return_path=True)
            if res is None:
                continue
            r, out = res; t_out = r["sim_t_in"] + r["sim_cross_s"] if np.isfinite(r["sim_cross_s"]) else np.nan
            q = slow_stats(out[:, 0], out[:, 1], out[:, 2], out[:, 3], ep, cw, T, t_out)
            rows.append({"episode_id": ep["episode_id"], "seed": s, "cross_err": r["cross_err"], "obs_slow_s": o[0], "obs_slow_zone": o[1],
                         "sim_slow_s": q[0], "sim_slow_zone": q[1], "sim_slow_d_any": q[2], "sim_slow_d_mov": q[3]})
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--base", required=True); ap.add_argument("--walk", required=True)
    ap.add_argument("--out", required=True); a = ap.parse_args()
    B = pd.read_csv(os.path.join(a.base, "runs.csv")).drop_duplicates("episode_id"); B = B[B.obs_affected.astype(bool)]
    jobs = {}
    for e, T in zip(B.episode_id, B.pg_end_T):
        jobs.setdefault(e[:13] + ".pkl", {})[e] = float(T)
    _G.update(walk=json.load(open(a.walk))["by_fold"], fold=FO.load()["fold_of_day"], R=RP.red_duration_median())
    rows = []
    with Pool(20, initializer=_init, initargs=(dict(_G),)) as pool:
        for r in pool.imap_unordered(_file, [(os.path.join(RP.CTX, k), v) for k, v in jobs.items()]):
            rows += r
    D = pd.DataFrame(rows); D.to_csv(a.out.replace(".md", ".csv"), index=False)
    D["grp"] = pd.cut(D.cross_err, [-99, 2, 5, 10, 999], labels=["error <= 2 s", "2-5 s", "5-10 s", "> 10 s"])
    md = ["# C2 diagnostic: slow time on the roadway after the end of P green, C2-0 (no signal force), recorded-affected crossings", "",
          "Slow = speed < 0.5 m/s. Distances = median over the slow samples to the nearest vehicle footprint / moving vehicle (m).", "",
          "| C2-0 curb-to-curb error | runs | slow time median s | share with any slow time | main zone of slow time (runs with any) | footprint dist median | moving-vehicle dist median |",
          "|---|---|---|---|---|---|---|"]
    for g, d in D.groupby("grp", observed=True):
        z = d[d.sim_slow_s > 0].sim_slow_zone.value_counts(normalize=True).round(2).to_dict()
        md.append(f"| {g} | {len(d)} | {d.sim_slow_s.median():.1f} | {np.mean(d.sim_slow_s > 0):.0%} | {z} | "
                  f"{d.sim_slow_d_any.median():.1f} | {d.sim_slow_d_mov.median():.1f} |")
    o = D.drop_duplicates("episode_id")
    md += ["", f"Recorded (same crossings, n = {len(o)}): slow time median {o.obs_slow_s.median():.1f} s, share with any "
           f"{np.mean(o.obs_slow_s > 0):.0%}, zones {o[o.obs_slow_s > 0].obs_slow_zone.value_counts(normalize=True).round(2).to_dict()}."]
    NL = chr(10); open(a.out, "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md))


if __name__ == "__main__":
    main()
