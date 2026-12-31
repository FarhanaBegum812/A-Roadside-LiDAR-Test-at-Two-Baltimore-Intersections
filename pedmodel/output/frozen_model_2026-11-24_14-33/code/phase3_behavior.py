"""Phase 3: how pedestrians behave at Hillen & Cold Spring (Nov-Dec 2025 archive, DEVELOPMENT data only).

  py -3.12 tools/pedmodel/phase3_behavior.py [--run output/archive_202511_202512_2026-11-21_18-00] [--boot 2000]

Version 2 (2026-11-22, after the external review of version 1):
  - crossings are the episodes of ped_tracks_archive.py, identified by episode_id; nothing is matched on timestamps
    (v1 lost two crossings to a rounding mismatch and shared one trajectory between 86 pairs of companions).
    crossings.csv of the Phase 2 run is only used to check that both list the same crossings.
  - entry / exit time = the physical curb crossing (t_curb_in / t_curb_out) when the track shows it, else the
    detection time of the crossing rule (about 1.9 m onto the roadway); both versions are reported.
  - an entry that is neither on P green nor on X green is labelled by its place in the cycle: "after X, before P"
    (the conflicting through movement ended more recently than the parallel one) or "after P, before X".
  - signal changes during a crossing are located: near lanes, median, far lanes (east: roadway, no median).
  - a median stop is the longest CONTINUOUS stop (< 0.3 m/s) inside the median; the restart is the first sample
    after it, and "resumed on" is the signal at the restart.
  - vehicle passes carry the vehicle's movement (through / left / right), so turning traffic is measured.

Rules (PROTOCOL.md): event hours are left out of every main number and counted separately; days are the independent
units, so intervals are percentile bootstraps that resample days (B draws); term / weekend / break reported for the
main measures. The pedestrian indication is unknown, so everything is in VEHICLE signal terms:
  P = the two through phases parallel to the crosswalk (north/south 4-8, west/east 2-6), X = the conflicting through
  phases. "P green" = both P green; "X green" = any X green.

Output: tools/pedmodel/output/phase3_<date>/ behavior.md, behavior.json, crossings_phase3.csv, vehicle_passes.csv,
fig_*.png
"""
import argparse
import json
import os
import sys
from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ped_tracks_archive as T  # noqa: E402

DEFAULT_RUN = os.path.join(HERE, "output", "archive_202511_202512_2026-11-21_18-00")
CW = json.load(open(os.path.join(HERE, "crosswalks_archive.json")))["crosswalks"]
P = {"north": {"4", "8"}, "south": {"4", "8"}, "west": {"2", "6"}, "east": {"2", "6"}}
X = {"north": {"2", "6"}, "south": {"2", "6"}, "west": {"4", "8"}, "east": {"4", "8"}}
# PROTOCOL.md, event hours (amendment 2026-11-21) + Dec 19 whole day
EVENT_HOURS = {("2025-11-01", h) for h in range(11, 16)} | {("2025-11-07", 22), ("2025-11-22", 14), ("2025-11-04", 21),
                                                             ("2025-11-14", 21), ("2025-11-16", 20)}
EVENT_DAYS = {"2025-12-19"}
WAIT_V, MED_STOP, GAP_MAX = 0.3, 1.0, 300.0
SIDES = ["north", "south", "west", "east"]
LABELS = ["P green", "after X, before P", "after P, before X", "X green"]
TZ = ZoneInfo("America/New_York")


def period(day):
    d = date.fromisoformat(day)
    if date(2025, 11, 26) <= d <= date(2025, 11, 30) or d >= date(2025, 12, 20):
        return "break"
    return "weekend" if d.weekday() >= 5 else "term weekday"


# ------------------------------------------------------------------ bootstrap by day
class Boot:
    def __init__(self, days, B, seed=1):
        self.u, inv = np.unique(np.asarray(days), return_inverse=True)
        self.idx = [np.where(inv == k)[0] for k in range(len(self.u))]
        self.n = len(inv)
        rng = np.random.default_rng(seed); self.draws = rng.integers(0, len(self.u), size=(B, len(self.u)))

    def ci(self, fn, mask=None):
        keep = np.ones(self.n, bool) if mask is None else np.asarray(mask, bool)
        sub = [i[keep[i]] for i in self.idx]; allr = np.concatenate(sub)
        if not len(allr):
            return np.nan, np.nan, np.nan
        est = fn(allr); vals = []
        for d in self.draws:
            r = np.concatenate([sub[k] for k in d])
            vals.append(fn(r) if len(r) else np.nan)
        lo, hi = np.nanpercentile(np.asarray(vals, float), [2.5, 97.5])
        return est, lo, hi

    def ci_vec(self, M, mask):
        keep = np.asarray(mask, bool); sub = [i[keep[i]] for i in self.idx]
        est = np.nanmean(M[np.concatenate(sub)], 0)
        vals = np.array([np.nanmean(M[np.concatenate([sub[k] for k in d])], 0) for d in self.draws])
        return est, np.nanpercentile(vals, 2.5, 0), np.nanpercentile(vals, 97.5, 0)


def fmt(e, lo, hi, pct=False, nd=2):
    if not np.isfinite(e):
        return "-"
    if pct:
        return f"{100 * e:.1f} % [{100 * lo:.1f}, {100 * hi:.1f}]"
    return f"{e:.{nd}f} [{lo:.{nd}f}, {hi:.{nd}f}]"


def share(a, v):
    return lambda r: np.mean(a[r] == v)


# ------------------------------------------------------------------ signal timeline
class Timeline:
    def __init__(self, sig):
        t = np.array([s[0] for s in sig]); g = np.array([s[1] for s in sig])
        keep = np.r_[True, g[1:] != g[:-1]]
        self.t = t[keep]; self.g = [set(x.split("-")) - {"none"} for x in g[keep]]
        self.end = np.r_[self.t[1:], self.t[-1] + 1]
        self.valid = (self.end - self.t) < GAP_MAX

    def mask(self, cond):
        return np.array([cond(s) for s in self.g])

    def onsets(self, c):
        return self.t[c & ~np.r_[False, c[:-1]] & self.valid]

    def ends(self, c):
        return self.end[c & ~np.r_[c[1:], False] & self.valid]

    def at(self, ts):
        return np.clip(np.searchsorted(self.t, ts, "right") - 1, 0, len(self.t) - 1)


def since_last(times, ts):
    j = np.searchsorted(times, ts, "right") - 1
    return np.where(j >= 0, ts - times[np.maximum(j, 0)], np.nan)


def until_next(times, ts):
    j = np.searchsorted(times, ts, "left")
    return np.where(j < len(times), times[np.minimum(j, len(times) - 1)] - ts, np.nan)


class CycleLabels:
    """label any time by the vehicle signal, per crosswalk"""

    def __init__(self, tl):
        self.tl = tl; self.c = {}
        for cw in SIDES:
            pall = tl.mask(lambda s, cw=cw: P[cw] <= s); xany = tl.mask(lambda s, cw=cw: bool(s & X[cw]))
            pany = tl.mask(lambda s, cw=cw: bool(s & P[cw]))
            self.c[cw] = {"P_on": tl.onsets(pall), "P_end": tl.ends(pall), "Pany_end": tl.ends(pany),
                          "X_on": tl.onsets(xany), "X_end": tl.ends(xany)}

    def label(self, ts, cw):
        tl, c = self.tl, self.c[cw]; ts = np.asarray(ts, float); out = np.full(len(ts), "unknown", dtype=object)
        sub = np.full(len(ts), "", dtype=object)
        ok = np.isfinite(ts); i = tl.at(np.where(ok, ts, 0))
        lx = np.nan_to_num(since_last(c["X_end"], ts), nan=1e9); lp = np.nan_to_num(since_last(c["P_end"], ts), nan=1e9)
        for k in np.where(ok)[0]:
            g = tl.g[i[k]]
            if not tl.valid[i[k]]:
                continue
            if P[cw] <= g:
                out[k] = "P green"
            elif g & X[cw]:
                out[k] = "X green"
            else:
                if min(lx[k], lp[k]) > GAP_MAX:
                    continue
                out[k] = "after X, before P" if lx[k] < lp[k] else "after P, before X"
                sub[k] = "one P green" if g & P[cw] else ("turn phases only" if g else "all red")
        return out, sub


def zone(s_val, cw, direction):
    """near lanes / median / far lanes along the walking direction"""
    a, b = CW[cw]["roadway_s"]; med = CW[cw]["medians_s"]
    if not np.isfinite(s_val):
        return "unknown"
    if s_val < a or s_val > b:
        return "off roadway"
    if not med:
        return "roadway (no median)"
    m0, m1 = med[0]
    if m0 <= s_val <= m1:
        return "median"
    near_side = s_val < m0 if direction == "p0->p1" else s_val > m1
    return "near lanes" if near_side else "far lanes"


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=DEFAULT_RUN); ap.add_argument("--boot", type=int, default=2000)
    a = ap.parse_args()
    out = os.path.join(HERE, "output", "phase3_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    sig, cross = T.load_all()
    tl = Timeline(sig); CL = CycleLabels(tl)
    ep = {c["episode_id"]: c for c in cross}
    assert len(ep) == len(cross), "episode ids are not unique"
    E = pd.DataFrame([{k: v for k, v in c.items() if k not in ("traj", "passes")} for c in cross]).sort_values("t_in").reset_index(drop=True)
    lt = [datetime.fromtimestamp(t, TZ) for t in E.t_in]
    E["day_local"] = [x.date().isoformat() for x in lt]; E["hour_local"] = [x.hour for x in lt]
    E["weekday"] = [x.strftime("%a") for x in lt]

    # ---- reconciliation with Phase 2 crossings.csv (same crossings, compared per crosswalk on sorted entry times)
    C2 = pd.read_csv(os.path.join(a.run, "crossings.csv")); C2 = C2[C2.status == "complete"]
    rec = {"phase2_complete": int(len(C2)), "episodes": int(len(E))}
    rec["same_entry_times"] = bool(all(
        len(C2.t_in[C2.crosswalk == cw]) == len(E.t_in[E.crosswalk == cw]) and
        np.allclose(np.sort(C2.t_in[C2.crosswalk == cw].values), np.sort(E.t_in[E.crosswalk == cw].values), atol=1e-3)
        for cw in SIDES))
    rec["companion_pairs_same_entry_time"] = int((E.groupby(["crosswalk", "t_in"]).size() > 1).sum())

    E["event"] = [(d in EVENT_DAYS) or ((d, h) in EVENT_HOURS) for d, h in zip(E.day_local, E.hour_local)]
    E["period"] = E.day_local.map(period)
    n_event = int(E.event.sum())
    M = E[~E.event].reset_index(drop=True)
    M["curb_in_observed"] = np.isfinite(M.t_curb_in); M["curb_out_observed"] = np.isfinite(M.t_curb_out)
    M["t_entry"] = np.where(M.curb_in_observed, M.t_curb_in, M.t_in)
    M["t_exit"] = np.where(M.curb_out_observed, M.t_curb_out, M.t_out)
    M["duration_curb_s"] = np.where(M.curb_in_observed & M.curb_out_observed, M.t_curb_out - M.t_curb_in, np.nan)

    # ---- signal context
    cols = {k: np.full(len(M), None, dtype=object) for k in ("label", "sub", "label_det", "pend_zone", "xon_zone")}
    num = {k: np.full(len(M), np.nan) for k in ("since_X_end_s", "to_P_s", "green_left_s", "since_P_on_s", "pend_left_s")}
    for cw in SIDES:
        m = np.where(M.crosswalk == cw)[0]; c = CL.c[cw]
        te, ti = M.t_entry.values[m], M.t_in.values[m]
        cols["label"][m], cols["sub"][m] = CL.label(te, cw)
        cols["label_det"][m], _ = CL.label(ti, cw)
        num["since_X_end_s"][m] = since_last(c["X_end"], te); num["to_P_s"][m] = until_next(c["P_on"], te)
        num["since_P_on_s"][m] = since_last(c["P_on"], te); num["green_left_s"][m] = until_next(c["Pany_end"], te)
        for k, row in zip(m, M.iloc[m].itertuples()):
            tr = ep[row.episode_id]["traj"]
            pe_ = c["Pany_end"][(c["Pany_end"] > row.t_entry) & (c["Pany_end"] < row.t_exit)]
            if cols["label"][k] == "P green" and len(pe_):
                cols["pend_zone"][k] = zone(np.interp(pe_[0], tr[:, 0], tr[:, 4]), cw, row.direction)
                num["pend_left_s"][k] = row.t_exit - pe_[0]
            xo = c["X_on"][(c["X_on"] > row.t_entry) & (c["X_on"] < row.t_exit)]
            if len(xo):
                cols["xon_zone"][k] = zone(np.interp(xo[0], tr[:, 0], tr[:, 4]), cw, row.direction)
    for k, v in {**cols, **num}.items():
        M[k] = v
    for k in ("since_X_end_s", "to_P_s", "since_P_on_s", "green_left_s"):
        M.loc[M[k] > GAP_MAX, k] = np.nan
    M.loc[M.label != "after X, before P", ["since_X_end_s", "to_P_s"]] = np.nan
    M.loc[M.label != "P green", ["since_P_on_s", "green_left_s"]] = np.nan
    M["roadway_m"] = M.crosswalk.map({cw: CW[cw]["roadway_s"][1] - CW[cw]["roadway_s"][0] for cw in SIDES})

    # ---- median stops (continuous), in-lane stops, vehicle passes
    two, mstop, restart_t, stop_road, prow = [], [], [], [], []
    for k, r in enumerate(M.itertuples()):
        c = ep[r.episode_id]; tr = c["traj"]; tt, sp, s = tr[:, 0], tr[:, 3], tr[:, 4]
        on = (tt >= r.t_entry) & (tt <= r.t_exit); med = CW[r.crosswalk]["medians_s"]
        in_med = (s > med[0][0]) & (s < med[0][1]) if med else np.zeros(len(tt), bool)
        dts = np.diff(tt, append=tt[-1])
        slow = on & (sp < WAIT_V)
        stop_road.append(float(dts[slow & ~in_med].sum()))
        best, t_re = 0.0, np.nan
        idx = np.where(slow & in_med)[0]
        if len(idx):
            for run in np.split(idx, np.where((np.diff(idx) > 1) | (np.diff(tt[idx]) > 0.5))[0] + 1):
                d = float(tt[run[-1]] - tt[run[0]] + min(dts[run[-1]], 0.2))
                if d > best:
                    best = d; t_re = float(tt[run[-1] + 1]) if run[-1] + 1 < len(tt) else np.nan
        mstop.append(best); restart_t.append(t_re); two.append(bool(med) and best >= MED_STOP)
        for vid, cls, tv, tp, sv, vs, apr, mv, dd in c["passes"]:
            prow.append({"row": k, "episode_id": r.episode_id, "gap_s": tp - tv, "t_veh": tv, "s": sv, "veh_speed": vs, "cls": cls,
                         "approach": apr, "movement": mv, "turn_deg": dd, "ped_on_road": r.t_entry + 0.5 <= tv <= r.t_exit})
    M["median_stop_cont_s"] = mstop; M["two_stage"] = two; M["restart_t"] = restart_t; M["stop_on_road_s"] = stop_road
    M["resume_label"] = None
    for cw in SIDES:
        m = np.where((M.crosswalk == cw) & M.two_stage & np.isfinite(M.restart_t))[0]
        if len(m):
            M.loc[m, "resume_label"] = CL.label(M.restart_t.values[m], cw)[0]
    PS = pd.DataFrame(prow)
    PS["day"] = M.day_local.values[PS.row.values]; PS["crosswalk"] = M.crosswalk.values[PS.row.values]
    PS["veh_label"] = None
    for cw in SIDES:
        m = (PS.crosswalk == cw).values
        PS.loc[m, "veh_label"] = CL.label(PS.t_veh.values[m], cw)[0]
    M["n_pass"] = PS.groupby("row").size().reindex(range(len(M)), fill_value=0).values
    M["min_abs_gap"] = PS.assign(ag=PS.gap_s.abs()).groupby("row").ag.min().reindex(range(len(M))).values

    B = Boot(M.day_local.values, a.boot)
    J = {"run": os.path.basename(a.run), "boot": a.boot, "days": int(len(B.u)), "crossings": int(len(M)),
         "event_crossings_excluded": n_event, "reconciliation": rec,
         "curb_in_observed": float(M.curb_in_observed.mean()), "curb_out_observed": float(M.curb_out_observed.mean())}
    lab, labd, sub = M.label.values, M.label_det.values, M["sub"].values
    md = ["# Phase 3 (v2): pedestrian behavior at Hillen & Cold Spring (Nov-Dec 2025, development data)", "",
          f"{len(M):,} complete crossings on {len(B.u)} days ({n_event} crossings in event hours left out). Same crossings as "
          f"Phase 2: {rec['same_entry_times']} ({rec['episodes']:,} episodes = {rec['phase2_complete']:,} Phase 2 complete crossings; "
          f"{rec['companion_pairs_same_entry_time']} pairs of companions share an entry time and are kept apart by episode_id). "
          f"95 % intervals: bootstrap over days, B = {a.boot}.", "",
          f"Entry time = physical curb crossing where the track shows it ({M.curb_in_observed.mean():.0%} of crossings), else the "
          f"detection time (about 1.9 m onto the roadway). Signal terms: P = parallel through phases (north/south 4-8, west/east 2-6), "
          f"X = conflicting through phases; \"after X, before P\" / \"after P, before X\" = neither green, by which ended last.", ""]

    # ---- 1. speed, duration, wait
    spd, duc, wt = M.speed_median_ms.values, M.duration_curb_s.values, M.wait_s.values
    md += ["## 1. Walking speed, crossing time, waiting", "",
           "| crosswalk | n | median speed m/s | p15 | p85 | curb-to-curb time s (median, both curbs seen) | waited > 2 s | median wait if waited s |",
           "|---|---|---|---|---|---|---|---|"]
    J["speed"] = {}
    for cw in SIDES + ["all"]:
        m = np.ones(len(M), bool) if cw == "all" else (M.crosswalk == cw).values
        e = [B.ci(lambda r: np.median(spd[r]), m), B.ci(lambda r: np.percentile(spd[r], 15), m),
             B.ci(lambda r: np.percentile(spd[r], 85), m), B.ci(lambda r: np.nanmedian(duc[r]), m),
             B.ci(lambda r: np.mean(wt[r] > 2), m), B.ci(lambda r: np.median(wt[r][wt[r] > 2]), m)]
        md.append(f"| {cw} | {m.sum():,} | {fmt(*e[0])} | {fmt(*e[1])} | {fmt(*e[2])} | {fmt(*e[3], nd=1)} | {fmt(*e[4], pct=True)} | {fmt(*e[5], nd=1)} |")
        J["speed"][cw] = {"n": int(m.sum()), "median": e[0], "p15": e[1], "p85": e[2], "curb_to_curb": e[3], "waited": e[4], "wait": e[5]}
    md += ["", "By period (all crosswalks):", "", "| period | days | n | median speed | waited > 2 s |", "|---|---|---|---|---|"]
    for p in ("term weekday", "weekend", "break"):
        m = (M.period == p).values
        md.append(f"| {p} | {M.day_local[m].nunique()} | {m.sum():,} | {fmt(*B.ci(lambda r: np.median(spd[r]), m))} | "
                  f"{fmt(*B.ci(lambda r: np.mean(wt[r] > 2), m), pct=True)} |")

    # ---- 2. when people start
    md += ["", "## 2. When people start crossing", "", "Share of entries by the vehicle signal at the curb crossing "
           "(in brackets: the same at the detection time used in v1):", "",
           "| crosswalk | n | " + " | ".join(LABELS) + " | unknown (data gap) |", "|---|---|" + "---|" * (len(LABELS) + 1)]
    J["start"] = {}
    for cw in SIDES + ["all"]:
        m = np.ones(len(M), bool) if cw == "all" else (M.crosswalk == cw).values
        cells = []
        for L in LABELS:
            e = B.ci(share(lab, L), m); ed = np.mean(labd[m] == L)
            cells.append(f"{fmt(*e, pct=True)} ({100 * ed:.1f} %)"); J["start"][f"{cw}|{L}"] = {"curb": e, "detection": ed}
        md.append(f"| {cw} | {m.sum():,} | " + " | ".join(cells) + f" | {np.mean(lab[m] == 'unknown'):.1%} |")
    md += ["", "Sensitivity: only crossings whose curb crossing is seen in the track (entry time = curb crossing for all):", "",
           "| crosswalk | n | " + " | ".join(LABELS) + " |", "|---|---|" + "---|" * len(LABELS)]
    for cw in SIDES:
        m = ((M.crosswalk == cw) & M.curb_in_observed).values
        md.append(f"| {cw} | {m.sum():,} | " + " | ".join(fmt(*B.ci(share(lab, L), m), pct=True) for L in LABELS) + " |")
    sx, tp_ = M.since_X_end_s.values, M.to_P_s.values
    md += ["", "Entries after X, before P: what was green, and timing:", "",
           "| crosswalk | n | turn phases only | all red | one P green | median s since X ended | median s still to P green |", "|---|---|---|---|---|---|---|"]
    for cw in SIDES:
        m = ((M.crosswalk == cw) & (M.label == "after X, before P")).values
        md.append(f"| {cw} | {m.sum():,} | " + " | ".join(fmt(*B.ci(share(sub, s_), m), pct=True) for s_ in ("turn phases only", "all red", "one P green"))
                  + f" | {fmt(*B.ci(lambda r: np.nanmedian(sx[r]), m), nd=1)} | {fmt(*B.ci(lambda r: np.nanmedian(tp_[r]), m), nd=1)} |")
    md += ["", "People who waited >= 5 s at the curb: signal when they stepped off:", "",
           "| crosswalk | n | " + " | ".join(LABELS) + " |", "|---|---|" + "---|" * len(LABELS)]
    J["waiters"] = {}
    for cw in SIDES:
        m = ((M.crosswalk == cw) & (M.wait_s >= 5)).values
        cells = [B.ci(share(lab, L), m) for L in LABELS]; J["waiters"][cw] = {"n": int(m.sum()), **dict(zip(LABELS, cells))}
        md.append(f"| {cw} | {m.sum():,} | " + " | ".join(fmt(*e, pct=True) for e in cells) + " |")
    gl, sp_on = M.green_left_s.values, M.since_P_on_s.values; need = (M.roadway_m / 1.07).values
    md += ["", "Entries on P green: how far into the green, and how much was left (P-green starters only):", "",
           "| crosswalk | n | median s since P green began | median s of P green left | share with less left than roadway / 1.07 m/s (reference only) |",
           "|---|---|---|---|---|"]
    for cw in SIDES:
        m = ((M.crosswalk == cw) & (M.label == "P green")).values
        md.append(f"| {cw} | {m.sum():,} | {fmt(*B.ci(lambda r: np.nanmedian(sp_on[r]), m), nd=1)} | {fmt(*B.ci(lambda r: np.nanmedian(gl[r]), m), nd=1)} | "
                  f"{fmt(*B.ci(lambda r: np.nanmean(gl[r] < need[r]), m), pct=True)} |")
    md += ["", "(roadway / 1.07 m/s is the MUTCD pedestrian clearance distance at 3.5 ft/s: 25 s on the north crosswalk. With "
           "the Walk timing unknown it is a reference, not a definition of a late start.)"]

    # ---- 3. two-stage
    ms, rl = M.median_stop_cont_s.values, M.resume_label.values; ts = M.two_stage.values
    md += ["", "## 3. Two-stage crossings (longest continuous stop on the median >= 1 s)", "",
           "| crosswalk | share two-stage | median stop s | share, entered after X, before P | share, entered on P green | resumed on P green | resumed after X, before P | resumed after P, before X | resumed on X green |",
           "|---|---|---|---|---|---|---|---|---|"]
    J["two_stage"] = {}
    for cw in ["north", "south", "west"]:
        m = (M.crosswalk == cw).values
        e = [B.ci(lambda r: np.mean(ts[r]), m), B.ci(lambda r: np.median(ms[r][ts[r]]), m),
             B.ci(lambda r: np.mean(ts[r]), m & (lab == "after X, before P")), B.ci(lambda r: np.mean(ts[r]), m & (lab == "P green"))]
        res = [B.ci(share(rl, L), m & ts) for L in LABELS]
        J["two_stage"][cw] = {"share": e[0], "stop": e[1], "share_XtoP": e[2], "share_P": e[3], "resume": dict(zip(LABELS, res))}
        md.append(f"| {cw} | {fmt(*e[0], pct=True)} | {fmt(*e[1], nd=1)} | {fmt(*e[2], pct=True)} | {fmt(*e[3], pct=True)} | "
                  + " | ".join(fmt(*x, pct=True) for x in res) + " |")
    md += ["", f"(v1 summed all slow time on the median; {int((M.median_stop_s.fillna(0) >= 1).sum()):,} crossings met >= 1 s that way, "
           f"{int(ts.sum()):,} meet it as one continuous stop.)"]

    # ---- 4. where people are when the signal changes
    pz, xz = M.pend_zone.values, M.xon_zone.values
    zones = ["near lanes", "median", "far lanes", "roadway (no median)"]
    md += ["", "## 4. Where people are when the signal changes during their crossing", "",
           "P-green starters when both parallel through phases have ended (curb to curb):", "",
           "| crosswalk | P-green starters | P green ended during the crossing | of those: " + " | ".join(zones) + " |", "|---|---|---|" + "---|" * len(zones)]
    J["signal_change_zone"] = {}
    for cw in SIDES:
        m = ((M.crosswalk == cw) & (M.label == "P green")).values; mm = m & pd.notna(pz)
        cells = [B.ci(share(pz, z), mm) if (pz[mm] == z).any() else (np.nan,) * 3 for z in zones]
        J["signal_change_zone"][f"{cw}|P_end"] = {"n": int(mm.sum()), **dict(zip(zones, cells))}
        md.append(f"| {cw} | {m.sum():,} | {fmt(*B.ci(lambda r: np.mean(pd.notna(pz[r])), m), pct=True)} | "
                  + " | ".join(fmt(*e, pct=True) for e in cells) + " |")
    md += ["", "All crossings when X green begins:", "",
           "| crosswalk | X green began during the crossing | of those: " + " | ".join(zones) + " |", "|---|---|" + "---|" * len(zones)]
    for cw in SIDES:
        m = (M.crosswalk == cw).values; mm = m & pd.notna(xz)
        cells = [B.ci(share(xz, z), mm) if (xz[mm] == z).any() else (np.nan,) * 3 for z in zones]
        J["signal_change_zone"][f"{cw}|X_on"] = {"n": int(mm.sum()), **dict(zip(zones, cells))}
        md.append(f"| {cw} | {fmt(*B.ci(lambda r: np.mean(pd.notna(xz[r])), m), pct=True)} | " + " | ".join(fmt(*e, pct=True) for e in cells) + " |")

    # ---- 5. speed when a vehicle passes
    grid = np.arange(-4.0, 4.01, 0.2)
    PS_on = PS[PS.ped_on_road].reset_index(drop=True)
    prof = np.full((len(PS_on), len(grid)), np.nan)
    for q, p in enumerate(PS_on.itertuples()):
        tr = ep[p.episode_id]["traj"]; rel = tr[:, 0] - p.t_veh
        ok = (rel >= grid[0] - 0.3) & (rel <= grid[-1] + 0.3)
        if ok.sum() >= 5:
            prof[q] = np.interp(grid, rel[ok], tr[ok, 3], left=np.nan, right=np.nan)
    groups = {"vehicle passed first, gap 0-1.5 s": (PS_on.gap_s > 0) & (PS_on.gap_s < 1.5),
              "vehicle passed first, gap 1.5-3 s": (PS_on.gap_s >= 1.5) & (PS_on.gap_s < 3),
              "vehicle passed first, gap 3-10 s": (PS_on.gap_s >= 3),
              "pedestrian passed first, gap 0-3 s": (PS_on.gap_s < 0) & (PS_on.gap_s > -3)}
    Bp = Boot(PS_on.day.values, a.boot)
    i_b = (grid >= -3) & (grid <= -2); i_0 = np.abs(grid) < 0.11; i_a = (grid >= 1) & (grid <= 2); i_w = (grid >= -3.01) & (grid <= 1.01)
    md += ["", "## 5. Speed when a vehicle passes the pedestrian's path (pedestrian between the curbs)", "",
           "Profiles aligned on the moment the vehicle covers a point of the pedestrian's path (fig_speed_vehicle.png). "
           "Who went first is observed; whether anyone yielded on purpose is not.", "",
           "| group | passes | mean speed 3-2 s before m/s | at the pass | 1-2 s after | slowest point of the mean profile (-3..+1 s) |", "|---|---|---|---|---|---|"]
    J["speed_vehicle"] = {}; curves = {}
    for gname, gm in groups.items():
        gm = gm.values
        f = [lambda r: np.nanmean(prof[r][:, i_b]), lambda r: np.nanmean(prof[r][:, i_0]), lambda r: np.nanmean(prof[r][:, i_a]),
             lambda r: np.nanmin(np.nanmean(prof[r][:, i_w], 0))]
        e = [Bp.ci(fn, gm) for fn in f]; curves[gname] = Bp.ci_vec(prof, gm)
        md.append(f"| {gname} | {gm.sum():,} | " + " | ".join(fmt(*x) for x in e) + " |")
        J["speed_vehicle"][gname] = {"n": int(gm.sum()), "before_3_2s": e[0], "at": e[1], "after_1_2s": e[2], "slowest": e[3]}
    npass, mag, sr = M.n_pass.values, M.min_abs_gap.values, M.stop_on_road_s.values
    md += ["", "Crossing level: no vehicle pass within 10 s vs a pass under 1.5 s:", "",
           "| crosswalk | median speed, no pass | median speed, pass < 1.5 s | stopped >= 1 s in a lane (not median), no pass | same, pass < 1.5 s |",
           "|---|---|---|---|---|"]
    for cw in SIDES:
        m = (M.crosswalk == cw).values; m0 = m & (npass == 0); m1 = m & (mag < 1.5)
        md.append(f"| {cw} | {fmt(*B.ci(lambda r: np.median(spd[r]), m0))} | {fmt(*B.ci(lambda r: np.median(spd[r]), m1))} | "
                  f"{fmt(*B.ci(lambda r: np.mean(sr[r] >= 1), m0), pct=True)} | {fmt(*B.ci(lambda r: np.mean(sr[r] >= 1), m1), pct=True)} |")

    # ---- 6. near passes relative to exposure, with vehicle movement
    ag, gs_ = PS.gap_s.abs().values, PS.gap_s.values
    Bq = Boot(PS.day.values, a.boot)
    md += ["", "## 6. Near passes relative to exposure", "",
           "Per crossing, by the signal at entry: vehicle passes (within 10 s) per crossing, and share of crossings with a pass under 1.5 s.", "",
           "| crosswalk | entered on | crossings | passes per crossing | crossings with a pass < 1.5 s |", "|---|---|---|---|---|"]
    J["per_crossing"] = {}
    for cw in SIDES:
        for L in LABELS:
            m = ((M.crosswalk == cw) & (M.label == L)).values
            if m.sum() < 30:
                continue
            e1, e2 = B.ci(lambda r: np.mean(npass[r]), m), B.ci(lambda r: np.mean(mag[r] < 1.5), m)
            J["per_crossing"][f"{cw}|{L}"] = {"n": int(m.sum()), "passes": e1, "lt15": e2}
            md.append(f"| {cw} | {L} | {m.sum():,} | {fmt(*e1)} | {fmt(*e2, pct=True)} |")
    md += ["", "Per vehicle pass, by the signal when the vehicle passed and its movement (through / left / right from its own "
           "track; unknown = track too short to tell):", "",
           "| crosswalk | signal when the vehicle passed | movement | passes | share < 1.5 s | share < 3 s | vehicle first (of < 1.5 s) |",
           "|---|---|---|---|---|---|---|"]
    J["per_pass"] = {}
    for cw in SIDES:
        for L in LABELS:
            for mvn in ("through", "left", "right", "unknown"):
                m = ((PS.crosswalk == cw) & (PS.veh_label == L) & (PS.movement == mvn)).values
                if m.sum() < 50:
                    continue
                e1, e3 = Bq.ci(lambda r: np.mean(ag[r] < 1.5), m), Bq.ci(lambda r: np.mean(ag[r] < 3), m)
                vf = Bq.ci(lambda r: np.mean(gs_[r][ag[r] < 1.5] > 0) if (ag[r] < 1.5).any() else np.nan, m)
                J["per_pass"][f"{cw}|{L}|{mvn}"] = {"n": int(m.sum()), "lt15": e1, "lt3": e3, "veh_first": vf}
                md.append(f"| {cw} | {L} | {mvn} | {m.sum():,} | {fmt(*e1, pct=True)} | {fmt(*e3, pct=True)} | {fmt(*vf, pct=True)} |")
    near = PS[PS.gap_s.abs() < 1.5]
    md += ["", "Passes under 1.5 s by crosswalk and vehicle approach + movement (counts):", ""]
    for cw in SIDES:
        cnt = Counter(zip(near.approach[near.crosswalk == cw], near.movement[near.crosswalk == cw]))
        md.append(f"- {cw}: " + ", ".join(f"{a_} {m_} {n_}" for (a_, m_), n_ in cnt.most_common(6)))
    md += ["", "Vehicle classes in passes < 1.5 s: " + ", ".join(f"class {k}: {v}" for k, v in Counter(near.cls).most_common(6))]

    # ---- figures
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 4, figsize=(16, 3.6), sharey=True)
    for k, cw in enumerate(SIDES):
        m = (M.crosswalk == cw).values
        v = -M.to_P_s.values[m & (lab == "after X, before P")]; v = v[np.isfinite(v) & (v > -95)]
        ax[k].hist(v, bins=np.arange(-95, 0.01, 1), color="#4a6fa5", label="after X, before P")
        v = M.since_P_on_s.values[m & (lab == "P green")]; v = v[np.isfinite(v) & (v < 60)]
        ax[k].hist(v, bins=np.arange(0, 61, 1), color="#c05a3c", label="P green")
        ax[k].axvline(0, color="k", lw=0.8); ax[k].set_title(f"{cw}: entry (curb) vs onset of P green, s"); ax[k].set_xlim(-60, 60)
    ax[0].set_ylabel("complete crossings"); ax[0].legend(fontsize=7); fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_entry_timing.png"), dpi=130)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for gname, (e, lo, hi) in curves.items():
        ax.plot(grid, e, label=gname); ax.fill_between(grid, lo, hi, alpha=0.2)
    ax.axvline(0, color="k", lw=0.8); ax.set_xlabel("s relative to the vehicle covering the pedestrian's path")
    ax.set_ylabel("pedestrian speed m/s"); ax.legend(fontsize=8); fig.tight_layout()
    fig.savefig(os.path.join(out, "fig_speed_vehicle.png"), dpi=130)
    fig, ax = plt.subplots(figsize=(7, 4))
    for cw in SIDES:
        ax.hist(M.speed_median_ms[M.crosswalk == cw], bins=np.arange(0.4, 3.0, 0.05), histtype="step", label=cw)
    ax.set_xlabel("median speed on the roadway m/s"); ax.legend(); fig.tight_layout(); fig.savefig(os.path.join(out, "fig_speed.png"), dpi=130)
    md += ["", "Figures: fig_entry_timing.png (blue: entries after X, before P, by seconds to P green; red: entries on P green, by "
           "seconds since it began; entries after P, before X are not drawn), fig_speed_vehicle.png, fig_speed.png."]

    open(os.path.join(out, "behavior.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump(J, open(os.path.join(out, "behavior.json"), "w"), indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o))
    M.to_csv(os.path.join(out, "crossings_phase3.csv"), index=False)
    PS.to_csv(os.path.join(out, "vehicle_passes.csv"), index=False)
    print("\n".join(md)); print("->", out)


if __name__ == "__main__":
    main()
