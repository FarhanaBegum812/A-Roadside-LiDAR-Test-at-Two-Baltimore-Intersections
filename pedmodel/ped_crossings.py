"""Pedestrian crossing episodes from the recorded LiDAR tracks (Step 1 of the pedestrian-model plan, PROTOCOL.md).

  py -3.12 tools/pedmodel/ped_crossings.py              all DEVELOPMENT recordings (dated up to DEV_UNTIL)
  py -3.12 tools/pedmodel/ped_crossings.py <file.csv>   one development recording

Only development data is read (PROTOCOL.md: everything up to 2026-11-05). Later recordings are skipped until the
protocol gives them a role. Read-only on the recordings.

A crossing = a pedestrian moving along a crosswalk band (crosswalks.json) from beyond one curb to beyond the other.
Curbs come from where vehicles drive along the crosswalk (crosswalks.py), not from the road map. Sensor track ids
are joined first: a fragment that starts where (and just after) another one ended, with exactly one candidate on
both sides, is the same person; ambiguous fragments stay separate and are flagged.

Signal states are ASSUMED: the pedestrian indication is inferred from the two vehicle through phases parallel to the
crosswalk (PROTOCOL.md). "parallel green" cannot separate Walk from Flashing Don't Walk without the pedestrian timing.

Output: tools/pedmodel/output/<run>/ crossings.csv, outside_roadway.csv, summary.md, summary.json
"""
import csv
import glob
import json
import math
import os
import re
import sys
from collections import Counter, defaultdict
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from livetwin.conflicts import Road, build_tracks, phases_at  # noqa: E402
from livetwin.signals import HEADING, PLAN  # noqa: E402
from livetwin.sites import get_site  # noqa: E402
from livetwin.sources import load_csv  # noqa: E402

LT = os.path.join(HERE, "..", "livetwin")
DEV_UNTIL = date(2026, 11, 5)                 # PROTOCOL.md: development data
LOCAL = ZoneInfo("America/New_York")
STITCH_DT = (-0.5, 1.5)                       # s: next fragment may start this long before / after the last one ended
STITCH_R = 1.5                                # m (+ 0.5 m per second of gap) from where the person was heading
BAND_LAT = None                               # half-width from crosswalks.json
WAIT_R, WAIT_V = 4.0, 0.3                     # waiting: within 4 m beyond the curb, slower than 0.3 m/s
PET_REC = 10.0                                # s: PET recorded up to this (exposure), conflicts are < 3 s
CURB_TOL = 2.0                                # m: "at the curb" = within this of the roadway edge
LOS_RANGE = 40.0                              # m: approaching vehicles considered for the occlusion check
OCCL_NEAR = 20.0                              # m: a stopped vehicle this close to the person can hide a threat
THREAT_T, THREAT_R = 6.0, 3.0                 # s, m: moving vehicle passes this close within this time on its course


def file_date(f):
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", os.path.basename(os.path.dirname(f)) if f.endswith("lidar.csv") else os.path.basename(f))
    return date(int(m[1]), int(m[2]), int(m[3])) if m else None


def local(t):
    return datetime.fromtimestamp(t, timezone.utc).astimezone(LOCAL)


# ------------------------------------------------------------------ joining sensor ids into persons
class Person:
    def __init__(self, parts):
        self.parts = parts
        self.t = np.concatenate([p.t for p in parts]); o = np.argsort(self.t, kind="stable")
        self.t = self.t[o]
        for a in ("x", "y", "sp"):
            setattr(self, a, np.concatenate([getattr(p, a) for p in parts])[o])
        self.ids = [p.id for p in parts]; self.ambiguous = False


def join_peds(tracks):
    peds = sorted([t for t in tracks if t.kind == "ped"], key=lambda t: t.t[0])
    succ, pred = defaultdict(list), defaultdict(list)
    for a in peds:
        vx, vy = (a.x[-1] - a.x[max(0, len(a.x) - 6)]), (a.y[-1] - a.y[max(0, len(a.y) - 6)])
        span = max(a.t[-1] - a.t[max(0, len(a.t) - 6)], 1e-3); vx, vy = vx / span, vy / span
        for b in peds:
            if b is a:
                continue
            dt = b.t[0] - a.t[-1]
            if not STITCH_DT[0] <= dt <= STITCH_DT[1]:
                continue
            ex, ey = a.x[-1] + vx * max(dt, 0), a.y[-1] + vy * max(dt, 0)
            if math.hypot(b.x[0] - ex, b.y[0] - ey) <= STITCH_R + 0.5 * max(dt, 0):
                succ[a.id].append(b); pred[b.id].append(a)
    byid = {p.id: p for p in peds}; nxt = {}; amb = set()
    for aid, bs in succ.items():
        if len(bs) == 1 and len(pred[bs[0].id]) == 1:
            nxt[aid] = bs[0].id
        else:
            amb.add(aid); amb.update(b.id for b in bs)
    heads = [p for p in peds if p.id not in set(nxt.values())]
    persons = []
    for h in heads:
        chain = [h]
        while chain[-1].id in nxt:
            chain.append(byid[nxt[chain[-1].id]])
        pe = Person(chain); pe.ambiguous = any(c.id in amb for c in chain); persons.append(pe)
    return persons, len(amb)


# ------------------------------------------------------------------ geometry helpers
def seg_hits_box(p, q, c, hd, l, w):
    """does segment p->q pass through the rectangle (centre c, heading hd deg, length l, width w)?"""
    h = math.radians(hd); u = np.array([math.cos(h), math.sin(h)]); v = np.array([-u[1], u[0]])
    a = np.array([np.dot(np.subtract(p, c), u), np.dot(np.subtract(p, c), v)])
    b = np.array([np.dot(np.subtract(q, c), u), np.dot(np.subtract(q, c), v)])
    lo, hi = 0.0, 1.0; d = b - a
    for k, half in ((0, l / 2), (1, w / 2)):
        if abs(d[k]) < 1e-9:
            if abs(a[k]) > half:
                return False
            continue
        t1, t2 = (-half - a[k]) / d[k], (half - a[k]) / d[k]
        lo, hi = max(lo, min(t1, t2)), min(hi, max(t1, t2))
        if lo > hi:
            return False
    return 0.05 < hi and lo < 0.95                    # strictly between the two ends


def state_at(tr, t):
    i = int(np.clip(np.searchsorted(tr.t, t), 0, len(tr.t) - 1))
    if i > 0 and abs(tr.t[i - 1] - t) < abs(tr.t[i] - t):
        i -= 1
    return i if abs(tr.t[i] - t) < 0.3 else None


# ------------------------------------------------------------------ signal
def parallel_phases(cw):
    (x0, y0), (x1, y1) = cw["centreline"]; yaw = math.degrees(math.atan2(y1 - y0, x1 - x0))
    appr = sorted(HEADING, key=lambda k: min(abs((yaw - HEADING[k] + 180) % 360 - 180), abs((yaw - HEADING[k]) % 360 - 180)))[:2]
    return sorted(PLAN["hillen-coldspring"]["approaches"][a]["through"] for a in appr)


def ped_state(ph, par):
    if not ph:
        return "unknown"
    st = [ph.get(p, "R") for p in par]
    if all(s == "G" for s in st):
        return "parallel green"
    if any(s == "G" for s in st):
        return "one parallel green"
    if any(s == "Y" for s in st):
        return "parallel yellow"
    return "parallel red"


# ------------------------------------------------------------------ crossings
def crossings_of(pe, cw, name):
    """episodes inside the band; complete = the path reaches within CURB_TOL of one curb and then of the other,
    wherever the person joined the band (straight from the end, or turning in from the sidewalk at the corner)"""
    p0, p1 = np.array(cw["centreline"][0]), np.array(cw["centreline"][1])
    L = np.linalg.norm(p1 - p0); d = (p1 - p0) / L; n = np.array([-d[1], d[0]])
    a, b = cw["roadway_s"]; half = cw["half_width_m"]
    Q = np.c_[pe.x, pe.y] - p0; s = Q @ d; lat = Q @ n
    inb = (np.abs(lat) <= half) & (s >= a - WAIT_R - 1) & (s <= b + WAIT_R + 1)
    out = []
    idx = np.where(inb)[0]
    if len(idx) == 0:
        return out
    for g in np.split(idx, np.where(np.diff(pe.t[idx]) > 1.0)[0] + 1):
        sg = s[g]
        if not ((sg > a + CURB_TOL) & (sg < b - CURB_TOL)).any():
            continue                                                       # never out on the roadway
        na, nb = sg <= a + CURB_TOL, sg >= b - CURB_TOL
        found = None
        for i in range(len(g)):                                           # first arrival at a curb after the other
            if nb[i] and na[:i].any():
                found = ("p0->p1", int(np.where(na[:i])[0][-1]), i); break
            if na[i] and nb[:i].any():
                found = ("p1->p0", int(np.where(nb[:i])[0][-1]), i); break
        if found:
            direction, i_in, i_out = found; status = "complete"
        else:
            i_in, i_out = 0, len(g) - 1
            direction = "p0->p1" if sg[-1] > sg[0] else "p1->p0"
            status = ("one curb only (turned back or track lost)" if na.any() or nb.any()
                      else "partial (track only on the roadway)")
        k_on = g[i_in:i_out + 1]; t_in, t_out = float(pe.t[g[i_in]]), float(pe.t[g[i_out]])
        wait, observed_before = None, t_in - pe.t[0]
        if status == "complete":
            cur = a if direction == "p0->p1" else b; j = g[i_in]; w0 = None
            while j >= 0 and t_in - pe.t[j] < 120:
                if abs(s[j] - cur) > WAIT_R + CURB_TOL or abs(lat[j]) > half + 1.5:
                    break
                if pe.sp[j] < WAIT_V:
                    w0 = pe.t[j]
                j -= 1
            wait = round(t_in - float(w0), 1) if w0 is not None else 0.0
        med_stop = None
        if status == "complete" and cw["medians_s"]:
            m0, m1 = cw["medians_s"][0]; km = k_on[(s[k_on] > m0) & (s[k_on] < m1)]
            if len(km):
                dts = np.diff(pe.t[km], append=pe.t[km][-1]); med_stop = round(float(dts[pe.sp[km] < WAIT_V].sum()), 1)
        sp_on = pe.sp[k_on]
        out.append({"crosswalk": name, "status": status, "direction": direction, "t_in": t_in, "t_out": t_out,
                    "duration_s": round(t_out - t_in, 1), "speed_median_ms": round(float(np.median(sp_on)), 2),
                    "speed_p90_ms": round(float(np.percentile(sp_on, 90)), 2), "wait_s": wait,
                    "observed_before_entry_s": round(float(observed_before), 1),
                    "median_stop_s": med_stop, "idx": k_on})
    return out


def vehicle_interaction(c, pe, vehs):
    """min PET with moving vehicles over the crossing, vehicles passing, and the occlusion candidate check"""
    k = c["idx"]; t0, t1 = c["t_in"] - 3.0, c["t_out"] + 3.0
    near = [v for v in vehs if v.t[0] <= t1 + PET_REC and v.t[-1] >= t0 - PET_REC]
    best, best_v, n_pass = math.inf, None, 0
    px, py, pt = pe.x[k], pe.y[k], pe.t[k]
    for v in near:
        m = (v.sp > 1.5) & (v.net > 1.5)
        if not m.any():
            continue
        vt, vx, vy, vh = v.t[m], v.x[m], v.y[m], np.radians(v.hd[m])
        dx = px[:, None] - vx[None, :]; dy = py[:, None] - vy[None, :]
        cc, ss = np.cos(vh)[None, :], np.sin(vh)[None, :]
        inside = (np.abs(dx * cc + dy * ss) < v.l / 2 + 0.5) & (np.abs(-dx * ss + dy * cc) < v.w / 2 + 0.5)
        if not inside.any():
            continue
        gap = np.abs(pt[:, None] - vt[None, :]); gap[~inside] = np.inf; g = float(gap.min())
        if g < PET_REC:
            n_pass += 1
        if g < best:
            best, best_v = g, v
    # occlusion candidate: a stopped vehicle on the line between the pedestrian and an approaching moving vehicle
    occl = 0.0; occl_ids = set()
    for t in np.arange(c["t_in"] - 3.0, c["t_out"] + 0.01, 0.5):
        i = state_at(pe, t)
        if i is None:
            continue
        P = (pe.x[i], pe.y[i]); stopped, moving = [], []
        for v in near:
            j = state_at(v, t)
            if j is None:
                continue
            dist = math.hypot(v.x[j] - P[0], v.y[j] - P[1])
            if v.sp[j] < 0.5 and dist < OCCL_NEAR:
                stopped.append((v, j))
            elif v.sp[j] > 2.0 and dist < LOS_RANGE:
                # a threat: on its current course it passes within THREAT_R of the person within THREAT_T seconds
                rx, ry = P[0] - v.x[j], P[1] - v.y[j]; ux, uy = v.vx[j], v.vy[j]
                tc = (rx * ux + ry * uy) / max(ux * ux + uy * uy, 1e-6)
                if 0 < tc < THREAT_T and math.hypot(rx - ux * tc, ry - uy * tc) < THREAT_R:
                    moving.append((v, j))
        hit = False
        for mv, j in moving:
            for sv, js in stopped:
                if sv is not mv and seg_hits_box(P, (mv.x[j], mv.y[j]), (sv.x[js], sv.y[js]), sv.hd[js], sv.l, sv.w):
                    hit = True; occl_ids.add((sv.id, mv.id)); break
            if hit:
                break
        occl += 0.5 if hit else 0.0
    return {"min_pet_s": round(best, 2) if best < PET_REC else None,
            "vehicles_passing_10s": n_pass, "occlusion_candidate_s": occl, "occlusion_pairs": len(occl_ids)}


# ------------------------------------------------------------------ outside crosswalks
def outside_episodes(pe, cws, road):
    on = np.zeros(len(pe.t), bool)
    for i in range(0, len(pe.t), 3):                                      # every 3rd sample (0.3 s)
        x, y = pe.x[i], pe.y[i]
        if any(_in_band(x, y, c) for c in cws.values()):
            continue
        on[i] = road.in_lane(x, y)
    idx = np.where(on)[0]
    if len(idx) == 0:
        return []
    eps = []
    for g in np.split(idx, np.where(np.diff(pe.t[idx]) > 1.0)[0] + 1):
        dur = pe.t[g[-1]] - pe.t[g[0]]
        if dur >= 1.0:
            eps.append({"t_in": float(pe.t[g[0]]), "duration_s": round(float(dur), 1),
                        "x": round(float(pe.x[g[len(g) // 2]]), 1), "y": round(float(pe.y[g[len(g) // 2]]), 1)})
    return eps


def _in_band(x, y, cw):
    p0, p1 = np.array(cw["centreline"][0]), np.array(cw["centreline"][1]); L = np.linalg.norm(p1 - p0)
    d = (p1 - p0) / L; q = np.array([x, y]) - p0; s = q @ d; lat = q @ np.array([-d[1], d[0]])
    return abs(lat) <= cw["half_width_m"] + 0.5 and cw["roadway_s"][0] - 2 <= s <= cw["roadway_s"][1] + 2


# ------------------------------------------------------------------ main
def main():
    site = get_site("hillen-coldspring")
    cws = json.load(open(os.path.join(HERE, "crosswalks.json")))["crosswalks"]
    par = {k: parallel_phases(c) for k, c in cws.items()}
    files = sys.argv[1:] or (sorted(glob.glob(os.path.join(LT, "recordings", "*.csv"))) +
                             sorted(glob.glob(os.path.join(LT, "dataset", "*", "lidar.csv"))))
    run = os.path.join(HERE, "output", datetime.now().strftime("crossings_%Y-%m-%d_%H-%M")); os.makedirs(run, exist_ok=True)
    road = Road(); rows, outside, per_file, skipped = [], [], [], []
    stats = Counter()
    for f in files:
        dt = file_date(f); rel = os.path.relpath(f, LT)
        if dt is None or dt > DEV_UNTIL:
            skipped.append(rel); continue
        if os.path.getsize(f) < 1000:
            continue
        frames = load_csv(f)
        if len(frames) < 50 or np.median(np.diff([fr.t for fr in frames])) > 0.5:
            continue
        hours = (frames[-1].t - frames[0].t) / 3600
        tracks = build_tracks(frames, site)
        vehs = [t for t in tracks if t.kind == "veh"]
        persons, n_amb = join_peds(tracks)
        n_frag = sum(1 for t in tracks if t.kind == "ped")
        stats["ped_fragments"] += n_frag; stats["persons"] += len(persons); stats["ambiguous_fragments"] += n_amb
        stats["joined_persons"] += sum(1 for p in persons if len(p.parts) > 1)
        nc = 0
        for pe in persons:
            for name, cw in cws.items():
                for c in crossings_of(pe, cw, name):
                    c.update(vehicle_interaction(c, pe, vehs))
                    ph_in, ph_out = phases_at(frames, [c["t_in"], c["t_out"]])
                    c["signal_at_entry"] = ped_state(ph_in, par[name])
                    states = [ped_state(p, par[name]) for p in phases_at(frames, pe.t[c["idx"]][::5])]
                    c["caught_after_green"] = c["signal_at_entry"] == "parallel green" and any(s != "parallel green" for s in states)
                    # seconds of parallel green left at entry (looks ahead in the record: analysis only, never a model input)
                    ft = np.array([fr.t for fr in frames]); j = int(np.searchsorted(ft, c["t_in"])); left = None
                    if c["signal_at_entry"] == "parallel green":
                        for q in range(j, min(len(frames), j + 1200)):
                            if ped_state(frames[q].phases, par[name]) != "parallel green":
                                left = round(frames[q].t - c["t_in"], 1); break
                    c["green_left_at_entry_s"] = left
                    c["parallel_phases"] = "-".join(par[name])
                    c["green_at_entry"] = "-".join(sorted(k for k, v in (ph_in or {}).items() if v == "G")) or "none"
                    c["fragments"] = len(pe.parts); c["ambiguous_join"] = pe.ambiguous
                    c["day_local"] = str(local(c["t_in"]).date()); c["time_local"] = local(c["t_in"]).strftime("%H:%M:%S")
                    c["source"] = rel; c["data_role"] = "development"
                    c.pop("idx"); rows.append(c); nc += 1
            for e in outside_episodes(pe, cws, road):
                e.update({"day_local": str(local(e["t_in"]).date()), "time_local": local(e["t_in"]).strftime("%H:%M:%S"),
                          "fragments": len(pe.parts), "source": rel}); outside.append(e)
        per_file.append({"source": rel, "hours": round(hours, 2), "ped_fragments": n_frag, "persons": len(persons), "crossings": nc})
        print(f"{rel}: {hours:.2f} h, {n_frag} pedestrian fragments -> {len(persons)} persons, {nc} crossing episodes", flush=True)

    cols = ["day_local", "time_local", "crosswalk", "status", "direction", "duration_s", "speed_median_ms", "speed_p90_ms",
            "wait_s", "observed_before_entry_s", "median_stop_s", "signal_at_entry", "green_left_at_entry_s",
            "caught_after_green", "parallel_phases", "green_at_entry", "min_pet_s", "vehicles_passing_10s", "occlusion_candidate_s",
            "occlusion_pairs", "fragments", "ambiguous_join", "t_in", "t_out", "source", "data_role"]
    with open(os.path.join(run, "crossings.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    with open(os.path.join(run, "outside_roadway.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, ["day_local", "time_local", "duration_s", "x", "y", "fragments", "t_in", "source"]); w.writeheader(); w.writerows(outside)
    summary(rows, outside, per_file, skipped, stats, run)


def summary(rows, outside, per_file, skipped, stats, run):
    hours = sum(p["hours"] for p in per_file)
    S = {"hours": round(hours, 2), "files": per_file, "skipped_not_development": skipped, "tracking": dict(stats), "per_crosswalk": {}}
    lines = ["# Pedestrian crossings: development data (pilot)", "",
             f"{hours:.2f} h of LiDAR, {len(per_file)} recordings. Skipped (no data role yet): {', '.join(skipped) or 'none'}.", "",
             f"Tracking: {stats['ped_fragments']} pedestrian id fragments -> {stats['persons']} persons "
             f"({stats['joined_persons']} joined from several ids; {stats['ambiguous_fragments']} fragments ambiguous, left unjoined).", "",
             "Signal states are ASSUMED from the parallel vehicle through phases (PROTOCOL.md).", "",
             "| Crosswalk | Complete | Partial / turned back | Per hour | Entry on parallel red | Entry on yellow | Entry one-green | Caught after green | Median stop observed | Min PET < 3 s | < 1.5 s | Occlusion candidate (>= 1 s) | Waiting observed (>= 2 s before entry) |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for cw in sorted({r["crosswalk"] for r in rows}):
        R = [r for r in rows if r["crosswalk"] == cw]; C = [r for r in R if r["status"] == "complete"]
        d = {"complete": len(C), "other": len(R) - len(C), "per_hour": round(len(C) / hours, 1) if hours else None,
             "entry_red": sum(r["signal_at_entry"] == "parallel red" for r in C),
             "entry_yellow": sum(r["signal_at_entry"] == "parallel yellow" for r in C),
             "entry_one_green": sum(r["signal_at_entry"] == "one parallel green" for r in C),
             "caught_after_green": sum(bool(r["caught_after_green"]) for r in C),
             "median_stop": sum((r["median_stop_s"] or 0) >= 1.0 for r in C),
             "pet_lt3": sum(r["min_pet_s"] is not None and r["min_pet_s"] < 3 for r in C),
             "pet_lt15": sum(r["min_pet_s"] is not None and r["min_pet_s"] < 1.5 for r in C),
             "occlusion": sum(r["occlusion_candidate_s"] >= 1.0 for r in C),
             "wait_observed": sum(r["observed_before_entry_s"] >= 2.0 for r in C)}
        S["per_crosswalk"][cw] = d
        lines.append(f"| {cw} | {d['complete']} | {d['other']} | {d['per_hour']} | {d['entry_red']} | {d['entry_yellow']} | {d['entry_one_green']} | "
                     f"{d['caught_after_green']} | {d['median_stop']} | {d['pet_lt3']} | {d['pet_lt15']} | {d['occlusion']} | {d['wait_observed']} |")
    status = Counter(r["status"] for r in rows)
    lines += ["", "Episode status (all crosswalks): " + ", ".join(f"{k} {v}" for k, v in status.most_common()), "",
              f"Pedestrians on a driving lane outside every crosswalk band for >= 1 s: {len(outside)} episodes "
              "(candidates only: includes LiDAR misclassification and the ~1 m road-map offset).", "",
              "Counts per day: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(r['day_local'] for r in rows if r['status'] == 'complete').items())), "",
              "Definitions: complete = from beyond one curb to beyond the other inside the band; caught after green = entered on",
              "parallel green and the parallel phases left green while on the roadway; occlusion candidate = for >= 1 s (0.5 s",
              "steps, from 3 s before entry) a stopped vehicle within 20 m of the person had its box on the 2D line between the",
              "person and a moving vehicle that, on its current course, passes within 3 m of the person within 6 s",
              "(2D, no heights; a screening flag for C3, not visibility). 'Waiting observed' = track seen >= 2 s before entry."]
    S["status"] = dict(status); S["outside_episodes"] = len(outside)
    open(os.path.join(run, "summary.md"), "w").write("\n".join(lines) + "\n")
    json.dump(S, open(os.path.join(run, "summary.json"), "w"), indent=1)
    print("\n".join(lines)); print("\nsaved", run)


if __name__ == "__main__":
    main()
