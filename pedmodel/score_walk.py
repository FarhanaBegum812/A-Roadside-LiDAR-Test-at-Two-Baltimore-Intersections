"""Phase 5 step 2c: held-out scoring of the fitted forces (companion to calibrate_walk.py; replaces its `score` command).

Three conditions, same held-out points, same random draws, published vs fitted forces:
  fit     - the conditions the forces were fitted under: start at the (smoothed) recorded position with the backward
            velocity, desired speed = the person's own vehicle-free speed (vd_own; uses the whole crossing).
  t0      - pedestrian inputs available at t0: start position and velocity only from track samples whose smoothing
            window ends by t0, desired speed = eq. 7 mean with the training-fold walking parameters; destination still
            the recorded position 2 s after the far-curb exit (isolates the start and speed inputs).
  t0dest  - as t0, and the destination fixed at t0: 2 m past the far curb, straight across along the crosswalk from the
            pedestrian's lateral position at t0 (clipped to the band).
In every condition the other pedestrians and vehicles are replayed from their recorded (averaged) tracks over the
horizon: the scores answer "given the surrounding traffic", not a full warning-system forecast.
Horizons h = 1.0 s (fitted), 0.5 s and 2.0 s (sensitivity); the simulated position is interpolated at exactly h.

Start from information available at t0. Track positions are centred 5-sample averages (within a track segment; a gap
> 0.5 s splits segments), and 35 % of sample intervals are 0.2 s, not 0.1 s, so a fixed time lag does not guarantee
availability. Rule: i = the latest sample whose window end t[min(i + 2, n - 1)] <= t0 (conservative: at a segment or
fragment end the real window stops earlier); v = (p[i] - p(t[i] - 0.5 s)) / 0.5 s (interpolated between samples <= i);
start = p[i] + v (t0 - t[i]). The window end and the lag t0 - t[i] are written per point; a point whose window shows
interleaved fragments (spacing < 0.07 s) is flagged.
Scores: f_d (46-48), f_a (49-50) as in calibrate_walk.eval_point, plus the end-point error |P_sim(t0+h) - P_obs(t0+h)| in m.
Points are also split by whether a vehicle is near at t0 (footprint within 5 m, or a moving vehicle within 10 m).

    py -3.12 pedmodel/score_walk.py --forces <forces_params.json> --walk <walk_params.json> [--points 1000] [--workers 20]
"""
import json
import math
import os
import pickle
import sys
import zlib
from dataclasses import replace
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import calibrate_walk as CW  # noqa: E402
import folds as FO  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

NL = chr(10)
HS = (1.0, 0.5, 2.0)
WIN = 0.5
MIN_WIN = 0.2      # shortest velocity window allowed when the track starts less than WIN before the start sample


def build(items, base_by_fold):
    """start points every 1 s from the curb entry to 0.5 s before the exit; scenes long enough for h = 2 s"""
    pts = []; by_file = {}
    for it in items:
        by_file.setdefault(it[0], []).append(it)
    hmax = max(HS)
    for f, its in by_file.items():
        ctx = pickle.load(open(os.path.join(RP.CTX, f), "rb")); eps = {e["episode_id"]: e for e in ctx["episodes"]}
        for _, eid, fk, vd_t, tw in its:
            ep = eps[eid]; prm = base_by_fold[fk]
            cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
            S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]; sp = np.hypot(S[:, 3], S[:, 4])
            obs = RP.summarize_path(t, x, y, sp, cw)
            j = min(int(np.searchsorted(t, obs["t_out"] + 2.0)), len(t) - 1)
            k0 = int(round(prm.T_fp / prm.dt))
            P = lambda q: np.array([np.interp(q, t, x), np.interp(q, t, y)])   # noqa: E731
            for ts in np.arange(obs["t_in"], obs["t_out"] - min(HS) + 1e-9, 1.0):
                sc = RP.Scene(ep, ts - k0 * prm.dt, ts + hmax + 2 * prm.dt, prm)
                okv = np.isfinite(sc.V[:, :, 0]).any(0); okp = np.isfinite(sc.P[:, :, 0]).any(0)
                sc.V, sc.vl, sc.vw = sc.V[:, okv], sc.vl[okv], sc.vw[okv]; sc.vid = [v for v, o in zip(sc.vid, okv) if o]
                sc.P = sc.P[:, okp]
                ii = np.minimum(np.arange(len(t)) + 2, len(t) - 1)
                ok = np.nonzero(t[ii] <= ts + 1e-9)[0]
                w = min(WIN, float(t[ok[-1]] - t[0])) if len(ok) else 0.0
                if w < MIN_WIN:                       # track starts too close to t0: no causal start, dropped in all conditions
                    pts.append({"skip": True, "eid": eid, "t0": ts}); continue
                i = int(ok[-1]); assert t[ii[i]] <= ts + 1e-9
                pi_ = np.array([x[i], y[i]]); v_c = (pi_ - P(t[i] - w)) / w; p_c = pi_ + v_c * (ts - t[i])
                inter = bool((np.diff(t[max(i - 2, 0): i + 3]) < 0.07).any())
                s_c, l_c = cw.sl(p_c); s_d = cw.far + 2.0 * cw.sign
                dest_c = cw.p0 + cw.d * s_d + cw.n * float(np.clip(l_c, -cw.half, cw.half))
                da, dm = RP.veh_dist(ep, np.array([ts]), np.array([np.interp(ts, t, x)]), np.array([np.interp(ts, t, y)]))
                pts.append({"eid": eid, "fold": fk, "sc": sc, "cw": cw, "k0": k0, "t0": ts, "t_out": obs["t_out"],
                            "p0": P(ts), "v0": np.array(RP.back_vel(t, x, y, ts)), "p0c": p_c, "v0c": v_c, "dest_c": dest_c,
                            "win": w, "lag": float(ts - t[i]), "win_end": float(t[ii[i]] - ts), "interleaved": inter,
                            "obs": {h: P(ts + h) for h in HS}, "dest": (x[j], y[j]), "vd_target": vd_t, "t_w": tw,
                            "near": bool(da[0] < RP.ENC_ANY or dm[0] < RP.ENC_MOV),
                            "seed": zlib.crc32(f"{eid}|{ts:.2f}".encode())})
    return pts


def run_point(pt, prm, cond, R=60.0):
    """simulated positions at each h (interpolated between simulation steps)"""
    rng = np.random.default_rng(pt["seed"])
    p0, v0 = (pt["p0"], pt["v0"]) if cond == "fit" else (pt["p0c"], pt["v0c"])
    ped = Z.new_ped(p0, v0, pt["dest_c"] if cond == "t0dest" else pt["dest"], prm, rng); ped.entered = True; ped.go = True; ped.tw = pt["t_w"]
    sc, k0 = pt["sc"], pt["k0"]
    if cond in ("t0", "t0dest"):
        ped.vd_err = 0.0                              # eq. 7 mean, training-fold parameters
    elif np.isfinite(pt["vd_target"]):                # as calibrate_walk.eval_point
        env = sc.env(k0, True, np.nan, R)
        rho = (int(np.sum(np.hypot(*(env.ped_p - ped.p).T) <= prm.dens_r)) if len(env.ped_p) else 0) / (np.pi * prm.dens_r ** 2)
        ped.vd_err = float(pt["vd_target"] - (prm.a0 * ped.tw + prm.a1 * rho + prm.a2))
    n = int(math.ceil(max(HS) / prm.dt - 1e-9)); tr = [np.array(ped.p, float)]
    for k in range(n):
        Z.step(ped, sc.env(k0 + k, True, np.nan, R), pt["cw"], prm, rng, pt["t0"] + k * prm.dt)
        tr.append(np.array(ped.p, float))
    out = {}
    for h in HS:
        q = h / prm.dt; lo = int(math.floor(q + 1e-9)); fr = q - lo
        out[h] = tr[lo] if fr < 1e-9 else (1 - fr) * tr[lo] + fr * tr[lo + 1]
    return out


def _task(args):
    items, base_by_fold, variants = args
    rows = []; skipped = []
    for pt in build(items, base_by_fold):
        if pt.get("skip"):
            skipped.append((pt["eid"], round(pt["t0"], 2))); continue
        for vname, theta in variants.items():
            prm = replace(base_by_fold[pt["fold"]], **(theta["by_fold"][pt["fold"]] if "by_fold" in theta else theta))
            for cond in CONDS:
                sim = run_point(pt, prm, cond)
                for h in HS:
                    if pt["t0"] + h > pt["t_out"] + 1e-9:
                        continue
                    est = sim[h] - pt["p0"]; ob = pt["obs"][h] - pt["p0"]
                    d_est, d_obs = float(np.hypot(*est)), float(np.hypot(*ob))
                    fd = abs(d_est - d_obs) / max(d_obs, 0.3)
                    fa = (1 - float(est @ ob) / (d_est * d_obs)) / 2 if d_obs >= 0.1 and d_est > 1e-6 else np.nan
                    rows.append((pt["eid"], pt["fold"], round(pt["t0"], 2), h, cond, vname, pt["near"], d_obs, fd, fa,
                                 float(np.hypot(*(sim[h] - pt["obs"][h]))), pt["lag"], pt["win_end"], pt["interleaved"], pt["win"]))
    return rows, skipped


COLS = ["episode_id", "fold", "t0", "h", "cond", "forces", "near", "d_obs", "f_d", "f_a", "end_err_m", "lag_s", "win_end_s", "interleaved", "win_s"]
CONDS = ("fit", "t0", "t0dest")


def score(items, base, variants, workers, chunk=6):
    jobs = [(items[i:i + chunk], base, variants) for i in range(0, len(items), chunk)]
    rows = []; skipped = []
    with Pool(workers) as pool:
        for r, s in pool.imap_unordered(_task, jobs):
            rows += r; skipped += s
    T = pd.DataFrame(rows, columns=COLS); T.attrs["skipped"] = skipped
    return T


def table(T):
    md = []
    for cond, title in (("fit", "Fit conditions (own vehicle-free speed, averaged start, recorded destination)"),
                        ("t0", "Start and speed from information at t0 (recorded destination; traffic replayed)"),
                        ("t0dest", "Start, speed and destination from information at t0 (traffic replayed)")):
        md += ["", f"### {title}", "",
               "| h s | points | near a vehicle | f_d published | f_d fitted | f_a published | f_a fitted | end error median m published | fitted |",
               "|---|---|---|---|---|---|---|---|---|"]
        for h in HS:
            for nm, sel in (("all", None), ("yes", True), ("no", False)):
                d = T[(T.cond == cond) & (T.h == h)]
                if sel is not None:
                    d = d[d.near == sel]
                a, b = d[d.forces == "published"], d[d.forces == "fitted"]
                if not len(a):
                    continue
                md.append(f"| {h} | {len(a):,} | {nm} | {a.f_d.mean():.4f} | {b.f_d.mean():.4f} | {a.f_a.mean():.5f} | {b.f_a.mean():.5f} | "
                          f"{a.end_err_m.median():.3f} | {b.end_err_m.median():.3f} |")
    md += ["", "By held-out fold, h = 1.0 s (f_d published / fitted):", "", "| fold | points | fit conditions | t0 | t0 + destination |", "|---|---|---|---|---|"]
    for f in sorted(T.fold.unique()):
        d = T[(T.fold == f) & (T.h == 1.0)]
        g = lambda c, v: d[(d.cond == c) & (d.forces == v)].f_d.mean()   # noqa: E731
        md.append(f"| {f} | {int(((d.cond == 'fit') & (d.forces == 'published')).sum()):,} | {g('fit', 'published'):.4f} / {g('fit', 'fitted'):.4f} | "
                  f"{g('t0', 'published'):.4f} / {g('t0', 'fitted'):.4f} | {g('t0dest', 'published'):.4f} / {g('t0dest', 'fitted'):.4f} |")
    u = T.drop_duplicates(["episode_id", "t0"])
    md += ["", f"Start from information at t0: latest smoothing-window end relative to t0 max {u.win_end_s.max():.2f} s (must be <= 0); "
           f"extrapolation lag t0 - t[i] median {u.lag_s.median():.2f} s, p90 {u.lag_s.quantile(.9):.2f} s, max {u.lag_s.max():.2f} s; "
           f"points with interleaved fragments in the window: {int(u.interleaved.sum())} of {len(u)}; "
           f"velocity window shortened (track starts < {WIN} s before the start sample): {int((u.win_s < WIN - 1e-9).sum())}; "
           f"start points dropped in all conditions (window < {MIN_WIN} s): {len(T.attrs.get('skipped', []))}."]
    return md


def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--forces", required=True); ap.add_argument("--walk", required=True)
    ap.add_argument("--points", type=int, default=1000); ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--folds", nargs="+", type=int); ap.add_argument("--out")
    a = ap.parse_args()
    D = CW.build_table(); E = CW.eligible(D); k = FO.load()["k"]
    W = json.load(open(a.walk)); Fz = json.load(open(a.forces))
    base = {str(f): replace(Z.Params(), **{kk: v for kk, v in W["by_fold"][str(f)].items() if kk in CW.WALK_KEYS}) for f in range(k)}
    folds = a.folds if a.folds is not None else list(range(k))
    variants = {"published": {n: getattr(Z.Params(), n) for n in CW.NAMES},
                "fitted": {"by_fold": {str(f): {n: Fz["by_fold"][str(f)][n] for n in CW.NAMES} for f in folds}}}
    items = []
    for f in folds:
        items += CW.items_for(E, [f], lambda g: str(int(g)), a.points, seed=7)[0]
    T = score(items, base, variants, a.workers)
    out = a.out or os.path.dirname(os.path.abspath(a.forces)); os.makedirs(out, exist_ok=True)
    T.to_csv(os.path.join(out, "heldout_points.csv"), index=False)
    md = ["# Phase 5 step 2c: held-out check of the fitted forces (north, development data)", "",
          f"Forces `{os.path.relpath(a.forces, HERE)}`, walking `{os.path.relpath(a.walk, HERE)}`; each fold scored with the parameters "
          f"fitted without it. Points: one-stage encounter crossings of the held-out fold, seeded sample of about {a.points} start "
          f"points per fold (seed 7, not the fitting sample), every 1 s from the curb entry. Same random draws for both force sets. "
          f"Lower is better: f_d = relative distance error (46), f_a = relative angle error (49), end error = distance between the "
          f"simulated and recorded position at t0 + h. Positions at h are interpolated between 0.04 s steps. `score_walk.py`."]
    md += table(T)
    open(os.path.join(out, "heldout.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    print(NL.join(md))


if __name__ == "__main__":
    main()
