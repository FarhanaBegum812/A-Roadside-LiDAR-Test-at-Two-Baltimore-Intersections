"""Phase 5 step 2: walking (desired speed, eq. 7; relaxation time tau) and interaction forces (NSGA-II, eqs. 46-50),
north crosswalk, development data, 5 day folds. Rules: PROTOCOL.md "Step 2 rules" (written before fitting).

  py -3.12 tools/pedmodel/calibrate_walk.py table                 crossing table (cached _cache_archive/walk_table.csv)
  py -3.12 tools/pedmodel/calibrate_walk.py speed                 eq. 7 + tau by fold -> output/phase5_walk_<date>/
  py -3.12 tools/pedmodel/calibrate_walk.py forces --walk <walk_params.json> [--pop 40 --gen 30 --points 4000]
                                                                  NSGA-II by fold -> output/phase5_forces_<date>/
  py -3.12 tools/pedmodel/calibrate_walk.py score --forces <forces_params.json> --walk <walk_params.json> [--points 1000]
                                                                  held-out objectives, published vs fitted; h = 1, 0.5, 2 s

Every fold is fitted on the other four; "all" = all development days (the set that would be frozen).
"""
import json
import os
import pickle
import sys
import time
import zlib
from dataclasses import replace
from datetime import datetime
from multiprocessing import Pool, Process, Queue

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import folds as FO  # noqa: E402
import phase3_behavior as P3  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

TABLE = os.path.join(HERE, "_cache_archive", "walk_table.csv")
NL = chr(10)
# Zeng (2017) Table 1: the 11 social-force parameters and their search ranges
RANGES = {"A_r": (0.1, 2.0), "B_r": (0.0, 16.0), "B_rT": (0.1, 0.8), "A_fp": (0.1, 0.28), "B_fp": (0.1, 0.8),
          "A_v": (0.1, 1.6), "B_v": (0.1, 1.8), "A_br": (0.1, 0.6), "B_br": (0.1, 5.0), "A_ba": (0.1, 0.45), "B_ba": (0.1, 1.7)}
NAMES = list(RANGES)
WALK_KEYS = ("a0", "a1", "a2", "sd_vd", "tau_mu", "tau_sd")


def kept(eid):
    d, h = eid[:10], int(eid[11:13])
    return (d, h) not in P3.EVENT_HOURS and d not in P3.EVENT_DAYS


# ------------------------------------------------------------------ table
def tau_fit(t, sp, t0, t1):
    from scipy.optimize import curve_fit
    m = (t >= t0) & (t <= t1)
    if m.sum() < 20 or t1 - t0 < 3.0:
        return None
    tt, v = t[m] - t0, sp[m]; v0 = v[0]
    try:
        (vd, tau), _ = curve_fit(lambda s, vd, tau: vd - (vd - v0) * np.exp(-s / tau), tt, v, p0=(max(v[-5:].mean(), 0.5), 1.5),
                                 bounds=([0.3, 0.1], [3.0, 10.0]))
    except Exception:
        return None
    res = v - (vd - (vd - v0) * np.exp(-tt / tau))
    return {"tau": float(tau), "tau_vd": float(vd), "tau_v0": float(v0), "tau_rmse": float(np.sqrt(np.mean(res ** 2))),
            "tau_r2": float(1 - np.sum(res ** 2) / max(np.sum((v - v.mean()) ** 2), 1e-9)), "tau_at_bound": bool(tau < 0.11 or tau > 9.9)}


def table_hour(path):
    ctx = pickle.load(open(path, "rb")); rows = []
    for ep in ctx["episodes"]:
        if not kept(ep["episode_id"]):
            continue
        cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
        S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]; sp = np.hypot(S[:, 3], S[:, 4])
        obs = RP.summarize_path(t, x, y, sp, cw)
        r = {"episode_id": ep["episode_id"], "file": os.path.basename(path), "direction": ep["direction"]}
        if not (np.isfinite(obs["t_in"]) and np.isfinite(obs["t_out"])):
            rows.append({**r, "status": "no curb crossings"}); continue
        prog = ((np.c_[x, y] - cw.p0) @ cw.d - cw.near) * cw.sign
        k_in = int(np.searchsorted(t, obs["t_in"]))
        p_in = (np.interp(obs["t_in"], t, x), np.interp(obs["t_in"], t, y))
        if (prog[:k_in] > 0).any() or abs(cw.sl(p_in)[1]) > cw.half + 3.0:
            rows.append({**r, "status": "side entry"}); continue
        road = (t >= obs["t_in"]) & (t <= obs["t_out"])
        clear = RP.clear_mask(ep, t, x, y)
        mid = road & (prog >= 2.0) & (prog <= cw.length - 2.0)
        dt = np.minimum(np.diff(t, append=t[-1]), 0.5)
        n_near = np.zeros(len(t))
        for q in ep["peds"]:
            a = RP.absolute(q, ep); a = a[np.r_[True, np.diff(a[:, 0]) > 0]]
            ok = road & (t >= a[0, 0]) & (t <= a[-1, 0])
            n_near[ok] += np.hypot(np.interp(t[ok], a[:, 0], a[:, 1]) - x[ok], np.interp(t[ok], a[:, 0], a[:, 2]) - y[ok]) <= 5.0
        r.update(status="ok", t_in=obs["t_in"], t_out=obs["t_out"], cross_s=obs["t_out"] - obs["t_in"],
                 two_stage=bool(obs["median_stop"] >= 1.0), encounter=bool((~clear[road]).any()),
                 t_w=RP.wait_before(t, sp, prog, obs["t_in"]), rho=float(n_near[road].mean() / (np.pi * 25.0)) if road.any() else 0.0,
                 vd_obs=float(np.median(sp[mid])) if mid.sum() >= 5 else np.nan,
                 clear_road_s=float(dt[road & clear & (prog >= 2.0) & (prog <= cw.length - 2.0)].sum()),
                 vd_own=float(np.median(sp[mid & clear])) if dt[mid & clear].sum() >= 2.0 else np.nan)
        # acceleration from standing (tau): standing within 4 m before entry, unobstructed crossing, no moving vehicle
        # within 10 m from the start of walking to the entry
        da_r, dm_r = RP.veh_dist(ep, t[road], x[road], y[road])
        r.update(min_any_road=float(da_r.min()) if road.any() else np.inf, min_mov_road=float(dm_r.min()) if road.any() else np.inf)
        stand = np.where((t < obs["t_in"]) & (prog > -4.0) & (sp < 0.3))[0]
        r["stood"] = bool(len(stand))
        if len(stand):                     # fit for every standing start; the vehicle rule is applied when selecting
            t0 = t[stand[-1]]; t1 = min(t0 + 8.0, obs["t_out"] - 1.0)
            w = (t >= t0) & (t <= obs["t_in"]); _, dm = RP.veh_dist(ep, t[w], x[w], y[w])
            r["tau_clear_start"] = bool((dm >= RP.ENC_MOV).all())
            w = (t >= t0) & (t <= t1); da, dm = RP.veh_dist(ep, t[w], x[w], y[w])
            r.update(min_any_fit=float(da.min()) if w.any() else np.inf, min_mov_fit=float(dm.min()) if w.any() else np.inf)
            f = tau_fit(t, sp, t0, t1)
            if f:
                r.update(f)
        rows.append(r)
    return rows


def build_table(workers=20):
    if os.path.exists(TABLE):
        return pd.read_csv(TABLE)
    files = [os.path.join(RP.CTX, f) for f in sorted(os.listdir(RP.CTX)) if f.endswith(".pkl")]
    rows = []
    with Pool(workers) as pool:
        for i, r in enumerate(pool.imap_unordered(table_hour, files), 1):
            rows += r
            if i % 200 == 0:
                print(f"  {i}/{len(files)} hours", flush=True)
    D = pd.DataFrame(rows); D["day"] = D.episode_id.str[:10]
    D["fold"] = D.day.map(FO.load()["fold_of_day"])
    D.to_csv(TABLE, index=False)
    return D


def eligible(D):
    return D[(D.status == "ok") & ~D.two_stage.astype(bool)]


# ------------------------------------------------------------------ step 2a: desired speed and tau
def fit_speed(D):
    from numpy.linalg import lstsq
    X = np.c_[D.t_w, D.rho, np.ones(len(D))]; b, *_ = lstsq(X, D.vd_own.values, rcond=None)
    res = D.vd_own.values - X @ b
    return {"a0": float(b[0]), "a1": float(b[1]), "a2": float(b[2]), "sd_vd": float(res.std(ddof=3))}


def tau_sample(D, any_m=RP.ENC_ANY):
    """standing starts, one-stage, converged fit not at a bound, no footprint within any_m and no moving vehicle within
    10 m during the fit window (amendment 2026-11-23)"""
    return D[(D.status == "ok") & ~D.two_stage.astype(bool) & D.tau.notna() & ~D.tau_at_bound.fillna(False).astype(bool)
             & (D.min_any_fit >= any_m) & (D.min_mov_fit >= RP.ENC_MOV)]


def speed_main():
    D = build_table(); E = eligible(D); U = E[E.vd_own.notna()]
    TS = tau_sample(D); TS1 = tau_sample(D, 1.0); k = FO.load()["k"]
    out = os.path.join(HERE, "output", "phase5_walk_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    res = {"by_fold": {}, "beijing": {"a0": 0.0027, "a1": -0.56, "a2": 1.35, "sd_vd": 0.54, "tau_mu": 2.2, "tau_sd": 0.5}}
    md = ["# Phase 5 step 2a: desired speed (eq. 7) and relaxation time, north crosswalk, development data", "",
          "Crossings: " + ", ".join(f"{s} {n:,}" for s, n in D.status.value_counts().items()) +
          f". Of the usable ones: one-stage {len(E):,} (unobstructed {int((~E.encounter.astype(bool)).sum()):,}, encounter "
          f"{int(E.encounter.astype(bool).sum()):,}); two-stage {int(((D.status == 'ok') & D.two_stage.astype(bool)).sum()):,} (scored separately).", "",
          f"Desired speed (amendment 2026-11-23): median speed on vehicle-free roadway samples, {len(U):,} one-stage crossings with "
          f">= 2 s of them. tau: {len(TS):,} standing starts with no footprint within 5 m and no moving vehicle within 10 m during the "
          f"fit window (of {int((D.stood.astype(bool) & (D.status == 'ok') & ~D.two_stage.astype(bool)).sum()):,} one-stage standing starts; "
          f"fits at a bound and failed fits left out). Sensitivity, 1 m to a footprint: {len(TS1):,} starts, tau mean {TS1.tau.mean():.2f}, "
          f"sd {TS1.tau.std():.2f}, median {TS1.tau.median():.2f} s.", "",
          "| fold | n speed | a0 (t_w) | a1 (rho) | a2 | sd | held-out vd RMSE: Beijing | local | n tau | tau mean | tau sd | tau median |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    bj = res["beijing"]
    for f in [*range(k), "all"]:
        tr = U if f == "all" else U[U.fold != f]; te = U[U.fold == f] if f != "all" else U.iloc[:0]
        s = fit_speed(tr); tt = TS if f == "all" else TS[TS.fold != f]
        s.update(tau_mu=float(tt.tau.mean()), tau_sd=float(tt.tau.std()))
        res["all_days" if f == "all" else "by_fold"] = s if f == "all" else {**res["by_fold"], str(f): s}
        if len(te):
            pred = lambda p: p["a0"] * te.t_w + p["a1"] * te.rho + p["a2"]   # noqa: E731
            e_b = np.sqrt(np.mean((pred(bj) - te.vd_own) ** 2)); e_l = np.sqrt(np.mean((pred(s) - te.vd_own) ** 2))
        else:
            e_b = e_l = np.nan
        md.append(f"| {f} | {len(tr):,} | {s['a0']:.4f} | {s['a1']:.2f} | {s['a2']:.3f} | {s['sd_vd']:.3f} | {e_b:.3f} | {e_l:.3f} | "
                  f"{len(tt):,} | {s['tau_mu']:.2f} | {s['tau_sd']:.2f} | {tt.tau.median():.2f} |")
    md += ["", f"Beijing (Zeng 2017 Appendix A; tau from Zeng 2014a): a0 {bj['a0']}, a1 {bj['a1']}, a2 {bj['a2']}, sd {bj['sd_vd']}, "
           f"tau N({bj['tau_mu']}, {bj['tau_sd']}).", "",
           f"Desired speed (vehicle-free samples): median {U.vd_own.median():.2f} m/s (p10 {U.vd_own.quantile(.1):.2f}, p90 "
           f"{U.vd_own.quantile(.9):.2f}); all roadway samples of the same crossings {U.vd_obs.median():.2f} m/s. tau fits: median RMSE {TS.tau_rmse.median():.3f} m/s, median R2 {TS.tau_r2.median():.2f}; "
           f"tau p10 {TS.tau.quantile(.1):.2f}, p90 {TS.tau.quantile(.9):.2f} s. Speeds are centred differences over +-0.3 s, which "
           f"smooth the start of walking and lengthen tau slightly."]
    open(os.path.join(out, "walk.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    json.dump(res, open(os.path.join(out, "walk_params.json"), "w"), indent=1)
    print(NL.join(md)); print("->", out)


# ------------------------------------------------------------------ step 2c: interaction forces (NSGA-II)
def build_points(items, base_by_fold, h):
    """items: [(file, eid, fold_key, vd_target, t_w)] -> start points every 1 s from the curb entry to h before the exit"""
    pts = []; by_file = {}
    for it in items:
        by_file.setdefault(it[0], []).append(it)
    for f, its in by_file.items():
        ctx = pickle.load(open(os.path.join(RP.CTX, f), "rb")); eps = {e["episode_id"]: e for e in ctx["episodes"]}
        for _, eid, fk, vd_t, tw in its:
            ep = eps[eid]; prm = base_by_fold[fk]
            cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
            S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]; sp = np.hypot(S[:, 3], S[:, 4])
            obs = RP.summarize_path(t, x, y, sp, cw)
            j = min(int(np.searchsorted(t, obs["t_out"] + 2.0)), len(t) - 1)
            k0 = int(round(prm.T_fp / prm.dt)); nh = int(round(h / prm.dt))
            for ts in np.arange(obs["t_in"], obs["t_out"] - h + 1e-9, 1.0):
                sc = RP.Scene(ep, ts - k0 * prm.dt, ts + h, prm)
                okv = np.isfinite(sc.V[:, :, 0]).any(0); okp = np.isfinite(sc.P[:, :, 0]).any(0)
                sc.V, sc.vl, sc.vw = sc.V[:, okv], sc.vl[okv], sc.vw[okv]; sc.vid = [v for v, o in zip(sc.vid, okv) if o]
                sc.P = sc.P[:, okp]
                p0 = np.array([np.interp(ts, t, x), np.interp(ts, t, y)])
                p1 = np.array([np.interp(ts + h, t, x), np.interp(ts + h, t, y)])
                pts.append({"eid": eid, "fold": fk, "sc": sc, "cw": cw, "k0": k0, "nh": nh, "t0": ts, "p0": p0,
                            "v0": np.array(RP.back_vel(t, x, y, ts)), "step_obs": p1 - p0, "dest": (x[j], y[j]),
                            "vd_target": vd_t, "t_w": tw, "seed": zlib.crc32(f"{eid}|{ts:.2f}".encode())})
    return pts


def eval_point(pt, prm, R=60.0):
    rng = np.random.default_rng(pt["seed"])
    ped = Z.new_ped(pt["p0"], pt["v0"], pt["dest"], prm, rng); ped.entered = True; ped.go = True; ped.tw = pt["t_w"]
    sc, k0 = pt["sc"], pt["k0"]
    if np.isfinite(pt["vd_target"]):              # the person's own desired speed (PROTOCOL step 2)
        env = sc.env(k0, True, np.nan, R)
        rho = (int(np.sum(np.hypot(*(env.ped_p - ped.p).T) <= prm.dens_r)) if len(env.ped_p) else 0) / (np.pi * prm.dens_r ** 2)
        ped.vd_err = float(pt["vd_target"] - (prm.a0 * ped.tw + prm.a1 * rho + prm.a2))
    for k in range(pt["nh"]):
        Z.step(ped, sc.env(k0 + k, True, np.nan, R), pt["cw"], prm, rng, pt["t0"] + k * prm.dt)
    est = ped.p - pt["p0"]; ob = pt["step_obs"]
    d_est, d_obs = float(np.hypot(*est)), float(np.hypot(*ob))
    fd = abs(d_est - d_obs) / max(d_obs, 0.3)     # eq. 46-48; CHOICE: denominator floored at 0.3 m (standing / yielding)
    fa = (1 - float(est @ ob) / (d_est * d_obs)) / 2 if d_obs >= 0.1 and d_est > 1e-6 else np.nan   # eq. 49-50
    return fd, fa


def _worker(items, base_by_fold, h, qin, qout, wid):
    pts = build_points(items, base_by_fold, h)
    qout.put(("ready", wid, len(pts)))
    while True:
        msg = qin.get()
        if msg is None:
            return
        thetas, fkeys = msg; out = np.zeros((len(thetas), len(fkeys), 4))
        for i, th in enumerate(thetas):
            for pt in pts:
                t_ = th["by_fold"][pt["fold"]] if "by_fold" in th else th      # per-fold parameter sets (held-out scoring)
                fd, fa = eval_point(pt, replace(base_by_fold[pt["fold"]], **t_))
                j = fkeys.index(pt["fold"]); out[i, j, 0] += fd; out[i, j, 1] += 1
                if np.isfinite(fa):
                    out[i, j, 2] += fa; out[i, j, 3] += 1
        qout.put(("res", wid, out))


class ShardPool:
    """persistent workers, each holding its own start points; evaluate() returns (f_distance, f_angle) per theta"""

    def __init__(self, items, base_by_fold, h, workers):
        self.fkeys = sorted({it[2] for it in items})
        rng = np.random.default_rng(0); idx = rng.permutation(len(items))
        shards = [[items[i] for i in idx[w::workers]] for w in range(workers)]
        self.qin = [Queue() for _ in shards]; self.qout = Queue()
        self.ps = [Process(target=_worker, args=(sh, base_by_fold, h, self.qin[w], self.qout, w), daemon=True) for w, sh in enumerate(shards)]
        for p in self.ps:
            p.start()
        self.n_points = sum(self.qout.get()[2] for _ in self.ps)

    def evaluate(self, thetas, per_fold=False):
        """(f_distance, f_angle) per theta; per_fold: dict fold -> array, plus the point counts"""
        for q in self.qin:
            q.put((thetas, self.fkeys))
        tot = sum(self.qout.get()[2] for _ in self.ps)
        if per_fold:
            return {f: (np.c_[tot[:, j, 0] / tot[:, j, 1], tot[:, j, 2] / tot[:, j, 3]], int(tot[0, j, 1])) for j, f in enumerate(self.fkeys)}
        t = tot.sum(1)
        return np.c_[t[:, 0] / t[:, 1], t[:, 2] / t[:, 3]]

    def close(self):
        for q in self.qin:
            q.put(None)
        for p in self.ps:
            p.join(timeout=10)


def items_for(E, folds_in, base_key, cap, seed):
    """one-stage encounter crossings on the given folds, sampled (seeded) until about `cap` start points"""
    C = E[E.encounter.astype(bool) & E.fold.isin(folds_in)].sample(frac=1.0, random_state=seed)
    n_pts = np.floor(np.maximum(C.cross_s - 1.0, 0)) + 1; keep = np.cumsum(n_pts) <= cap
    C = C[keep.values]
    vt = C.vd_own.where(C.vd_own.notna(), np.nan)
    return [(r.file, r.episode_id, base_key(r.fold), v, r.t_w) for r, v in zip(C.itertuples(), vt)], C


def forces_main(walk_file, pop, gen, cap, workers, resume=None):
    from pymoo.algorithms.moo.nsga2 import NSGA2
    from pymoo.core.problem import Problem
    from pymoo.optimize import minimize
    D = build_table(); E = eligible(D); k = FO.load()["k"]
    W = json.load(open(walk_file)); wsets = {**{str(f): W["by_fold"][str(f)] for f in range(k)}, "all": W["all_days"]}
    base = {fk: replace(Z.Params(), **{kk: v for kk, v in ws.items() if kk in WALK_KEYS}) for fk, ws in wsets.items()}
    out = resume or os.path.join(HERE, "output", "phase5_forces_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    pub = np.array([getattr(Z.Params(), n) for n in NAMES]); xl = np.array([RANGES[n][0] for n in NAMES]); xu = np.array([RANGES[n][1] for n in NAMES])
    res = {"walk_file": walk_file, "pop": pop, "gen": gen, "cap_points": cap, "h": 1.0, "by_fold": {}, "pareto": {}}
    if resume:      # keep the folds already fitted (same items, seeds and settings), fit the rest
        old = json.load(open(os.path.join(out, "forces_params.json")))
        assert (old["walk_file"], old["pop"], old["gen"], old["cap_points"]) == (walk_file, pop, gen, cap), "resume: settings differ"
        res = old
    log = open(os.path.join(out, "log.txt"), "a" if resume else "w")

    class Prob(Problem):
        def __init__(self, sp):
            super().__init__(n_var=len(NAMES), n_obj=2, xl=xl, xu=xu); self.sp = sp; self.ng = 0

        def _evaluate(self, X, out_, *a, **kw):
            t0 = time.time(); out_["F"] = self.sp.evaluate([dict(zip(NAMES, map(float, x))) for x in X]); self.ng += 1
            b = out_["F"].sum(1).argmin()
            msg = f"  gen {self.ng}: best equal-weight {out_['F'][b].round(4).tolist()}  ({time.time() - t0:.0f} s)"
            print(msg, flush=True); log.write(msg + NL); log.flush()

    for f in [*range(k), "all"]:
        fk = str(f)
        if fk in res["by_fold"] or (fk == "all" and "all_days" in res):
            print(f"fold {fk}: already fitted, kept", flush=True); continue
        folds_in = [g for g in range(k) if g != f] if f != "all" else list(range(k))
        items, C = items_for(E, folds_in, lambda _: fk, cap, seed=2026)
        sp = ShardPool(items, base, 1.0, workers)
        print(f"fold {fk}: {len(items)} crossings, {sp.n_points} start points", flush=True); log.write(f"fold {fk}: {len(items)} crossings, {sp.n_points} points{NL}")
        rng = np.random.default_rng(2026); X0 = np.vstack([pub, xl + rng.random((pop - 1, len(NAMES))) * (xu - xl)])
        r = minimize(Prob(sp), NSGA2(pop_size=pop, sampling=X0), ("n_gen", gen), seed=2026, verbose=False)
        Fp, Xp = np.atleast_2d(r.F), np.atleast_2d(r.X); b = int((0.5 * Fp[:, 0] + 0.5 * Fp[:, 1]).argmin())
        f_pub = sp.evaluate([dict(zip(NAMES, map(float, pub)))])[0]
        sp.close()
        sel = dict(zip(NAMES, map(float, Xp[b])))
        entry = {**sel, "f_distance": float(Fp[b, 0]), "f_angle": float(Fp[b, 1]), "train_published": f_pub.tolist(),
                 "n_crossings": len(items), "n_points": sp.n_points}
        if f == "all":
            res["all_days"] = entry
        else:
            res["by_fold"][fk] = entry
        res["pareto"][fk] = {"F": Fp.tolist(), "X": Xp.tolist()}
        json.dump(res, open(os.path.join(out, "forces_params.json"), "w"), indent=1)
        print(f"fold {fk}: selected {np.round(Xp[b], 3).tolist()} F {Fp[b].round(4).tolist()} (published on the same points {f_pub.round(4).tolist()})", flush=True)
    print("->", out)


def score_main(forces_file, walk_file, cap, workers):
    """held-out days: Zeng's objectives for the published forces and for the forces fitted without that fold, at the
    fitted step h = 1 s and the sensitivity steps 0.5 s and 2 s (one-stage encounter crossings, ~cap points per fold)"""
    D = build_table(); E = eligible(D); k = FO.load()["k"]
    W = json.load(open(walk_file)); Fz = json.load(open(forces_file))
    base = {str(f): replace(Z.Params(), **{kk: v for kk, v in W["by_fold"][str(f)].items() if kk in WALK_KEYS}) for f in range(k)}
    pub = {n: getattr(Z.Params(), n) for n in NAMES}
    fit = {"by_fold": {str(f): {n: Fz["by_fold"][str(f)][n] for n in NAMES} for f in range(k)}}
    md = ["# Phase 5 step 2c: held-out check of the fitted forces (north, development data)", "",
          f"Forces: `{os.path.relpath(forces_file, HERE)}`; walking: `{os.path.relpath(walk_file, HERE)}` (fold sets in both). Points: one-stage "
          f"encounter crossings of the held-out fold, seeded sample of about {cap} start points per fold (seed 7, not the fitting sample). "
          f"Lower is better. f_d = relative distance error (46), f_a = relative angle error (49).", "",
          "| step h | fold | points | f_d published | f_d fitted | f_a published | f_a fitted | equal-weight published | fitted |", "|---|---|---|---|---|---|---|---|---|"]
    for h in (1.0, 0.5, 2.0):
        items = []
        for f in range(k):
            items += items_for(E, [f], lambda g: str(int(g)), cap, seed=7)[0]
        sp = ShardPool(items, base, h, workers)
        rp, rf = sp.evaluate([pub], per_fold=True), sp.evaluate([fit], per_fold=True); sp.close()
        tot = np.zeros((2, 2)); n_all = 0
        for f in sp.fkeys:
            (a, n), (b, _) = rp[f], rf[f]; a, b = a[0], b[0]; tot += n * np.vstack([a, b]); n_all += n
            md.append(f"| {h} | {f} | {n:,} | {a[0]:.4f} | {b[0]:.4f} | {a[1]:.5f} | {b[1]:.5f} | {a.mean():.4f} | {b.mean():.4f} |")
        tot /= n_all
        md.append(f"| {h} | **all** | {n_all:,} | {tot[0, 0]:.4f} | {tot[1, 0]:.4f} | {tot[0, 1]:.5f} | {tot[1, 1]:.5f} | {tot[0].mean():.4f} | {tot[1].mean():.4f} |")
        print(NL.join(md[-6:]), flush=True)
    open(os.path.join(os.path.dirname(forces_file), "heldout.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    print(NL.join(md))


def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["table", "speed", "forces", "score"])
    ap.add_argument("--walk"); ap.add_argument("--forces"); ap.add_argument("--pop", type=int, default=40); ap.add_argument("--gen", type=int, default=30)
    ap.add_argument("--points", type=int, default=4000); ap.add_argument("--workers", type=int, default=20); ap.add_argument("--resume")
    a = ap.parse_args()
    if a.cmd == "table":
        D = build_table(a.workers); print(D.status.value_counts().to_string())
        E = eligible(D); print("one-stage", len(E), "encounter", int(E.encounter.astype(bool).sum()), "tau fits", len(tau_sample(D)))
    elif a.cmd == "speed":
        speed_main()
    elif a.cmd == "score":
        score_main(a.forces, a.walk, a.points, a.workers)
    else:
        forces_main(a.walk, a.pop, a.gen, a.points, a.workers, a.resume)


if __name__ == "__main__":
    main()
