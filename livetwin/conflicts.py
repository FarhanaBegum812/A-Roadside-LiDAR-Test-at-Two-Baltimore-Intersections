"""Traffic conflict analysis (surrogate safety measures) on recorded testbed trajectories.

  py -3.12 tools/livetwin/conflicts.py                       all recordings + dataset sessions
  py -3.12 tools/livetwin/conflicts.py <file.csv> [...]      specific recordings

Measures (standard surrogate safety measures, computed on LiDAR tracks in metres):
  PET  pedestrian-vehicle  post-encroachment time: the smallest time gap between the pedestrian and a MOVING vehicle
                           occupying the same spot (pedestrian inside the vehicle's footprint + 0.5 m). < 3 s reported.
  TTC  pedestrian-vehicle  time to collision if both kept speed and direction (circles: vehicle half-width + 0.6 m).
  TTC  rear-end            follower closing on the vehicle ahead in the same lane (heading within 30 deg, lateral
                           offset < 1.8 m): bumper gap / closing speed. Counted only if the follower would have to
                           brake clearly harder than it already does: DRAC = closing^2 / (2 gap) >= 3.0 m/s2 and
                           >= 1.5 m/s2 more than its current deceleration (filters normal stops behind a queue).
  Tracking artifacts are removed: box jitter of stopped vehicles (vehicles must really travel > 1.5-2 m/s over the
  last second), id handovers (one track ends where another starts: the same road user under a new id), and rear-end
  pairs where the follower then drives past the leader (other lane / static mis-detection) or would have needed > 1 g.
  EXPERIMENTAL movement rule (MOVEMENT_RULE, frozen, a FLAG not a filter): in pedestrian/cyclist conflicts the vehicle
  should show steady forward progress around its own passage (3 of 5 half-second steps >= 0.4 m forward, no step back
  > 0.3 m, >= 3 m net, approach or departure window). Candidates failing it stay in conflicts.csv with the failure in
  `movement_check`; headline counts are given with and without the rule. It was designed on the recordings listed in
  MOVEMENT_RULE["designed_on"]; results on those recordings are in-sample diagnostics, not an evaluation.
  Both TTCs must stay under the threshold for at least 3 consecutive frames (0.3 s; a missed frame starts a new
  episode). Cyclists get their own TTC label. Severity is decided on unrounded values. Every conflict must lie on
  the roadway: inside a driving lane of the twin's road map or at most ROAD_TOL (1.5 m) beyond its edge. The tolerance
  covers pedestrians stepping off the curb into a crosswalk and the ~1 m offset between road map and LiDAR (the road
  map has no crosswalk objects here; crosswalks are painted on the mesh). Sidewalks and the frontage parking (> 3 m from
  a lane) stay excluded. The road map has no sidewalk lanes, so the buffer can also admit the first metre of sidewalk:
  each conflict is labelled "in lane" or "curb edge (buffer only)" so precision can be reported per group.
All measures are reported below 3 s. Severity: < 1.5 s serious, 1.5-3 s potential.

Output: tools/livetwin/analysis/<run>/ conflicts.csv (all candidates, with movement_check and data_role),
summary.json, report.md, excluded.csv, heatmap.png and events/*.png (heatmap and event plots: movement check passed)
"""
import csv
import glob
import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timezone

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from livetwin.sites import get_site, carla_to_geo, CLASS_NAMES  # noqa: E402
from livetwin.signals import PLAN, HEADING, IntersectionBox, movement_state  # noqa: E402
from livetwin.sources import load_csv  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PERSON = {"0", "10", "11", "14", "16"}                 # pedestrians (cyclists 12/13/17 kept separate)
CYCLIST = {"12", "13", "17"}
VEHICLE = {"1", "2", "3", "4", "5", "6", "7", "9", "15"}  # trailer (8) rides with its truck
PET_MAX, TTC_PED_MAX, TTC_REAR_MAX, PERSIST = 3.0, 3.0, 3.0, 3
DRAC_MIN, DRAC_EXCESS = 3.0, 1.5          # m/s2: required braking, and how much more than the current braking
XODR = "C:/CARLA/CarlaUE5/Unreal/CarlaUnreal/Content/Carla/Maps/Campus_All/OpenDrive/Campus_All.xodr"
AREA_R = 60.0                                          # metres around the intersection that are analysed
ROAD_TOL = 1.5                                         # m beyond a driving-lane edge still counted as roadway
GAP_S = 0.5                                            # a longer gap in a track splits it into separate segments


def utc(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def wrap(a):
    return (a + 180.0) % 360.0 - 180.0


class Road:
    """is a point on the roadway: inside a driving lane of the twin's road map, or at most ROAD_TOL beyond its edge?"""

    def __init__(self):
        import carla
        self.carla = carla; self.map = carla.Map("Campus_All", open(XODR, encoding="utf-8").read()); self.cache = {}

    def in_lane(self, x, y):
        """strictly inside a driving lane (no buffer)"""
        return self.map.get_waypoint(self.carla.Location(x, y, 0), project_to_road=False,
                                     lane_type=self.carla.LaneType.Driving) is not None

    def on(self, x, y):
        k = (round(x * 2), round(y * 2))
        if k not in self.cache:
            loc = self.carla.Location(x, y, 0); D = self.carla.LaneType.Driving
            if self.map.get_waypoint(loc, project_to_road=False, lane_type=D) is not None:
                self.cache[k] = True
            else:                                                               # outside: how far beyond the lane edge?
                w = self.map.get_waypoint(loc, project_to_road=True, lane_type=D)
                self.cache[k] = w is not None and (math.hypot(w.transform.location.x - x, w.transform.location.y - y)
                                                   - w.lane_width / 2) <= ROAD_TOL
        return self.cache[k]


class Track:
    __slots__ = ("id", "cls", "kind", "t", "x", "y", "vx", "vy", "sp", "hd", "l", "w", "acc", "net")


def build_tracks(frames, site):
    """per sensor id: smoothed positions, velocity over ~0.6 s, heading from motion (box heading when slow)"""
    raw = defaultdict(list); vx0, vy0 = site.view
    for fr in frames:
        for o in fr.objs:
            x, y = site.to_carla(o.cx, o.cy)
            if (x - vx0) ** 2 + (y - vy0) ** 2 < AREA_R ** 2:
                raw[o.id].append((fr.t, x, y, o.cls, o.l, o.w, site.yaw(o.cx, o.cy, o.rot)))
    tracks = []
    for oid, s in raw.items():
        if len(s) < 8:
            continue
        s.sort()
        t = np.array([r[0] for r in s]); x = np.array([r[1] for r in s]); y = np.array([r[2] for r in s])
        # smoothing and differences stay inside continuous segments: never blend positions across a gap in the track
        seg = np.concatenate([[0], np.cumsum(np.diff(t) > GAP_S)])
        lo = np.array([np.argmax(seg == g) for g in seg]); hi = np.array([len(seg) - 1 - np.argmax(seg[::-1] == g) for g in seg])
        k = np.ones(5) / 5.0                                                    # centred 5-sample (~0.5 s) smoothing
        xs = np.empty_like(x); ys = np.empty_like(y)
        for g in np.unique(seg):
            m = seg == g
            xs[m] = np.convolve(np.pad(x[m], 2, mode="edge"), k, "valid"); ys[m] = np.convolve(np.pad(y[m], 2, mode="edge"), k, "valid")
        i0 = np.maximum(np.arange(len(t)) - 3, lo); i1 = np.minimum(np.arange(len(t)) + 3, hi)
        dt = np.maximum(t[i1] - t[i0], 1e-3)
        vx = (xs[i1] - xs[i0]) / dt; vy = (ys[i1] - ys[i0]) / dt; sp = np.hypot(vx, vy)
        box = np.array([r[6] for r in s]); hd = np.degrees(np.arctan2(vy, vx))
        last = None
        for i in range(len(t)):                                                 # slow: box heading, kept continuous
            if sp[i] < 1.0:
                b = box[i]
                ref = last if last is not None else b
                hd[i] = b + 180.0 if abs(wrap(b - ref)) > 90 else b
            last = hd[i]
        classes = defaultdict(int)
        for r in s: classes[r[3]] += 1
        cls = max(classes, key=classes.get)
        tr = Track(); tr.id = oid; tr.cls = cls
        tr.kind = "ped" if cls in PERSON else "cyc" if cls in CYCLIST else "veh" if cls in VEHICLE else "other"
        tr.t, tr.x, tr.y, tr.vx, tr.vy, tr.sp, tr.hd = t, xs, ys, vx, vy, sp, hd
        tr.acc = (sp[i1] - sp[i0]) / dt                                          # longitudinal acceleration (m/s2)
        j = np.maximum(np.clip(np.searchsorted(t, t - 1.0), 0, len(t) - 1), lo); span = np.maximum(t - t[j], 1e-3)
        tr.net = np.where(t - t[j] > 0.6, np.hypot(xs - xs[j], ys - ys[j]) / span, 0.0)   # real movement (m/s)
        tr.l = float(np.median([r[4] for r in s])); tr.w = float(np.median([r[5] for r in s]))
        tracks.append(tr)
    return tracks


def phases_at(frames, ts):
    """signal phases of the frame nearest each time"""
    ft = np.array([f.t for f in frames]); ts = np.asarray(ts, dtype=float)
    hi = np.clip(np.searchsorted(ft, ts), 0, len(ft) - 1); lo = np.clip(hi - 1, 0, len(ft) - 1)
    idx = np.where(np.abs(ft[lo] - ts) <= np.abs(ft[hi] - ts), lo, hi)
    return [frames[i].phases for i in idx]


def approach_of(hd):
    return min(HEADING, key=lambda k: abs(wrap(hd - HEADING[k])))


# ------------------------------------------------------------------ PET pedestrian-vehicle
def pet_conflicts(tracks):
    peds = [t for t in tracks if t.kind in ("ped", "cyc")]; vehs = [t for t in tracks if t.kind == "veh" and t.net.max() > 2.0]
    out = []
    for p in peds:
        for v in vehs:
            if v.t[0] > p.t[-1] + PET_MAX or v.t[-1] < p.t[0] - PET_MAX:
                continue
            m = (v.sp > 1.5) & (v.net > 1.5)                                    # only where the vehicle really moves
            if not m.any():
                continue
            vt, vxp, vyp, vh = v.t[m], v.x[m], v.y[m], np.radians(v.hd[m])
            # pedestrian samples (rows) against vehicle samples (cols): pedestrian inside vehicle footprint + margin?
            dx = p.x[:, None] - vxp[None, :]; dy = p.y[:, None] - vyp[None, :]
            c, s = np.cos(vh)[None, :], np.sin(vh)[None, :]
            along = dx * c + dy * s; lat = -dx * s + dy * c
            inside = (np.abs(along) < v.l / 2 + 0.5) & (np.abs(lat) < v.w / 2 + 0.5)
            if not inside.any():
                continue
            gap = np.abs(p.t[:, None] - vt[None, :]); gap[~inside] = np.inf
            a, b = np.unravel_index(np.argmin(gap), gap.shape); pet = float(gap[a, b])
            if pet >= PET_MAX:                                                  # reported strictly below 3 s
                continue
            out.append({"type": "PET pedestrian-vehicle" if p.kind == "ped" else "PET cyclist-vehicle", "value_s": pet,
                        "t": float(min(p.t[a], vt[b])), "x": float(p.x[a]), "y": float(p.y[a]),
                        "first": "pedestrian" if p.t[a] < vt[b] else "vehicle", "t_veh": float(vt[b]),
                        "a_id": p.id, "a_class": p.cls, "a_speed_kmh": round(float(p.sp[a]) * 3.6, 1),
                        "b_id": v.id, "b_class": v.cls, "b_speed_kmh": round(float(v.sp[m][b]) * 3.6, 1),
                        "b_heading": float(v.hd[m][b])})
    return out


# ------------------------------------------------------------------ TTC (frame by frame)
def ttc_conflicts(tracks, frames):
    times = np.array(sorted({float(f.t) for f in frames}))
    # per frame: which track sample is present
    present = defaultdict(list)
    for ti, tr in enumerate(tracks):
        if tr.kind == "other":
            continue
        for si, t in enumerate(tr.t):
            present[float(t)].append((ti, si))
    active = {}; out = []
    step = 1.5 * float(np.median(np.diff(times))) if len(times) > 1 else 0.15   # just over one frame period

    def close(key):
        ev = active.pop(key)
        if ev["n"] >= PERSIST:
            out.append(ev["best"])

    for t in times:
        rows = present.get(float(t), [])
        if len(rows) < 2:
            continue
        idx = np.array(rows); T = [tracks[i] for i in idx[:, 0]]; S = idx[:, 1]
        X = np.array([tr.x[s] for tr, s in zip(T, S)]); Y = np.array([tr.y[s] for tr, s in zip(T, S)])
        VX = np.array([tr.vx[s] for tr, s in zip(T, S)]); VY = np.array([tr.vy[s] for tr, s in zip(T, S)])
        SP = np.hypot(VX, VY); HD = np.radians([tr.hd[s] for tr, s in zip(T, S)])
        NET = np.array([tr.net[s] for tr, s in zip(T, S)])
        L = np.array([tr.l for tr in T]); W = np.array([tr.w for tr in T])
        K = np.array([tr.kind for tr in T]); seen = set()
        veh = K == "veh"; ped = (K == "ped") | (K == "cyc")
        # rear-end: follower i, leader j
        vi = np.where(veh & (SP > 2.0) & (NET > 2.0))[0]; vj = np.where(veh)[0]
        if len(vi) and len(vj) > 1:
            dx = X[vj][None, :] - X[vi][:, None]; dy = Y[vj][None, :] - Y[vi][:, None]
            c, s = np.cos(HD[vi])[:, None], np.sin(HD[vi])[:, None]
            along = dx * c + dy * s; lat = np.abs(-dx * s + dy * c)
            same_dir = np.abs((np.degrees(HD[vj])[None, :] - np.degrees(HD[vi])[:, None] + 180) % 360 - 180) < 30
            gap = along - (L[vi][:, None] + L[vj][None, :]) / 2
            close_sp = SP[vi][:, None] - (VX[vj][None, :] * c + VY[vj][None, :] * s)
            with np.errstate(divide="ignore", invalid="ignore"):
                ttc = np.where((along > 0) & (lat < 1.8) & same_dir & (gap > 0.3) & (close_sp > 0.5), gap / close_sp, np.inf)
            ttc[vi[:, None] == vj[None, :]] = np.inf
            ACC = np.array([tr.acc[s_] for tr, s_ in zip(T, S)])
            for a, b in zip(*np.where(ttc < TTC_REAR_MAX)):
                i, j = vi[a], vj[b]
                if handover(T[i], T[j], t):
                    continue
                drac = float(close_sp[a, b]) ** 2 / (2 * float(gap[a, b])); braking = max(0.0, -float(ACC[i]))
                if drac < DRAC_MIN or drac - braking < DRAC_EXCESS:
                    continue                                                     # follower is already braking enough
                key = ("rear", T[i].id, T[j].id); seen.add(key)
                val = float(ttc[a, b])
                if key in active and t - active[key]["last"] > step: close(key)          # not consecutive: new episode
                ev = active.setdefault(key, {"n": 0, "best": None}); ev["n"] += 1; ev["last"] = t
                if ev["best"] is None or val < ev["best"]["value_s"]:
                    ev["best"] = {"type": "TTC rear-end", "value_s": val, "t": float(t), "x": float(X[i]), "y": float(Y[i]),
                                  "first": "", "a_id": T[i].id, "a_class": T[i].cls, "a_speed_kmh": round(float(SP[i]) * 3.6, 1),
                                  "b_id": T[j].id, "b_class": T[j].cls, "b_speed_kmh": round(float(SP[j]) * 3.6, 1),
                                  "b_heading": float(np.degrees(HD[i])), "gap_m": round(float(gap[a, b]), 1),
                                  "drac_ms2": round(drac, 1), "follower_braking_ms2": round(braking, 1)}
        # pedestrian-vehicle: constant-velocity circles
        pi_, vv = np.where(ped)[0], np.where(veh & (SP > 2.0) & (NET > 2.0))[0]
        if len(pi_) and len(vv):
            px = X[vv][None, :] - X[pi_][:, None]; py = Y[vv][None, :] - Y[pi_][:, None]
            ux = VX[vv][None, :] - VX[pi_][:, None]; uy = VY[vv][None, :] - VY[pi_][:, None]
            R = W[vv][None, :] / 2 + 0.6
            A = ux ** 2 + uy ** 2; B = 2 * (px * ux + py * uy); C = px ** 2 + py ** 2 - R ** 2
            disc = B ** 2 - 4 * A * C
            with np.errstate(divide="ignore", invalid="ignore"):
                tt = np.where((A > 1e-6) & (disc >= 0) & (B < 0), (-B - np.sqrt(np.maximum(disc, 0))) / (2 * A), np.inf)
            tt[(C <= 0)] = np.inf                                               # already overlapping: ID/footprint noise
            for a, b in zip(*np.where((tt > 0) & (tt < TTC_PED_MAX))):
                i, j = pi_[a], vv[b]
                if handover(T[i], T[j], t):
                    continue
                key = ("ped", T[i].id, T[j].id); seen.add(key)
                val = float(tt[a, b])
                if key in active and t - active[key]["last"] > step: close(key)
                ev = active.setdefault(key, {"n": 0, "best": None}); ev["n"] += 1; ev["last"] = t
                if ev["best"] is None or val < ev["best"]["value_s"]:
                    ev["best"] = {"type": "TTC cyclist-vehicle" if T[i].kind == "cyc" else "TTC pedestrian-vehicle", "value_s": val, "t": float(t), "x": float(X[i]), "y": float(Y[i]),
                                  "first": "", "a_id": T[i].id, "a_class": T[i].cls, "a_speed_kmh": round(float(SP[i]) * 3.6, 1),
                                  "b_id": T[j].id, "b_class": T[j].cls, "b_speed_kmh": round(float(SP[j]) * 3.6, 1),
                                  "b_heading": float(np.degrees(HD[j]))}
        for key in [k for k in active if k not in seen]:                     # missed this frame: episode over
            close(key)
    for key in list(active):
        close(key)
    return out


def handover(a, b, t):
    """the sensor's tracker gave one road user a new id: one track ends and the other starts around t.

    Only called for pairs present in the frame at time t, so a.t[0] <= t <= a.t[-1] (same for b). Therefore
    `a.t[-1] - t < 1.5` reads "a ends within 1.5 s AFTER the event" and `t - b.t[0] < 1.5` reads "b began within
    1.5 s BEFORE it": the a -> b handover pattern (and the reverse). Tracks younger than 1 s are skipped as unreliable.
    """
    return ((a.t[-1] - t < 1.5 and t - b.t[0] < 1.5) or (b.t[-1] - t < 1.5 and t - a.t[0] < 1.5)
            or t - a.t[0] < 1.0 or t - b.t[0] < 1.0)


def rear_end_check(c, byid):
    """None if the rear-end candidate is confirmed, else the exclusion reason.

    Confirmed: the follower stays behind the leader afterwards and the braking it needed is physically possible
    (<= 1 g). A follower that drives past the 'leader' was in another lane (or the leader is a static mis-detection).
    Too little shared follow-up (a track ends, or the recording does) means UNCONFIRMED, not false: those are excluded
    conservatively but counted separately, so recording boundaries and tracking losses stay visible as lost coverage."""
    if c.get("drac_ms2", 0) > 9.81:
        return "rear-end: required braking > 1 g (implausible)"
    f, l = byid.get(c["a_id"]), byid.get(c["b_id"])
    if f is None or l is None:
        return "rear-end: unconfirmed (track missing)"
    t2 = min(c["t"] + 2.0, f.t[-1], l.t[-1])                                # both observed at the same time
    if t2 - c["t"] < 0.8:
        return "rear-end: unconfirmed (insufficient follow-up)"
    kf = int(np.argmin(np.abs(f.t - t2))); kl = int(np.argmin(np.abs(l.t - t2)))
    k0 = int(np.argmin(np.abs(f.t - c["t"])))
    h = math.radians(f.hd[k0]); ux, uy = math.cos(h), math.sin(h)
    along = (l.x[kl] - f.x[kf]) * ux + (l.y[kl] - f.y[kf]) * uy                # leader still ahead of the follower?
    return None if along > 0 else "rear-end: follower drove past the leader (other lane / static object)"


APPROACH_S, STEP_S, STEP_M, STEPS_NEEDED, APPROACH_M, BACK_M = 2.0, 0.5, 0.4, 3, 3.0, 0.3
MOVEMENT_RULE = {
    "version": "movement-v1", "frozen": "2026-11-06", "status": "experimental: flag only, candidates are kept",
    "params": {"approach_s": APPROACH_S, "step_s": STEP_S, "step_m": STEP_M, "steps_needed": STEPS_NEEDED,
               "net_m": APPROACH_M, "back_m": BACK_M},
    # recordings whose events or tracks were looked at while the rule was designed (three user-flagged clips, the
    # displacement audit, the back-step noise audit): results on them are in-sample
    "designed_on": ["dataset/2026-11-05_10-51", "recordings/"],
}
MOVEMENT_FAILS = ("net movement < 3 m", "< 3 forward steps", "backward step > 0.3 m", "track too short")


def data_role(source):
    src = source.replace("\\", "/")
    return "in-sample (rule designed on it)" if any(src.startswith(d) for d in MOVEMENT_RULE["designed_on"]) else "hold-out"


def movement_check(c, byid):
    """'pass' if the vehicle in a pedestrian/cyclist conflict shows steady forward progress around its own moment,
    else the failed test (one of MOVEMENT_FAILS). EXPERIMENTAL and frozen as MOVEMENT_RULE: the result is a flag.

    Motivation: parked or queued vehicles whose box jitters, or jumps several metres once, can look 'moving' at the
    conflict moment. Failing does NOT establish that the vehicle was parked or queued (a yielding or slowly turning
    vehicle can fail too); that is what the video review of failing candidates measures.
    Windows around the vehicle's own moment (PET: when the VEHICLE occupies the spot; TTC: the conflict moment):
      approach   2 s before to 0.5 s after      departure  0.5 s before to 2 s after
    In half-second steps along the window's direction of travel: >= 3 of 5 steps >= 0.4 m forward, no step of the
    approach (departure) itself back by more than 0.3 m (the 0.5 s overhang is not tested), and >= 3 m net."""
    v = byid.get(c["b_id"])
    if v is None:
        return "track too short"
    t0 = c.get("t_veh", c["t"]); seen = []
    for lo, hi, side in ((t0 - APPROACH_S, t0 + STEP_S, slice(0, -1)), (t0 - STEP_S, t0 + APPROACH_S, slice(1, None))):
        marks = np.arange(lo, hi + 1e-6, STEP_S)
        if v.t[0] > marks[0] + STEP_S or v.t[-1] < marks[-1] - STEP_S:
            continue
        ks = [int(np.argmin(np.abs(v.t - m))) for m in marks]
        ex, ey = v.x[ks[-1]] - v.x[ks[0]], v.y[ks[-1]] - v.y[ks[0]]; net = math.hypot(ex, ey)
        if net < 1e-6:
            seen.append((0.0, 0, 0.0)); continue
        ex, ey = ex / net, ey / net
        fwd = [(v.x[b] - v.x[a]) * ex + (v.y[b] - v.y[a]) * ey for a, b in zip(ks, ks[1:])]
        nfwd, back = sum(f >= STEP_M for f in fwd), -min(fwd[side])
        if net >= APPROACH_M and nfwd >= STEPS_NEEDED and back < BACK_M:
            return "pass"
        seen.append((net, nfwd, back))
    if not seen:
        return "track too short"
    net, nfwd, back = max(seen, key=lambda w: (w[0] >= APPROACH_M, w[1]))      # the window that came closest
    return "net movement < 3 m" if net < APPROACH_M else "< 3 forward steps" if nfwd < STEPS_NEEDED else "backward step > 0.3 m"


KEEP = ("pass", "n/a (rear-end)")


def severity(c):
    v = c["value_s"]
    return "serious" if v < 1.5 else "potential"                         # every measure is reported below 3 s


# ------------------------------------------------------------------ outputs
def heatmap(conflicts, site, path):
    from PIL import Image, ImageDraw
    bg = os.path.join(HERE, "_check", "empty_top.png")
    img = Image.open(bg).convert("RGB") if os.path.exists(bg) else Image.new("RGB", (1600, 1000), (235, 238, 242))
    W, H = img.size; vx, vy = site.view; f = (W / 2) / math.tan(math.radians(40)); h = 75.0
    px = lambda x, y: (W / 2 + (x - vx) * f / h, H / 2 + (y - vy) * f / h)
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); d = ImageDraw.Draw(ov)
    col = {"serious": (217, 40, 48, 230), "potential": (240, 150, 30, 210)}
    for c in sorted(conflicts, key=lambda c: -c["value_s"]):
        u, v = px(c["x"], c["y"]); r = 9 if c["severity"] == "serious" else 7
        shape = d.ellipse if c["type"].startswith("PET") or "pedestrian" in c["type"] else d.rectangle
        shape([u - r, v - r, u + r, v + r], fill=col[c["severity"]], outline=(255, 255, 255, 255))
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB"); d = ImageDraw.Draw(img)
    d.rectangle([10, 10, 470, 92], fill=(255, 255, 255)); y0 = 16
    for txt, cc in (("serious (< 1.5 s)", col["serious"]), ("potential (1.5-3 s)", col["potential"])):
        d.ellipse([18, y0, 32, y0 + 14], fill=cc[:3]); d.text((40, y0), txt, fill=(20, 20, 20)); y0 += 22
    d.text((250, 16), "circle = pedestrian/cyclist conflict", fill=(20, 20, 20)); d.text((250, 38), "square = rear-end", fill=(20, 20, 20))
    img.save(path)


def event_plot(c, tracks_by_id, path):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(5.2, 5.2), dpi=110)
    for key, colr, label in (("a_id", "#d9282f", "a"), ("b_id", "#1f4e9c", "b")):
        tr = tracks_by_id.get(c[key])
        if tr is None:
            continue
        m = np.abs(tr.t - c["t"]) < 6.0
        ax.plot(tr.x[m], -tr.y[m], "-", color=colr, lw=2, label=f"{CLASS_NAMES.get(tr.cls, tr.cls)} {c[key]}")
        k = int(np.argmin(np.abs(tr.t - c["t"]))); ax.plot(tr.x[k], -tr.y[k], "o", color=colr, ms=8)
        ax.annotate("", xy=(tr.x[m][-1], -tr.y[m][-1]), xytext=(tr.x[m][-2], -tr.y[m][-2]),
                    arrowprops=dict(arrowstyle="->", color=colr, lw=2)) if m.sum() > 2 else None
    ax.plot(c["x"], -c["y"], "x", color="k", ms=12, mew=2)
    ax.set_aspect("equal"); ax.grid(alpha=0.3); ax.set_xlabel("east (m)"); ax.set_ylabel("north (m)")
    ax.set_title(f"{c['type']}  {c['value_s']:.2f} s\n{c['time_utc'][:19]} UTC  ({c['severity']})", fontsize=9)
    ax.legend(fontsize=8, loc="best"); fig.tight_layout(); fig.savefig(path); plt.close(fig)


def main():
    site = get_site("hillen-coldspring")
    files = sys.argv[1:] or (sorted(glob.glob(os.path.join(HERE, "recordings", "*.csv"))) +
                             sorted(glob.glob(os.path.join(HERE, "dataset", "*", "lidar.csv"))))
    run = os.path.join(HERE, "analysis", datetime.now().strftime("conflicts_%Y-%m-%d_%H-%M")); os.makedirs(os.path.join(run, "events"), exist_ok=True)
    plan = PLAN[site.key]; allc = []; hours = 0.0; volumes = defaultdict(int); per_file = []; road = Road(); excluded = []
    for f in files:
        try:
            frames = load_csv(f)
        except Exception as e:
            print(f"skip {os.path.basename(f)}: {e}"); continue
        if len(frames) < 50:
            continue
        gaps = np.diff([fr.t for fr in frames]); dur = frames[-1].t - frames[0].t
        if np.median(gaps) > 0.5:
            print(f"skip {os.path.basename(f)}: sparse ({np.median(gaps):.1f} s per frame)"); continue
        tracks = build_tracks(frames, site); byid = {t.id: t for t in tracks}
        for t in tracks:
            if t.kind == "veh" and t.sp.max() > 2.0: volumes["vehicles"] += 1
            if t.kind == "ped" and t.t[-1] - t.t[0] > 3: volumes["pedestrians"] += 1
            if t.kind == "cyc" and t.t[-1] - t.t[0] > 3: volumes["cyclists"] += 1
        cs = []
        for c in pet_conflicts(tracks) + ttc_conflicts(tracks, frames):                 # keep every exclusion + reason
            why = None if road.on(c["x"], c["y"]) else f"off roadway (> {ROAD_TOL} m beyond a lane edge)"
            if why is None and c["type"] == "TTC rear-end":
                why = rear_end_check(c, byid); c["movement_check"] = "n/a (rear-end)"
            elif why is None:
                c["movement_check"] = movement_check(c, byid)                    # flag only (experimental)
            if why is None:
                cs.append(c)
            else:
                excluded.append({"time_utc": utc(c["t"]), "type": c["type"], "value_s": round(c["value_s"], 3), "reason": why,
                                 "a_id": c["a_id"], "b_id": c["b_id"], "x": round(c["x"], 2), "y": round(c["y"], 2),
                                 "source": os.path.relpath(f, HERE)})
        ph = phases_at(frames, np.array([c["t"] for c in cs])) if cs else []
        for c, p in zip(cs, ph):
            c["time_utc"] = utc(c["t"]); c["severity"] = severity(c); c["source"] = os.path.relpath(f, HERE)
            c["data_role"] = data_role(c["source"])
            c["roadway"] = "in lane" if road.in_lane(c["x"], c["y"]) else "curb edge (buffer only)"
            c["value_s"] = round(c["value_s"], 3)                               # after severity was decided
            c.pop("b_heading", None); vt = byid.get(c["a_id"] if c["type"] == "TTC rear-end" else c["b_id"])
            k = int(np.argmin(np.abs(vt.t - (c["t"] - 3.0)))) if vt is not None else None
            ap = approach_of(float(vt.hd[k])) if vt is not None else "?"; c["vehicle_approach"] = ap
            st = movement_state(plan, p, ap) if p else {}
            c["vehicle_through_signal"] = {"G": "green", "Y": "yellow", "R": "red"}.get(st.get("through"), "unknown")
            lat, lon = carla_to_geo(c["x"], c["y"]); c["lat"], c["lon"] = round(lat, 7), round(lon, 7)
            c["x"], c["y"] = round(c["x"], 2), round(c["y"], 2)
            c["_tracks"] = byid
        allc += cs; hours += dur / 3600
        npass = sum(1 for c in cs if c["movement_check"] in KEEP)
        per_file.append((os.path.basename(os.path.dirname(f)) if f.endswith("lidar.csv") else os.path.basename(f), round(dur / 60, 1), npass, len(cs)))
        print(f"{per_file[-1][0]}: {dur / 60:5.1f} min, {len(tracks)} tracks, {npass} conflicts ({len(cs)} without the movement rule)")

    allc.sort(key=lambda c: (c["severity"] != "serious", c["value_s"]))
    kept = [c for c in allc if c["movement_check"] in KEEP]                   # with the (experimental) movement rule
    cols = ["time_utc", "type", "value_s", "severity", "roadway", "movement_check", "data_role", "first", "a_class", "a_id", "a_speed_kmh", "b_class", "b_id", "b_speed_kmh",
            "vehicle_approach", "vehicle_through_signal", "gap_m", "drac_ms2", "follower_braking_ms2", "x", "y", "lat", "lon", "source"]
    with open(os.path.join(run, "conflicts.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore"); w.writeheader()
        for c in allc: w.writerow({k: (CLASS_NAMES.get(c[k], c[k]) if k in ("a_class", "b_class") else c.get(k, "")) for k in cols})
    n_events = 0
    for c in kept:
        if c["severity"] == "serious" and n_events < 40:
            n_events += 1; event_plot(c, c["_tracks"], os.path.join(run, "events", f"{n_events:02d}_{c['type'].split()[0]}_{c['value_s']:.2f}s.png"))
    for c in allc: c.pop("_tracks", None)
    heatmap(kept, site, os.path.join(run, "heatmap.png"))

    by = defaultdict(lambda: defaultdict(int)); grp = defaultdict(lambda: defaultdict(int))
    by_all = defaultdict(lambda: defaultdict(int)); mv = defaultdict(lambda: defaultdict(int))
    for c in kept: by[c["type"]][c["severity"]] += 1; grp[c["type"]][c["roadway"]] += 1
    for c in allc: by_all[c["type"]][c["severity"]] += 1; mv[c["movement_check"]][c["severity"]] += 1
    n_pass = sum(c["movement_check"] == "pass" for c in allc); n_na = sum(c["movement_check"].startswith("n/a") for c in allc)
    n_fail = len(allc) - n_pass - n_na
    counts = {"eligible_candidates": len(allc), "movement_check_passed": n_pass, "rear_end_not_tested": n_na,
              "movement_check_failed": n_fail, "reported_with_rule": len(kept),
              "note": "eligible = after the roadway, rear-end plausibility and tracking filters; all eligible candidates are "
                      "in conflicts.csv. 'conflicts' = movement check passed + rear-end (not tested by the check); "
                      "'conflicts_without_movement_rule' = all eligible candidates."}
    summary = {"hours_analysed": round(hours, 2), "volumes": dict(volumes), "counts": counts,
               "conflicts": {k: dict(v) for k, v in by.items()},
               "conflicts_without_movement_rule": {k: dict(v) for k, v in by_all.items()},
               "movement_check": {k: dict(v) for k, v in sorted(mv.items())}, "movement_rule": MOVEMENT_RULE,
               "data_role": dict(sorted({(c["source"], c["data_role"]) for c in allc})),
               "by_roadway_group": {k: dict(v) for k, v in grp.items()},
               "excluded_by_reason": dict(sorted(((r, sum(1 for e in excluded if e["reason"] == r)) for r in {e["reason"] for e in excluded}),
                                                 key=lambda kv: -kv[1])),
               "per_hour": {k: round(sum(v.values()) / hours, 1) for k, v in by.items()} if hours else {},
               "serious_per_hour": round(sum(v.get("serious", 0) for v in by.values()) / hours, 2) if hours else 0,
               "files": per_file, "thresholds_s": {"PET": PET_MAX, "TTC_ped": TTC_PED_MAX, "TTC_rear": TTC_REAR_MAX, "persist_frames": PERSIST}}
    with open(os.path.join(run, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    ecols = ["time_utc", "type", "value_s", "reason", "a_id", "b_id", "x", "y", "source"]
    with open(os.path.join(run, "excluded.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=ecols); w.writeheader(); w.writerows(excluded)
    with open(os.path.join(run, "report.md"), "w") as fh:
        fh.write(f"# Conflict analysis - Hillen Rd & Cold Spring Ln\n\n{hours:.2f} h of LiDAR trajectories; "
                 f"{volumes['vehicles']} moving-vehicle tracks, {volumes['pedestrians']} pedestrian tracks, {volumes['cyclists']} cyclist tracks (track counts overstate volumes: the sensor's tracker splits some road users into several ids).\n\n")
        fh.write(f"{len(allc)} eligible candidates (all in conflicts.csv): {n_pass} pass the experimental movement check, "
                 f"{n_fail} fail it, {n_na} rear-end candidates are not tested by it. Counts below: with the rule (passed + "
                 f"rear-end; {MOVEMENT_RULE['version']}, frozen {MOVEMENT_RULE['frozen']}) and, in brackets, without it (all "
                 "eligible). The rule is not validated.\n\n")
        fh.write("| Measure | serious (<1.5 s) | potential (1.5-3 s) | per hour |\n|---|---|---|---|\n")
        for k, v in by_all.items():
            w_ = by.get(k, {})
            fh.write(f"| {k} | {w_.get('serious', 0)} ({v.get('serious', 0)}) | {w_.get('potential', 0)} ({v.get('potential', 0)}) | "
                     f"{sum(w_.values()) / hours:.1f} ({sum(v.values()) / hours:.1f}) |\n")
        fh.write("\n## Movement check (experimental flag)\n\n| result | serious | potential |\n|---|---|---|\n")
        for k, v in summary["movement_check"].items():
            fh.write(f"| {k} | {v.get('serious', 0)} | {v.get('potential', 0)} |\n")
        roles = sorted(set(summary["data_role"].values()))
        fh.write(f"\nData role: {', '.join(roles)}. In-sample recordings were used to design the movement rule.\n")
        fh.write("\n## Candidates excluded by the filters (see excluded.csv)\n\n| reason | count |\n|---|---|\n")
        for r, n in summary["excluded_by_reason"].items():
            fh.write(f"| {r} | {n} |\n")
        fh.write("\n## Most severe events\n\n| time (UTC) | type | value | who | vehicle approach / signal |\n|---|---|---|---|---|\n")
        for c in kept[:25]:
            fh.write(f"| {c['time_utc'][:19]} | {c['type']} | {c['value_s']:.2f} s | {CLASS_NAMES.get(c['a_class'], c['a_class'])} "
                     f"{c['a_speed_kmh']:.0f} km/h vs {CLASS_NAMES.get(c['b_class'], c['b_class'])} {c['b_speed_kmh']:.0f} km/h | "
                     f"{c['vehicle_approach']} / {c['vehicle_through_signal']} |\n")
    print(f"\n{hours:.2f} h analysed -> {len(allc)} eligible candidates: {n_pass} pass the movement check, {n_fail} fail, "
          f"{n_na} rear-end not tested -> {len(kept)} reported with the rule: " + json.dumps(summary["conflicts"]))
    print("movement check:", json.dumps(summary["movement_check"]))
    print("output:", run)


if __name__ == "__main__":
    main()
