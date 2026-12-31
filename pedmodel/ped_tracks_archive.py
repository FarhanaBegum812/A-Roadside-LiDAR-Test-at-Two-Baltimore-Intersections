"""Crossing episodes with trajectories, vehicle passes and the signal timeline from the Nov-Dec 2025 archive
(DEVELOPMENT data): Phase 3 input and later the replay harness.

  py -3.12 tools/pedmodel/ped_tracks_archive.py                     both development months
  py -3.12 tools/pedmodel/ped_tracks_archive.py --month 2025-11 --days 1 --workers 8      quick test

Same hourly windows, calibration, crosswalks, person joining and crossing rule as ped_crossings_archive.py (its
functions and those of ped_crossings.py are imported unchanged), so the episodes are the complete crossings of
crossings.csv. Each episode carries everything Phase 3 needs, so nothing is matched on timestamps any more.

Per hour (cache _cache_archive/trk/<YYYY-MM-DD_HH>.pkl):
  signal  - change points of the vehicle signal in the core hour: t, green set, yellow set
  cross   - every COMPLETE crossing:
    episode_id  <hour>|<crosswalk>|<sensor ids of the person, joined>|<index of the entry sample>: unique, stable
    the crossings_of() fields (t_in, t_out, direction, duration_s, speeds, wait_s, median_stop_s, ...)
    t_in / t_out = DETECTION times of the crossing rule: within CURB_TOL (2 m) of the curb, i.e. about 1.9 m onto
    the roadway / 1.9 m before the far curb.
    t_curb_in / t_curb_out = when the person physically crosses the near / far curb line (interpolated from the
    track; NaN when the track does not reach beyond the curb within 30 s without a gap > 1 s).
    traj: t, x, y, sp, s (along the centreline), lat, from 15 s before entry to 5 s after exit
    passes: every moving vehicle whose footprint (+0.5 m, as PET in ped_crossings.py) covered a point of the
      person's path within 10 s: vehicle id, class, t_veh, t_ped, s of the point, vehicle speed, approach, movement
      (through / left / right / unknown from the turn between its first and last moving headings), turn angle.
      t_ped - t_veh > 0 = the vehicle passed first.
"""
import argparse
import json
import math
import os
import pickle
import sys
import time
from datetime import timedelta
from multiprocessing import Pool
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import ped_crossings as PC  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
from livetwin.conflicts import approach_of, build_tracks, wrap  # noqa: E402

TRK = os.path.join(HERE, "_cache_archive", "trk"); os.makedirs(TRK, exist_ok=True)
PRE, POST, PASS_T, CURB_LOOK = 15.0, 5.0, 10.0, 30.0
TZ = ZoneInfo("America/New_York")
FIELDS = ("crosswalk", "status", "direction", "t_in", "t_out", "duration_s", "speed_median_ms", "speed_p90_ms", "wait_s",
          "observed_before_entry_s", "median_stop_s")


def code_key():
    import hashlib
    h = hashlib.sha1(PCA.code_key().encode()); h.update(open(os.path.abspath(__file__), "rb").read())
    return h.hexdigest()[:12]


_G = {}


def _init(key):
    _G["key"] = key; _G["site"] = A.archive_site()
    _G["cws"] = json.load(open(PCA.CW_FILE))["crosswalks"]


def signal_changes(frames, e0, e1):
    out, last = [], None
    for fr in frames:
        if not e0 <= fr.t < e1 or fr.phases is None:
            continue
        g = "-".join(sorted((k for k, v in fr.phases.items() if v == "G"), key=int)) or "none"
        y = "-".join(sorted((k for k, v in fr.phases.items() if v == "Y"), key=int)) or "none"
        if (g, y) != last:
            out.append((round(fr.t, 2), g, y)); last = (g, y)
    return out


def movement(v):
    """approach, movement and turn angle of a vehicle track from its first and last moving headings"""
    m = np.where(v.sp > 2.0)[0]
    if len(m) < 10:
        return None, "unknown", None
    path = float(np.hypot(np.diff(v.x[m]), np.diff(v.y[m])).sum())
    h = np.radians(v.hd[m]); k = min(8, len(m) // 3)
    h0 = math.degrees(math.atan2(np.sin(h[:k]).mean(), np.cos(h[:k]).mean()))
    h1 = math.degrees(math.atan2(np.sin(h[-k:]).mean(), np.cos(h[-k:]).mean()))
    d = wrap(h1 - h0)                                   # CARLA yaw, y points south: + = clockwise = right turn
    if path < 20.0:
        mv = "unknown"
    elif abs(d) < 30:
        mv = "through"
    elif 45 < d < 135:
        mv = "right"
    elif -135 < d < -45:
        mv = "left"
    else:
        mv = "unknown"
    return approach_of(h0), mv, round(float(d), 1)


def passes(pe, k, vehs, t0, t1, mov):
    px, py, pt = pe.x[k], pe.y[k], pe.t[k]
    out = []
    for v in vehs:
        if v.t[0] > t1 + PASS_T or v.t[-1] < t0 - PASS_T:
            continue
        m = (v.sp > 1.5) & (v.net > 1.5)
        if not m.any():
            continue
        vt, vx, vy, vh, vs = v.t[m], v.x[m], v.y[m], np.radians(v.hd[m]), v.sp[m]
        dx = px[:, None] - vx[None, :]; dy = py[:, None] - vy[None, :]
        cc, ss = np.cos(vh)[None, :], np.sin(vh)[None, :]
        inside = (np.abs(dx * cc + dy * ss) < v.l / 2 + 0.5) & (np.abs(-dx * ss + dy * cc) < v.w / 2 + 0.5)
        if not inside.any():
            continue
        gap = np.abs(pt[:, None] - vt[None, :]); gap[~inside] = np.inf
        i, j = np.unravel_index(int(np.argmin(gap)), gap.shape)
        if gap[i, j] < PASS_T:
            if v.id not in mov:
                mov[v.id] = movement(v)
            ap, mv, d = mov[v.id]
            out.append((str(v.id), str(v.cls), float(vt[j]), float(pt[i]), int(i), float(vs[j]), ap, mv, d))
    return out


def curb_time(t, s, i0, line, step, outside):
    """time the person crosses the curb line `line`, searching from sample i0 in direction step (-1 back, +1 ahead)
    until a sample on the outside of the line; NaN on a track gap > 1 s, beyond CURB_LOOK, or the track end"""
    j = i0
    while 0 <= j + step < len(t):
        n = j + step
        if abs(t[n] - t[j]) > 1.0 or abs(t[n] - t[i0]) > CURB_LOOK:
            return float("nan")
        if outside(s[n]):
            a, b = (n, j) if step < 0 else (j, n)              # a = earlier sample, b = later sample
            if s[b] == s[a]:
                return float(t[n])
            f = (line - s[a]) / (s[b] - s[a])
            return float(t[a] + np.clip(f, 0, 1) * (t[b] - t[a]))
        j = n
    return float("nan")


def run_hour(job):
    name, files, core = job
    path = os.path.join(TRK, name + ".pkl")
    if os.path.exists(path):
        try:
            r = pickle.load(open(path, "rb"))
            if r.get("key") == _G["key"]:
                return {"hour": name, "n": len(r["cross"]), "cached": True}
        except Exception:
            pass
    t_start = time.time()
    site, cws = _G["site"], _G["cws"]
    frames = A.load_frames(files)
    c0 = A.file_start_local(core[0]); c1 = A.file_start_local(core[-1]) + timedelta(minutes=5)
    e0, e1 = c0.replace(tzinfo=TZ).timestamp(), c1.replace(tzinfo=TZ).timestamp()
    ft = np.array([fr.t for fr in frames]) if frames else np.zeros(0)
    inc = (ft >= e0) & (ft < e1)
    res = {"key": _G["key"], "hour": name, "signal": signal_changes(frames, e0, e1), "cross": []}
    if inc.sum() >= 50 and np.median(np.diff(ft[inc])) <= 0.5:
        tracks = build_tracks(frames, site)
        vehs = [t for t in tracks if t.kind == "veh"]
        persons, _ = PC.join_peds(tracks)
        mov = {}
        for pe in persons:
            for cname, cw in cws.items():
                p0, p1 = np.array(cw["centreline"][0]), np.array(cw["centreline"][1])
                d = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-d[1], d[0]])
                Qa = np.c_[pe.x, pe.y] - p0; s_all, lat_all = Qa @ d, Qa @ n
                a, b = cw["roadway_s"]
                for c in PC.crossings_of(pe, cw, cname):
                    if c["status"] != "complete" or not e0 <= c["t_in"] < e1:
                        continue
                    k = c["idx"]; fwd = c["direction"] == "p0->p1"
                    near, far = (a, b) if fwd else (b, a)
                    t_ci = curb_time(pe.t, s_all, k[0], near, -1, (lambda v: v <= near) if fwd else (lambda v: v >= near))
                    t_co = curb_time(pe.t, s_all, k[-1], far, +1, (lambda v: v >= far) if fwd else (lambda v: v <= far))
                    w = (pe.t >= c["t_in"] - PRE) & (pe.t <= c["t_out"] + POST)
                    traj = np.c_[pe.t[w], pe.x[w], pe.y[w], pe.sp[w], s_all[w], lat_all[w]].astype(np.float64)
                    ps = passes(pe, k, vehs, c["t_in"], c["t_out"], mov)
                    ps = [(vid, cls, tv, tp, float(s_all[k][i]), vs, ap, mv, dd) for vid, cls, tv, tp, i, vs, ap, mv, dd in ps]
                    ep = {f: c[f] for f in FIELDS}
                    ep.update({"episode_id": f"{name}|{cname}|{'+'.join(map(str, pe.ids))}|{int(k[0])}",
                               "t_curb_in": t_ci, "t_curb_out": t_co, "fragments": len(pe.parts),
                               "ambiguous_join": pe.ambiguous, "traj": traj, "passes": ps})
                    res["cross"].append(ep)
    res["seconds"] = round(time.time() - t_start, 1)
    pickle.dump(res, open(path, "wb"), protocol=pickle.HIGHEST_PROTOCOL)
    return {"hour": name, "n": len(res["cross"]), "cached": False}


def load_all(months=A.DEV_MONTHS):
    """(signal change points sorted over all hours, list of episodes) from the cache; refuses stale cache files"""
    key = code_key(); sig, cross = [], []
    for f in sorted(os.listdir(TRK)):
        if f.endswith(".pkl") and f[:7] in months:
            r = pickle.load(open(os.path.join(TRK, f), "rb"))
            if r.get("key") != key:
                raise RuntimeError(f"stale trajectory cache {f}: rerun ped_tracks_archive.py")
            sig += r["signal"]; cross += r["cross"]
    sig.sort(key=lambda s: s[0])
    return sig, cross


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", choices=A.DEV_MONTHS); ap.add_argument("--days", type=int)
    ap.add_argument("--workers", type=int, default=18)
    a = ap.parse_args()
    months = [a.month] if a.month else list(A.DEV_MONTHS)
    J = PCA.jobs(months, a.days); key = code_key()
    print(f"{len(J)} hours, key {key}, {a.workers} workers -> {TRK}", flush=True)
    t0 = time.time(); tot = 0
    with Pool(a.workers, initializer=_init, initargs=(key,)) as pool:
        for n, r in enumerate(pool.imap_unordered(run_hour, J), 1):
            tot += r["n"]
            if n % 50 == 0 or n == len(J):
                el = time.time() - t0
                print(f"  {n}/{len(J)} hours, {tot} complete crossings, {el / 60:.1f} min, "
                      f"~{el / n * (len(J) - n) / 60:.0f} min left", flush=True)


if __name__ == "__main__":
    main()
