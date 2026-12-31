"""January 2026 processed export: one-day pilot before converting the month.

  py -3.12 tools/livetwin/paper/january_pilot.py [--day January-15-2026] [--ref-day 2025-12-10]

Source: "Lidar Data_Processed" (vendor export): per day frame/<class>/<object id>.csv (no header: timestamp, id, rotation,
centerx, centery, width, length, classType, speed, centerZ, height, accuracy), the same tracks with corner lat/lon under
frame_latitude_longitude/, phaseChange/phaseChange.csv and occupancyChange/occupancyChange.csv (no header: time, number,
state, second time).

Checks
  coverage     observed 0.1-s ticks (a tick is observed if any object has a detection in it) per local hour. Per-object
               files cannot tell an empty scene from a missing frame, so this is a lower bound on recording coverage
  pose         vehicle-position footprint in the sensor frame compared with a reference day of the Nov-Dec 2025 archive
               (archive sensor unit): correlation of the two occupancy grids, and the rotation (-10..10 deg) that maximises it.
               Same pose: best rotation near 0 and a high correlation
  time         independent check of the timestamp convention: hourly vehicle counts of the pilot day against the
               reference day, whose timestamps are known UTC (the archive's file names are local time); the clock shift
               (-6..+6 h) that best aligns the two daily profiles should be 0 h if the export is UTC
  state 0      phaseChange state codes: 1/2/3 = green/yellow/red as in the live feed; how often code 0 occurs, for which
               phases and for how long, so its meaning can be judged (kept as unknown until verified)
Amendment 2026-12-02 (paper plan 9; post hoc, the checks above are unchanged):
  heading      box rotation against the direction of travel of moving vehicles (moved > 2 m over 10 detections),
               folded to +-90 deg, for the pilot day and the reference day (a wrong rotation convention shows as ~90 deg)
  baseline     footprint correlation between the reference day and a second archive day (BASELINE_DAY), so "high" has a
               scale: the pilot's correlation is read against archive-versus-archive
  skipped      per-object files that could not be read are counted
  classes      vehicle classes come from sites.VEHICLE (they were copied)
Output: paper/results/january_pilot.json, january_pilot.md
"""
import argparse
import collections
import glob
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
from livetwin.sites import VEHICLE  # noqa: E402

SRC = os.environ.get("PEDMODEL_JAN_SRC", os.path.join(os.path.expanduser("~"), "Desktop", "Lidar Data_Processed"))
ARCHIVE = os.environ.get("PEDMODEL_ARCHIVE", os.path.join(os.path.expanduser("~"), "Desktop", "November & December Data"))
VEH_CODES = set(VEHICLE)
BASELINE_DAY = "2025-12-11"
SKIPPED = {"files": 0}
GRID = np.arange(-60, 60.5, 1.0)                                               # m, sensor frame


def load_day(day):
    """all detections of one exported day -> DataFrame(t, id, cx, cy, rot, cls)"""
    parts = []
    for f in glob.glob(os.path.join(SRC, day, "frame", "*", "*.csv")):
        try:
            d = pd.read_csv(f, header=None, usecols=[0, 1, 2, 3, 4, 7], names=["time", "id", "rot", "cx", "cy", "cls"], dtype={"cls": str, "id": str})
        except (pd.errors.EmptyDataError, ValueError):
            SKIPPED["files"] += 1; continue
        parts.append(d)
    d = pd.concat(parts, ignore_index=True)
    d["t"] = C._epoch(d["time"].astype(str) + "Z"); d["cls"] = d["cls"].str.strip()
    return d


def load_archive_day(day):
    files = sorted(glob.glob(os.path.join(ARCHIVE, day[:7], f"{day} *.csv")))
    parts = [pd.read_csv(f, usecols=["time", "id", "centerx", "centery", "rotation", "classtype"], dtype={"classtype": str, "id": str}) for f in files]
    d = pd.concat(parts, ignore_index=True).dropna(subset=["id"])
    d = d.rename(columns={"centerx": "cx", "centery": "cy", "rotation": "rot", "classtype": "cls"})
    d["t"] = C._epoch(d["time"]); d["cls"] = d["cls"].astype(str).str.strip()
    return d


def grid(d):
    v = d[d["cls"].isin(VEH_CODES)]
    h, _, _ = np.histogram2d(v["cx"], v["cy"], bins=[GRID, GRID]); h = np.log1p(h)
    return (h - h.mean()) / (h.std() + 1e-9)


def rotate(d, deg):
    r = np.radians(deg); c, s = np.cos(r), np.sin(r)
    e = d.copy(); e["cx"], e["cy"] = c * d["cx"] - s * d["cy"], s * d["cx"] + c * d["cy"]; return e


def hourly(d, shift_h=0):
    """vehicle tracks by local hour of their first detection (clock shifted by shift_h)"""
    h = pd.to_datetime(d[d["cls"].isin(VEH_CODES)].groupby("id")["t"].min() + shift_h * 3600, unit="s", utc=True).dt.tz_convert("America/New_York").dt.hour
    return np.bincount(h, minlength=24).astype(float)


def heading_check(d):
    """median |box rotation - travel direction| (deg, folded to +-90) of moving vehicles; the box points along
    (cos rot, -sin rot) in the sensor frame (sites.Site.yaw)"""
    v = d[d["cls"].isin(VEH_CODES)].sort_values(["id", "t"]); g = v.groupby("id")
    dx = v["cx"] - g["cx"].shift(10); dy = v["cy"] - g["cy"].shift(10)
    mv = np.hypot(dx, dy) > 2.0
    trav = np.degrees(np.arctan2(dy[mv], dx[mv])); box = np.degrees(-v.loc[mv, "rot"])
    diff = (trav - box + 90) % 180 - 90
    return {"samples": int(mv.sum()), "median_abs_deg": round(float(np.median(np.abs(diff))), 2) if mv.any() else None,
            "p90_abs_deg": round(float(np.percentile(np.abs(diff), 90)), 2) if mv.any() else None}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--day", default="January-15-2026"); ap.add_argument("--ref-day", default="2025-12-10"); a = ap.parse_args()
    print(f"loading {a.day} ...", flush=True); d = load_day(a.day)
    print(f"  {len(d)} detections, {d['id'].nunique()} tracks; loading reference {a.ref_day} ...", flush=True); r = load_archive_day(a.ref_day)
    out = {"day": a.day, "reference_day": a.ref_day, "detections": int(len(d)), "tracks": int(d["id"].nunique())}
    # coverage per local hour
    ticks = np.unique(np.round(d["t"].to_numpy() * 10).astype(np.int64))
    hrs = pd.to_datetime(ticks / 10, unit="s", utc=True).tz_convert("America/New_York").hour
    cov = (np.bincount(hrs, minlength=24) / 36000 * 100).round(1)
    out["coverage_pct_by_local_hour"] = cov.tolist(); out["coverage_pct_day"] = round(float(len(ticks) / 864000 * 100), 1)
    # pose
    gr = grid(r); best = max(((float(np.mean(grid(rotate(d, a_)) * gr)), a_) for a_ in np.arange(-10, 10.01, 0.5)))
    out["pose"] = {"correlation_at_0deg": round(float(np.mean(grid(d) * gr)), 3), "best_rotation_deg": float(best[1]), "best_correlation": round(best[0], 3)}
    print(f"loading baseline archive day {BASELINE_DAY} ...", flush=True); r2 = load_archive_day(BASELINE_DAY)
    out["pose"]["archive_vs_archive_correlation"] = round(float(np.mean(grid(r2) * gr)), 3); out["pose"]["baseline_day"] = BASELINE_DAY
    out["heading"] = {"pilot": heading_check(d), "reference": heading_check(r)}
    out["skipped_files"] = SKIPPED["files"]
    # time convention
    pr = hourly(r); prof = [(float(np.corrcoef(hourly(d, s), pr)[0, 1]), s) for s in range(-6, 7)]
    out["time"] = {"best_shift_h": max(prof)[1], "correlation_by_shift": {s: round(c, 3) for c, s in prof},
                   "vehicle_tracks_by_local_hour": hourly(d).astype(int).tolist(), "reference_by_local_hour": pr.astype(int).tolist()}
    # phase state codes
    ph = pd.read_csv(os.path.join(SRC, a.day, "phaseChange", "phaseChange.csv"), header=None, names=["time", "phase", "state", "time2"])
    ph["t"] = C._epoch(ph["time"].astype(str) + "Z"); ph = ph.sort_values(["phase", "t"])
    ph["dur"] = ph.groupby("phase")["t"].shift(-1) - ph["t"]
    st = ph.groupby("state").agg(events=("t", "size"), phases=("phase", lambda s: sorted(s.unique().tolist())), median_duration_s=("dur", "median"))
    out["phase_states"] = {int(k): {"events": int(v.events), "phases": v.phases, "median_duration_s": round(float(v.median_duration_s), 1)} for k, v in st.iterrows()}
    nxt = ph.groupby("phase")["state"].shift(-1); prv = ph.groupby("phase")["state"].shift(1)
    z = ph["state"] == 0
    out["state0_context"] = {"followed_by": collections.Counter(nxt[z].dropna().astype(int)).most_common(4),
                             "preceded_by": collections.Counter(prv[z].dropna().astype(int)).most_common(4)}
    C.save("january_pilot.json", out)
    md = [f"# January pilot: {a.day} (reference {a.ref_day}, Nov-Dec 2025 archive)", "",
          f"Detections {out['detections']}, tracks {out['tracks']}. Observed 0.1-s ticks: {out['coverage_pct_day']} % of the day (lower bound on coverage).", "",
          f"Pose: footprint correlation {out['pose']['correlation_at_0deg']} at 0 deg; best {out['pose']['best_correlation']} at {out['pose']['best_rotation_deg']} deg "
          f"(archive {a.ref_day} vs archive {BASELINE_DAY}: {out['pose']['archive_vs_archive_correlation']}).",
          f"Heading: box rotation vs direction of travel, median |difference| {out['heading']['pilot']['median_abs_deg']} deg on the pilot day, "
          f"{out['heading']['reference']['median_abs_deg']} deg on the reference day. Unreadable per-object files skipped: {out['skipped_files']}.",
          f"Time: best clock shift against the UTC reference profile = {out['time']['best_shift_h']} h (0 h = the export is UTC).", "",
          "| local hour | " + " | ".join(str(h) for h in range(24)) + " |", "|---|" + "---|" * 24,
          "| coverage (%) | " + " | ".join(str(x) for x in cov) + " |",
          "| vehicle tracks | " + " | ".join(str(x) for x in out["time"]["vehicle_tracks_by_local_hour"]) + " |",
          "| reference tracks | " + " | ".join(str(x) for x in out["time"]["reference_by_local_hour"]) + " |", "",
          "| phase state code | events | phases | median duration (s) |", "|---|---|---|---|"]
    md += [f"| {k} | {v['events']} | {v['phases']} | {v['median_duration_s']} |" for k, v in out["phase_states"].items()]
    md += ["", f"State 0 followed by {out['state0_context']['followed_by']}, preceded by {out['state0_context']['preceded_by']} (codes; 1 G, 2 Y, 3 R)."]
    C.save_md("january_pilot.md", md)
    print("\n".join(md))


if __name__ == "__main__":
    main()
