"""Replay harness (Phase 4.2): one simulated pedestrian, everyone else from the recorded tracks (Zeng's own
validation setup). DEVELOPMENT data only (Nov-Dec 2025 archive).

  py -3.12 tools/pedmodel/replay.py context [--days N] [--workers 20]     build per-crossing context (north)
  py -3.12 tools/pedmodel/replay.py run [--sample 500] [--seeds 3] [--tag zeng_published]

context: for every complete NORTH crossing (episode ids as in ped_tracks_archive.py) store the subject's recorded track,
  the other pedestrians (joined persons) and vehicles that come within VIEW_R of the subject during the window, and the
  signal changes from 120 s before the window. Cache: _cache_archive/ctx/<YYYY-MM-DD_HH>.pkl
run: simulate each crossing with zeng2017.step and compare with the recorded crossing:
  curb entry time and the vehicle signal at entry, entry to the far lanes (past the median), two-stage stop, curb-to-curb
  time, position error over time, min PET with the replayed vehicles. Results: output/replay_<tag>_<date>/

Start, destination and the pedestrian signal are CHOICES (ZENG_CHOICES.md):
  start = the later of (30 s before the curb entry, the last time the person was >= 5 m before the curb, track start);
  destination = the recorded position 2 s after the far-curb exit;
  pedestrian green = both parallel through phases green (4-8 for north), ASSUMED; red duration R in (35) = the median
  red duration of the development timeline (the pedestrian is not given the remaining red time).
"""
import argparse
import json
import math
import os
import pickle
import sys
import time
import zlib
from datetime import datetime, timedelta
from multiprocessing import Pool
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import ped_crossings as PC  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import ped_tracks_archive as T  # noqa: E402
import zeng2017 as Z  # noqa: E402
from livetwin.conflicts import build_tracks  # noqa: E402

CTX = os.path.join(HERE, "_cache_archive", "ctx"); os.makedirs(CTX, exist_ok=True)
CWS = json.load(open(PCA.CW_FILE))["crosswalks"]
SIDE = "north"
VIEW_R, PRE_S, POST_S, SIG_PRE = 40.0, 35.0, 90.0, 120.0
TZ = ZoneInfo("America/New_York")
P_PH, X_PH = {"4", "8"}, {"2", "6"}


CTX_VERSION = 3   # 2: neighbour times relative to the episode (v1: epoch seconds in float32 = 128 s steps); 3: + vehicle net movement


def code_key():
    """version + the source of everything that builds the context (not the run code)"""
    import hashlib
    import inspect
    h = hashlib.sha1(T.code_key().encode())
    h.update(repr((CTX_VERSION, SIDE, VIEW_R, PRE_S, POST_S, SIG_PRE)).encode())
    for f in (_vel, context_hour):
        h.update(inspect.getsource(f).replace(chr(13), "").encode())    # line-ending independent
    return h.hexdigest()[:12]


# ---------------------------------------------------------------- context
_G = {}


def _init(key):
    _G["key"] = key; _G["site"] = A.archive_site()


def _vel(t, x, y):
    i0 = np.maximum(np.arange(len(t)) - 3, 0); i1 = np.minimum(np.arange(len(t)) + 3, len(t) - 1)
    dt = np.maximum(t[i1] - t[i0], 1e-3)
    return (x[i1] - x[i0]) / dt, (y[i1] - y[i0]) / dt


def context_hour(job):
    name, files, core = job
    path = os.path.join(CTX, name + ".pkl")
    if os.path.exists(path):
        try:
            if pickle.load(open(path, "rb")).get("key") == _G["key"]:
                return name, -1
        except Exception:
            pass
    frames = A.load_frames(files)
    c0 = A.file_start_local(core[0]); c1 = A.file_start_local(core[-1]) + timedelta(minutes=5)
    e0, e1 = c0.replace(tzinfo=TZ).timestamp(), c1.replace(tzinfo=TZ).timestamp()
    ft = np.array([fr.t for fr in frames]) if frames else np.zeros(0)
    inc = (ft >= e0) & (ft < e1)
    out = {"key": _G["key"], "hour": name, "episodes": []}
    if inc.sum() >= 50 and np.median(np.diff(ft[inc])) <= 0.5:
        sig = T.signal_changes(frames, ft[0], ft[-1] + 1)
        tracks = build_tracks(frames, _G["site"])
        vehs = [t for t in tracks if t.kind == "veh"]
        persons, _ = PC.join_peds(tracks)
        cw = CWS[SIDE]
        for pe in persons:
            for c in PC.crossings_of(pe, cw, SIDE):
                if c["status"] != "complete" or not e0 <= c["t_in"] < e1:
                    continue
                k = c["idx"]; eid = f"{name}|{SIDE}|{'+'.join(map(str, pe.ids))}|{int(k[0])}"
                w0, w1 = c["t_in"] - PRE_S, c["t_out"] + POST_S
                m = (pe.t >= w0) & (pe.t <= w1)
                vx, vy = _vel(pe.t[m], pe.x[m], pe.y[m])
                subj = np.c_[pe.t[m], pe.x[m], pe.y[m], vx, vy].astype(np.float64)
                peds, vv = [], []
                for q in persons:
                    if q is pe or q.t[-1] < w0 or q.t[0] > w1:
                        continue
                    mq = (q.t >= w0 - 3) & (q.t <= w1)
                    if mq.sum() < 3:
                        continue
                    if np.min(np.hypot(q.x[mq] - np.interp(q.t[mq], subj[:, 0], subj[:, 1]),
                                       q.y[mq] - np.interp(q.t[mq], subj[:, 0], subj[:, 2]))) > VIEW_R:
                        continue
                    qx, qy = _vel(q.t[mq], q.x[mq], q.y[mq])
                    peds.append(np.c_[q.t[mq] - w0, q.x[mq], q.y[mq], qx, qy].astype(np.float32))   # time relative to w0
                for v in vehs:
                    if v.t[-1] < w0 or v.t[0] > w1:
                        continue
                    mv = (v.t >= w0) & (v.t <= w1)
                    if mv.sum() < 3 or np.min(np.hypot(v.x[mv] - np.interp(v.t[mv], subj[:, 0], subj[:, 1]),
                                                       v.y[mv] - np.interp(v.t[mv], subj[:, 0], subj[:, 2]))) > VIEW_R:
                        continue
                    vv.append({"id": str(v.id), "cls": str(v.cls), "l": float(v.l), "w": float(v.w),
                               "a": np.c_[v.t[mv] - w0, v.x[mv], v.y[mv], v.vx[mv], v.vy[mv], np.radians(v.hd[mv]), v.net[mv]].astype(np.float32)})
                out["episodes"].append({"episode_id": eid, "direction": c["direction"], "t_in": c["t_in"], "t_out": c["t_out"], "t_ref": w0,
                                        "subject": subj, "peds": peds, "vehs": vv,
                                        "signal": [s for s in sig if w0 - SIG_PRE <= s[0] <= w1]})
    pickle.dump(out, open(path, "wb"), protocol=pickle.HIGHEST_PROTOCOL)
    return name, len(out["episodes"])


def build_context(days, workers):
    J = PCA.jobs(list(A.DEV_MONTHS), days); key = code_key()
    print(f"context: {len(J)} hours, key {key}", flush=True); t0 = time.time(); n = 0
    with Pool(workers, initializer=_init, initargs=(key,)) as pool:
        for i, (_, k) in enumerate(pool.imap_unordered(context_hour, J), 1):
            n += max(k, 0)
            if i % 100 == 0 or i == len(J):
                print(f"  {i}/{len(J)} hours, {n} new north episodes, {(time.time() - t0) / 60:.1f} min", flush=True)


# ---- run
class SigWin:
    """pedestrian signal for the Zeng baseline from the recorded vehicle phases"""

    def __init__(self, sig, R):
        self.t = np.array([s[0] for s in sig]); self.g = [set(s[1].split("-")) - {"none"} for s in sig]; self.R = R
        pall = np.array([P_PH <= g for g in self.g])
        self.p_end = self.t[1:][pall[:-1] & ~pall[1:]] if len(pall) > 1 else np.zeros(0)
        self.pall = pall
        xany = np.array([bool(g & X_PH) for g in self.g])
        self.x_end = self.t[1:][xany[:-1] & ~xany[1:]] if len(xany) > 1 else np.zeros(0)

    def stage(self, t):
        i = int(np.searchsorted(self.t, t, "right") - 1)
        if i < 0:
            return "unknown"
        jx = np.searchsorted(self.x_end, t, "right") - 1; jp = np.searchsorted(self.p_end, t, "right") - 1
        lx = t - self.x_end[jx] if jx >= 0 else 1e9; lp = t - self.p_end[jp] if jp >= 0 else 1e9
        return label(self.g[i], lx, lp)

    def at(self, t):
        i = int(np.searchsorted(self.t, t, "right") - 1)
        if i < 0:
            return False, float("nan"), set()
        green = bool(self.pall[i])
        j = np.searchsorted(self.p_end, t, "right") - 1
        t_red = float("nan") if green or j < 0 else float(t - self.p_end[j])
        return green, t_red, self.g[i]


def label(g, lx, lp):
    if P_PH <= g:
        return "P green"
    if g & X_PH:
        return "X green"
    return "after X, before P" if lx < lp else "after P, before X"


def stage_label(sw, t):
    return sw.stage(t)


def red_duration_median():
    """median length of the pedestrian red (end of P green -> next P green) over the development timeline"""
    path = os.path.join(HERE, "_cache_archive", "red_median_north.json")
    if os.path.exists(path):
        return json.load(open(path))["R"]
    sig, _ = T.load_all()
    t = np.array([s[0] for s in sig]); pall = np.array([P_PH <= (set(s[1].split("-")) - {"none"}) for s in sig])
    on = t[1:][~pall[:-1] & pall[1:]]; off = t[1:][pall[:-1] & ~pall[1:]]
    j = np.searchsorted(on, off); ok = j < len(on); d = on[j[ok]] - off[ok]; d = d[d < 300]
    R = float(np.median(d)); json.dump({"R": R, "n": int(len(d))}, open(path, "w")); return R


def absolute(a, ep):
    """stored neighbour array -> float64 with absolute epoch time in column 0"""
    a = a.astype(np.float64); a[:, 0] += ep["t_ref"]
    return a


class Scene:
    """recorded neighbours resampled on the simulation grid"""

    def __init__(self, ep, t0, t1, prm):
        self.t0, self.dt = t0, prm.dt; n = int((t1 - t0) / prm.dt) + 1; self.n = n
        grid = t0 + np.arange(n) * prm.dt
        self.K = int(round(prm.T_fp / prm.fp_step)); self.kstep = int(round(prm.fp_step / prm.dt))

        def res(a, cols):
            a = a[np.r_[True, np.diff(a[:, 0]) > 0]]          # drop repeated times (overlapping joined fragments)
            out = np.full((n, len(cols)), np.nan)
            ok = (grid >= a[0, 0]) & (grid <= a[-1, 0])
            for j, c in enumerate(cols):
                out[ok, j] = np.interp(grid[ok], a[:, 0], a[:, c])
            return out
        self.P = np.stack([res(absolute(p, ep), [1, 2, 3, 4]) for p in ep["peds"]], 1) if ep["peds"] else np.full((n, 0, 4), np.nan)
        V = []
        for v in ep["vehs"]:
            a = absolute(v["a"], ep); h = np.unwrap(a[:, 5]); a = np.c_[a[:, :5], h]
            V.append(res(a, [1, 2, 3, 4, 5]))
        self.V = np.stack(V, 1) if V else np.full((n, 0, 5), np.nan)
        self.vl = np.array([v["l"] for v in ep["vehs"]]); self.vw = np.array([v["w"] for v in ep["vehs"]])
        self.vid = [v["id"] for v in ep["vehs"]]

    def env(self, k, green, t_red, R, stage=None):
        P = self.P[k]; okp = np.isfinite(P[:, 0])
        hist = np.full((self.K, int(okp.sum()), 2), np.nan)
        for j in range(self.K):
            kk = k - (j + 1) * self.kstep
            if kk >= 0:
                hist[j] = self.P[kk][okp, :2]
        V = self.V[k]; okv = np.isfinite(V[:, 0])
        return Z.Env(P[okp, :2], P[okp, 2:4], hist, V[okv, :2], V[okv, 2:4], V[okv, 4], self.vl[okv], self.vw[okv],
                     [self.vid[i] for i in np.where(okv)[0]], green, t_red, R, stage)


def cross_time(t, s, line, sign, after=None):
    """first time the path passes s = line in the walking direction"""
    pr = (s - line) * sign
    idx = np.where((pr[1:] >= 0) & (pr[:-1] < 0))[0]
    if after is not None:
        idx = idx[t[idx] >= after]
    if not len(idx):
        return float("nan")
    i = idx[0]; f = -pr[i] / (pr[i + 1] - pr[i])
    return float(t[i] + f * (t[i + 1] - t[i]))


def summarize_path(t, x, y, sp, cw):
    s = (np.c_[x, y] - cw.p0) @ cw.d
    t_in = cross_time(t, s, cw.near, cw.sign); t_out = cross_time(t, s, cw.far, cw.sign, after=t_in if np.isfinite(t_in) else None)
    far_edge = (cw.median[1] if cw.sign > 0 else cw.median[0]) if cw.median else None
    t_far = cross_time(t, s, far_edge, cw.sign, after=t_in if np.isfinite(t_in) else None) if far_edge is not None else float("nan")
    stop = 0.0; first = (np.nan, np.nan)      # first continuous median stop >= 1 s: (start, restart = next sample)
    if cw.median:
        m = (s > cw.median[0]) & (s < cw.median[1]) & (sp < 0.3)
        if np.isfinite(t_in):
            m &= t >= t_in
        idx = np.where(m)[0]
        if len(idx):
            for run in np.split(idx, np.where(np.diff(idx) > 1)[0] + 1):
                stop = max(stop, float(t[run[-1]] - t[run[0]]))
                if np.isnan(first[0]) and t[run[-1]] - t[run[0]] >= 1.0:
                    first = (float(t[run[0]]), float(t[min(run[-1] + 1, len(t) - 1)]))
    return {"t_in": t_in, "t_out": t_out, "t_far": t_far, "median_stop": stop, "med_stop_t0": first[0], "med_restart_t": first[1]}


def min_pet(t, x, y, ep, t_lo, t_hi):
    """Phase 3 rule (ped_tracks_archive.passes / ped_crossings.vehicle_interaction): vehicle samples moving
    (speed > 1.5 m/s and net movement > 1.5 m/s), footprint + 0.5 m covering a point of the path in [t_lo, t_hi]"""
    best = float("inf")
    m = (t >= t_lo) & (t <= t_hi)
    px, py, pt = x[m], y[m], t[m]
    if not len(pt):
        return best
    for v in ep["vehs"]:
        a = absolute(v["a"], ep); sp = np.hypot(a[:, 3], a[:, 4]); mv = (sp > 1.5) & (a[:, 6] > 1.5)
        if mv.sum() == 0:
            continue
        a = a[mv]; c, s_ = np.cos(a[:, 5])[None, :], np.sin(a[:, 5])[None, :]
        dx = px[:, None] - a[None, :, 1]; dy = py[:, None] - a[None, :, 2]
        ins = (np.abs(dx * c + dy * s_) < v["l"] / 2 + 0.5) & (np.abs(-dx * s_ + dy * c) < v["w"] / 2 + 0.5)
        if ins.any():
            g = np.abs(pt[:, None] - a[None, :, 0]); g[~ins] = np.inf; best = min(best, float(g.min()))
    return best


ENC_ANY, ENC_MOV = 5.0, 10.0      # m, encounter: a vehicle footprint this close, or a moving one this close (PROTOCOL step 2)
ENTRY_MAX_S = 60.0               # s, entry-start runs stop after this long on the crosswalk


def veh_dist(ep, t, x, y):
    """per subject sample: distance to the nearest vehicle footprint, and to the nearest moving one (Phase 3 rule:
    speed and net movement > 1.5 m/s)"""
    d_any = np.full(len(t), np.inf); d_mov = np.full(len(t), np.inf)
    for v in ep["vehs"]:
        a = absolute(v["a"], ep); a = a[np.r_[True, np.diff(a[:, 0]) > 0]]
        ok = (t >= a[0, 0]) & (t <= a[-1, 0])
        if len(a) < 2 or not ok.any():
            continue
        tt = t[ok]; f = lambda c: np.interp(tt, a[:, 0], c)   # noqa: E731
        hd = f(np.unwrap(a[:, 5])); dx = x[ok] - f(a[:, 1]); dy = y[ok] - f(a[:, 2]); c, s = np.cos(hd), np.sin(hd)
        lx = np.abs(dx * c + dy * s) - v["l"] / 2; ly = np.abs(-dx * s + dy * c) - v["w"] / 2
        d = np.hypot(np.maximum(lx, 0), np.maximum(ly, 0))
        d_any[ok] = np.minimum(d_any[ok], d)
        mv = (np.hypot(f(a[:, 3]), f(a[:, 4])) > 1.5) & (f(a[:, 6]) > 1.5)
        d_mov[ok] = np.where(mv, np.minimum(d_mov[ok], d), d_mov[ok])
    return d_any, d_mov


def clear_mask(ep, t, x, y):
    da, dm = veh_dist(ep, t, x, y)
    return (da >= ENC_ANY) & (dm >= ENC_MOV)


def wait_before(t, sp, prog, t_in, zone=4.0):
    """t_w of eq. (7): time below 0.3 m/s within `zone` m of the curb before the entry (sample gaps capped at 0.5 s)"""
    dt = np.minimum(np.diff(t, append=t[-1]), 0.5)
    return float(dt[(t < t_in) & (prog > -zone) & (sp < 0.3)].sum())


def back_vel(t, x, y, tq, w=0.5):
    """velocity at tq from the positions at tq - w and tq (no look-ahead)"""
    return ((np.interp(tq, t, x) - np.interp(tq - w, t, x)) / w, (np.interp(tq, t, y) - np.interp(tq - w, t, y)) / w)


def _sensitivity(ped, cw, p_start, eid, seed, tau_list, dest_rule):
    if tau_list:
        import zlib
        ped.tau = float(np.random.default_rng(zlib.crc32(f"tau|{eid}|{seed}".encode())).choice(tau_list))
    if dest_rule == "entry":
        l0 = cw.sl(np.asarray(p_start, float))[1]
        ped.dest = cw.p0 + cw.d * (cw.far + 2.0 * cw.sign) + cw.n * float(np.clip(l0, -cw.half, cw.half))
    elif dest_rule != "recorded":
        raise ValueError(dest_rule)


def _zone(cw, s):
    pr = (s - cw.near) * cw.sign
    if pr < 0:
        return "before the curb"
    if pr > cw.length:
        return "past the far curb"
    if cw.median:
        a, b = (cw.median if cw.sign > 0 else cw.median[::-1])
        if (s - a) * cw.sign < 0:
            return "near lanes"
        return "median" if (s - b) * cw.sign <= 0 else "far lanes"
    return "roadway"


def clearance_stats(sw, cw, obs, sim, O, M):
    """C2 scoring (PROTOCOL "C2 rules"): T = first end of P green after the curb entry, for entries during P green.
    Recorded-affected = recorded far-curb exit after T. For both paths: zone at T, far-lane time after T, mean speed on
    the roadway in [T-3, T) and [T, T+3)."""
    r = {"pg_end_T": np.nan, "obs_affected": False}
    t_in = obs["t_in"]
    if not (np.isfinite(t_in) and sw.at(t_in)[0]):
        return r
    j = np.searchsorted(sw.p_end, t_in, "right")
    if j >= len(sw.p_end):
        return r
    T = float(sw.p_end[j]); r["pg_end_T"] = T; r["obs_affected"] = bool(np.isfinite(obs["t_out"]) and obs["t_out"] > T)
    for k, P, (tt, xx, yy, vv) in (("obs", obs, O), ("sim", sim, M)):
        if not (tt[0] <= T <= tt[-1]):
            r[f"{k}_zone_T"] = "past the far curb" if np.isfinite(P["t_out"]) and P["t_out"] <= T else None
        else:
            s_T = (np.array([np.interp(T, tt, xx), np.interp(T, tt, yy)]) - cw.p0) @ cw.d
            r[f"{k}_zone_T"] = _zone(cw, float(s_T))
        to, tf = P["t_out"], P["t_far"]
        r[f"{k}_far_after_T"] = (max(0.0, to - max(T, tf if np.isfinite(tf) else T)) if np.isfinite(to) else np.nan)
        road = (tt >= P["t_in"]) & ((tt <= to) if np.isfinite(to) else True)
        for nm, lo, hi in (("before", T - 3.0, T), ("after", T, T + 3.0)):
            m = road & (tt >= lo) & (tt < hi)
            r[f"{k}_speed_{nm}_T"] = float(np.mean(vv[m])) if m.sum() >= 3 else np.nan
    return r


def simulate(ep, prm, seed, R, start="approach", tau_list=None, dest_rule="recorded", return_path=False):
    """start = "approach": from the final approach to the curb (steps 1, Phase 4); "entry": from the recorded curb entry
    (time, position, backward velocity), already decided to go (step 2).
    Sensitivity options (PROTOCOL scoring amendment 2026-11-23; defaults = main model):
      tau_list: tau resampled from these values (training-fold estimates, no floor) from its own random stream, so the
                other draws of the run stay the same;
      dest_rule "entry": destination 2 m past the far curb, straight across from the lateral position at the start
                (no use of the recorded exit), instead of the recorded position 2 s after the exit."""
    cw = Z.Crosswalk.from_json(CWS[SIDE], ep["direction"])
    S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]
    obs = summarize_path(t, x, y, np.hypot(S[:, 3], S[:, 4]), cw)
    if not (np.isfinite(obs["t_in"]) and np.isfinite(obs["t_out"])):
        return None
    prog = ((np.c_[x, y] - cw.p0) @ cw.d - cw.near) * cw.sign
    # final approach = the run of samples behind the curb line that ends at the curb entry
    k_in = int(np.searchsorted(t, obs["t_in"])); past = np.where(prog[:k_in] > 0)[0]
    run0 = past[-1] + 1 if len(past) else 0
    j = int(np.searchsorted(t, obs["t_out"] + 2.0)); j = min(j, len(t) - 1)
    # one random stream per (crossing, seed): the same in every arm (common random numbers), different across crossings.
    # (Before 2026-11-24 this was default_rng(seed): every crossing shared the same three draw sets.)
    rng = np.random.default_rng(zlib.crc32(f"{ep['episode_id']}|{seed}".encode()))
    k0 = 0
    if start == "entry":
        p_in = (float(np.interp(obs["t_in"], t, x)), float(np.interp(obs["t_in"], t, y)))
        side_entry = bool(len(past)) or abs(cw.sl(p_in)[1]) > cw.half + 3.0
        if side_entry:
            return None
        t_start = obs["t_in"]; t_end = t_start + ENTRY_MAX_S
        ped = Z.new_ped(p_in, back_vel(t, x, y, t_start), (x[j], y[j]), prm, rng)
        _sensitivity(ped, cw, p_in, ep["episode_id"], seed, tau_list, dest_rule)
        ped.entered = True; ped.go = True; ped.tw = wait_before(t, np.hypot(S[:, 3], S[:, 4]), prog, obs["t_in"])
        k0 = int(round(prm.T_fp / prm.dt))                 # scene from T_fp earlier: leaders' footprints exist at the start
        i0 = k_in
    else:
        before = np.where((np.arange(len(t)) >= run0) & (t < obs["t_in"]) & (prog <= -5.0))[0]
        t_start = max(t[run0], obs["t_in"] - 30.0, t[before[-1]] if len(before) else t[run0])
        i0 = min(int(np.searchsorted(t, t_start)), k_in - 1); t_start = t[i0]
        side_entry = bool(len(past)) or abs(cw.sl((x[i0], y[i0]))[1]) > cw.half + 3.0
        ped = Z.new_ped((x[i0], y[i0]), (S[i0, 3], S[i0, 4]), (x[j], y[j]), prm, rng)
        _sensitivity(ped, cw, (x[i0], y[i0]), ep["episode_id"], seed, tau_list, dest_rule)
        t_end = obs["t_out"] + POST_S - 1          # not the end of the recorded track: a waiting pedestrian needs the time
    sc = Scene(ep, t_start - k0 * prm.dt, t_end, prm); sw = SigWin(ep["signal"], R)
    n = sc.n - k0
    out = np.full((n + 1, 4), np.nan); out[0] = (t_start, ped.p[0], ped.p[1], np.hypot(*ped.v)); state = []   # start included
    for k in range(n):
        tk = t_start + k * prm.dt
        green, t_red, _ = sw.at(tk)
        info = Z.step(ped, sc.env(k + k0, green, t_red, R, sw.stage(tk) if (prm.d4 or prm.d5 or prm.med_on or prm.arr_on) else None), cw, prm, rng, tk)
        out[k + 1] = (tk + prm.dt, ped.p[0], ped.p[1], np.hypot(*ped.v)); state.append(info["state"])
        if cw.progress(ped.p) > cw.far * cw.sign - cw.near * cw.sign + 1.0:
            out = out[:k + 2]; break
    sim = summarize_path(out[:, 0], out[:, 1], out[:, 2], out[:, 3], cw)
    if start == "entry":
        sim["t_in"] = obs["t_in"]                          # starts on the curb line
    common = (t >= out[0, 0]) & (t <= out[-1, 0])
    ex = np.interp(t[common], out[:, 0], out[:, 1]) - x[common]; ey = np.interp(t[common], out[:, 0], out[:, 2]) - y[common]
    ro = common & (t <= obs["t_out"])
    es = np.interp(t[ro], out[:, 0], out[:, 3]) - np.hypot(S[ro, 3], S[ro, 4])
    road = (t >= obs["t_in"]) & (t <= obs["t_out"])
    row = {"episode_id": ep["episode_id"], "seed": seed, "direction": ep["direction"], "t_start": t_start, "start": start,
           "speed_rmse": float(np.sqrt(np.mean(es ** 2))) if ro.any() else np.nan,
           "encounter": bool((~clear_mask(ep, t[road], x[road], y[road])).any()),
           "obs_t_in": obs["t_in"], "sim_t_in": sim["t_in"], "obs_label": stage_label(sw, obs["t_in"]),
           "sim_label": stage_label(sw, sim["t_in"]) if np.isfinite(sim["t_in"]) else "did not enter",
           "obs_t_far": obs["t_far"], "sim_t_far": sim["t_far"], "obs_two_stage": obs["median_stop"] >= 1.0,
           "sim_two_stage": sim["median_stop"] >= 1.0, "obs_cross_s": obs["t_out"] - obs["t_in"],
           "sim_cross_s": sim["t_out"] - sim["t_in"], "pos_rmse_m": float(np.sqrt(np.mean(ex ** 2 + ey ** 2))) if common.any() else np.nan,
           "obs_min_pet": min_pet(t, x, y, ep, obs["t_in"], obs["t_out"]),
           "obs_min_pet_phase3_window": min_pet(t, x, y, ep, ep["t_in"], ep["t_out"]),
           "sim_min_pet": min_pet(out[:, 0], out[:, 1], out[:, 2], ep, sim["t_in"], sim["t_out"]) if np.isfinite(sim["t_out"]) else np.nan,
           "sim_waited_s": state.count("wait") * prm.dt, "n_peds": len(ep["peds"]), "n_vehs": len(ep["vehs"]),
           "side_entry": side_entry, "start_prog_m": float(prog[i0])}
    for k_, o_ in (("obs", obs), ("sim", sim)):          # C4 scoring: first median stop >= 1 s (duration, restart stage)
        row[f"{k_}_med_stop_s"] = o_["med_restart_t"] - o_["med_stop_t0"]
        row[f"{k_}_restart_label"] = stage_label(sw, o_["med_restart_t"]) if np.isfinite(o_["med_restart_t"]) else None
    row.update(clearance_stats(sw, cw, obs, sim, (t, x, y, np.hypot(S[:, 3], S[:, 4])), (out[:, 0], out[:, 1], out[:, 2], out[:, 3])))
    row["sim_t_in_err"] = row["sim_t_in"] - row["obs_t_in"]; row["sim_t_far_err"] = row["sim_t_far"] - row["obs_t_far"]
    row["after_entry_err"] = (row["sim_t_far"] - row["sim_t_in"]) - (row["obs_t_far"] - row["obs_t_in"])   # added after the curb
    row["cross_err"] = row["sim_cross_s"] - row["obs_cross_s"]
    return (row, out) if return_path else row          # out: simulated path (t, x, y, speed), for diagnostics


_R = {}


def _init_run(prm, R, seeds, by_fold, fold_of_day, start="approach", tau_emp=None, dest_rule="recorded"):
    _R.update(prm=prm, R=R, seeds=seeds, by_fold=by_fold, fold_of_day=fold_of_day, start=start, tau_emp=tau_emp, dest_rule=dest_rule)


def params_for(eid):
    """parameters for an episode: the base set, or the set fitted on the other folds (day -> fold)"""
    if not _R.get("by_fold"):
        return _R["prm"], None
    from dataclasses import replace
    f = str(_R["fold_of_day"][eid[:10]])
    return replace(_R["prm"], **_R["by_fold"][f]), f


def run_file(args):
    path, eids = args
    ctx = pickle.load(open(path, "rb")); rows = []
    for ep in ctx["episodes"]:
        if ep["episode_id"] not in eids:
            continue
        prm, fold = params_for(ep["episode_id"])
        te = _R.get("tau_emp")
        tl = None if not te else (te["by_fold"][fold] if fold is not None else te["all_days"])
        for s in range(_R["seeds"]):
            r = simulate(ep, prm, s, _R["R"], _R.get("start", "approach"), tl, _R.get("dest_rule", "recorded"))
            if r:
                r["fold"] = fold; rows.append(r)
    return rows


def run(sample, seeds, tag, workers, prm=None, params_file=None, start="approach", tau_file=None, dest_rule="recorded"):
    import pandas as pd
    prm = prm or Z.Params(); R = red_duration_median(); key = code_key()
    tau_emp = json.load(open(tau_file)) if tau_file else None
    by_fold, fold_of_day = None, None
    if params_file:                       # {"by_fold": {fold: {param: value, ...}}}; non-parameter keys are ignored
        names = set(Z.Params.__dataclass_fields__); by_fold = {}
        for pf in ([params_file] if isinstance(params_file, str) else params_file):      # several files: merged in order
            for f, d in json.load(open(pf))["by_fold"].items():
                by_fold.setdefault(f, {}).update({k: v for k, v in d.items() if k in names})
        import folds as FO
        fold_of_day = FO.load()["fold_of_day"]
    files = sorted(f for f in os.listdir(CTX) if f.endswith(".pkl"))
    index = []
    for f in files:
        c = pickle.load(open(os.path.join(CTX, f), "rb"))
        if c.get("key") != key:
            raise RuntimeError(f"stale context {f}: rerun 'replay.py context'")
        index += [(f, e["episode_id"]) for e in c["episodes"]]
    ev = {(d, h) for d, h in [("2025-11-01", h) for h in range(11, 16)] + [("2025-11-07", 22), ("2025-11-22", 14), ("2025-11-04", 21),
                                                                             ("2025-11-14", 21), ("2025-11-16", 20)]}
    index = [(f, e) for f, e in index if f[:10] != "2025-12-19" and (f[:10], int(f[11:13])) not in ev]
    rng = np.random.default_rng(12345)
    pick = [index[i] for i in sorted(rng.choice(len(index), size=min(sample, len(index)), replace=False))] if sample else index
    byf = {}
    for f, e in pick:
        byf.setdefault(f, set()).add(e)
    out = os.path.join(HERE, "output", f"replay_{tag}_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    print(f"run {tag} (start: {start}): {len(pick)} north crossings x {seeds} seeds, R = {R:.1f} s -> {out}", flush=True)
    t0 = time.time(); rows = []
    with Pool(workers, initializer=_init_run, initargs=(prm, R, seeds, by_fold, fold_of_day, start, tau_emp, dest_rule)) as pool:
        for i, r in enumerate(pool.imap_unordered(run_file, [(os.path.join(CTX, f), e) for f, e in byf.items()]), 1):
            rows += r
            if i % 50 == 0 or i == len(byf):
                print(f"  {i}/{len(byf)} hours, {len(rows)} runs, {(time.time() - t0) / 60:.1f} min", flush=True)
    D = pd.DataFrame(rows); D.to_csv(os.path.join(out, "runs.csv"), index=False)
    D.attrs["sampled"] = len(pick)
    json.dump({"params": prm.__dict__, "by_fold": by_fold, "params_file": params_file, "start": start, "tau_empirical": tau_file, "dest_rule": dest_rule, "R": R, "seeds": seeds, "sample": len(pick),
               "code_key": key}, open(os.path.join(out, "config.json"), "w"), indent=1)
    report(D, out, tag)


def report(D, out, tag):
    import pandas as pd
    L = ["P green", "after X, before P", "after P, before X", "X green", "did not enter"]
    obs = D.drop_duplicates("episode_id")
    md = [f"# Replay: {tag} (north crosswalk, development data)", "",
          f"{obs.episode_id.nunique()} crossings, {D.seed.nunique()} seeds each ({len(D)} runs); {D.attrs.get('sampled', 0) - obs.episode_id.nunique()} "
          f"sampled crossings skipped (the stored track does not show both curb crossings). Side entries (came onto the crosswalk from the "
          f"roadway, not over the curb): {obs.side_entry.mean():.1%}. Simulated pedestrian vs the recorded one.", "",
          "| measure | recorded | simulated |", "|---|---|---|"]
    for lab in L:
        md.append(f"| entered on {lab} | {np.mean(obs.obs_label == lab):.1%} | {np.mean(D.sim_label == lab):.1%} |")
    md += [f"| two-stage (median stop >= 1 s) | {obs.obs_two_stage.mean():.1%} | {D.sim_two_stage.mean():.1%} |",
           f"| curb-to-curb time, median s | {obs.obs_cross_s.median():.1f} | {D.sim_cross_s.median():.1f} |",
           f"| crossings with min PET < 1.5 s (simulated: completed runs only) | {np.mean(obs.obs_min_pet < 1.5):.1%} | "
           f"{np.mean(D.sim_min_pet[D.sim_cross_s.notna()] < 1.5):.1%} |",
           f"| runs without a completed simulated crossing | | {int(D.sim_cross_s.isna().sum())} of {len(D)} |", "",
           "| error (simulated - recorded) | median | p10 | p90 | share within 2 s |", "|---|---|---|---|---|"]
    for c, nm in (("sim_t_in_err", "curb entry time s"), ("after_entry_err", "time from curb entry to the far lanes s (added after entry)"),
                  ("sim_t_far_err", "far-lane entry time s (both together)"), ("cross_err", "curb-to-curb time s")):
        v = D[c].dropna()
        md.append(f"| {nm} | {v.median():.1f} | {v.quantile(.1):.1f} | {v.quantile(.9):.1f} | {np.mean(v.abs() <= 2):.1%} |")
    v = D.pos_rmse_m.dropna()
    md.append(f"| position RMSE over the run m | {v.median():.2f} | {v.quantile(.1):.2f} | {v.quantile(.9):.2f} | |")
    md += ["", "Entry timing by the recorded signal at entry (median curb entry error s, share entering within 2 s):", "",
           "| recorded entry on | crossings | median error s | within 2 s | simulated entered on the same label |", "|---|---|---|---|---|"]
    for lab in L[:4]:
        m = D.obs_label == lab
        if m.sum():
            md.append(f"| {lab} | {D[m].episode_id.nunique()} | {D.sim_t_in_err[m].median():.1f} | {np.mean(D.sim_t_in_err[m].abs() <= 2):.1%} | "
                      f"{np.mean(D.sim_label[m] == lab):.1%} |")
    md += ["", "Time added after the curb entry, by what the recorded pedestrian did on the median:", "",
           "| recorded | crossings | median s | p10 | p90 | within 2 s |", "|---|---|---|---|---|---|"]
    for nm, m in (("stopped on the median (two-stage)", D.obs_two_stage), ("did not stop", ~D.obs_two_stage)):
        v = D.after_entry_err[m].dropna()
        if len(v):
            md.append(f"| {nm} | {D[m].episode_id.nunique()} | {v.median():.1f} | {v.quantile(.1):.1f} | {v.quantile(.9):.1f} | {np.mean(v.abs() <= 2):.1%} |")
    if "start" in D and (D.start == "entry").all():
        md += ["", "Step 2 (simulation from the recorded curb entry), by crossing type. Errors simulated - recorded; |e| = median absolute.", "",
               "| crossings | n | runs not reaching the far curb | curb-to-curb median s | abs median s | far-lane entry abs median s | position RMSE median m | speed RMSE median m/s |",
               "|---|---|---|---|---|---|---|---|"]
        for nm, m in (("one-stage, unobstructed", ~D.obs_two_stage & ~D.encounter), ("one-stage, encounter", ~D.obs_two_stage & D.encounter),
                      ("two-stage, unobstructed", D.obs_two_stage & ~D.encounter), ("two-stage, encounter", D.obs_two_stage & D.encounter)):
            d = D[m]
            if len(d):
                md.append(f"| {nm} | {d.episode_id.nunique()} | {int(d.cross_err.isna().sum())} of {len(d)} | {d.cross_err.median():.2f} | "
                          f"{d.cross_err.abs().median():.2f} | {d.sim_t_far_err.abs().median():.2f} | {d.pos_rmse_m.median():.2f} | {d.speed_rmse.median():.3f} |")
    # reconciliation of the recorded close passes with Phase 3 (same rule, same detection window)
    p3 = sorted(d for d in os.listdir(os.path.join(HERE, "output")) if d.startswith("phase3_2026-11-22_21-27"))
    if p3:
        P = pd.read_csv(os.path.join(HERE, "output", p3[-1], "crossings_phase3.csv"), usecols=["episode_id", "min_abs_gap"])
        J = obs.merge(P, on="episode_id", how="left", indicator=True)
        a_, b_ = J.min_abs_gap < 1.5, J.obs_min_pet_phase3_window < 1.5
        md += ["", f"Recorded close passes vs Phase 3 ({p3[-1]}, same rule and detection window): {int((J._merge == 'both').sum())} of "
               f"{len(J)} crossings matched by episode_id ({int(J.min_abs_gap.isna().sum())} have no vehicle pass at all); pass < 1.5 s: Phase 3 {int(a_.sum())}, replay {int(b_.sum())}, "
               f"disagree on {int((a_ != b_).sum())}. Replay curb-to-curb window (used above): {int((J.obs_min_pet < 1.5).sum())}."]
    md += ["", f"Context cache key {code_key()} (format version {CTX_VERSION})."]
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n"); print("\n".join(md))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["context", "run"])
    ap.add_argument("--days", type=int); ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--sample", type=int, default=500); ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--tag", default="zeng_published"); ap.add_argument("--params", nargs="+", help="JSON(s) with by_fold parameter sets, merged in order")
    ap.add_argument("--start", choices=["approach", "entry"], default="approach")
    ap.add_argument("--tau-empirical", help="sensitivity: JSON from tau_empirical.py; tau resampled from the training fold's estimates")
    ap.add_argument("--dest", choices=["recorded", "entry"], default="recorded", help="sensitivity: destination rule")
    a = ap.parse_args()
    if a.cmd == "context":
        build_context(a.days, a.workers)
    else:
        run(a.sample, a.seeds, a.tag, a.workers, params_file=a.params, start=a.start, tau_file=a.tau_empirical, dest_rule=a.dest)


if __name__ == "__main__":
    main()
