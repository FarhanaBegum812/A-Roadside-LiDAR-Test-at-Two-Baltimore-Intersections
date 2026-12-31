"""January 2026 processed export -> traffic profile for the month and archive-format files for the drift fit.

  py -3.12 tools/livetwin/paper/january_convert.py            (after january_pilot.py passed: same pose, UTC timestamps)

Per exported day (see january_pilot.py for the export format):
  traffic   per local hour (America/New_York): observed frames (distinct timestamps), vehicle detections, mean vehicles
            per observed frame, new vehicle tracks. Per-object files cannot show empty frames, so "observed frames" is a
            lower bound on recording coverage and is reported next to every count.
  drift     the frames of the drift window (local 10:00-14:00, the window drift_archive.py uses) written as 5-minute CSV
            files in the CAV-team archive format (file names in local time), with the signal state of phases 1-8 at each
            frame from phaseChange.csv (codes 1/2/3 = G/Y/R; code 0 = unknown, so the phase is left out at that time).
            Output folder: tools/livetwin/analysis/jan2026/2026-01/ (not in git).
Amendment 2026-12-02 (paper plan 9): a run on selected days (test run) writes january_traffic_test.json / .md and
never overwrites the month's results; the weekday comes from the folder's date, which diagnostics D8 found to be the
local (America/New_York) day, and the share of detections whose local date differs from the folder date is reported;
hours with no observed frame are left out of means instead of counted as 0; detections per 36 000 ticks (the hour's
0.1-s ticks) are given beside vehicles per observed frame; phase states are computed once per distinct frame time with
the phase number cast to int; entries of the source folder that are not day folders are ignored.
Outputs: paper/results/january_traffic.json, january_traffic.md
"""
import csv
import json
import glob
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402
from january_pilot import SRC, VEH_CODES  # noqa: E402

OUT = os.path.join(C.LT, "analysis", "jan2026", "2026-01")
WINDOW = (10, 14)
STATE = {1: "G", 2: "Y", 3: "R"}
from livetwin.sites import private  # noqa: E402
NAME = "{} - " + str(private("archive_udid")) + ".csv"                       # archive file name pattern; id in site_private.json


def load_tracks(day):
    parts = []
    for f in glob.glob(os.path.join(SRC, day, "frame", "*", "*.csv")):
        try:
            parts.append(pd.read_csv(f, header=None, usecols=[0, 1, 2, 3, 4, 5, 6, 7],
                                     names=["time", "id", "rotation", "centerx", "centery", "width", "length", "classtype"], dtype={"id": str, "classtype": str, "time": str}))
        except (pd.errors.EmptyDataError, ValueError):
            continue
    d = pd.concat(parts, ignore_index=True)
    d["classtype"] = d["classtype"].str.strip(); d["t"] = C._epoch(d["time"] + "Z")
    return d.sort_values(["t", "id"], kind="stable").reset_index(drop=True)


def phase_columns(day, frame_t):
    """green / yellow / red phase lists ('1-5' style) at each frame time; unknown (code 0) phases left out"""
    p = pd.read_csv(os.path.join(SRC, day, "phaseChange", "phaseChange.csv"), header=None, names=["time", "phase", "state", "time2"], dtype={"time": str})
    p = p[(p["phase"] >= 1) & (p["phase"] <= 8)].copy(); p["t"] = C._epoch(p["time"] + "Z"); p["phase"] = p["phase"].astype(int)
    ut, inv = np.unique(frame_t, return_inverse=True)                         # once per distinct frame time
    ft = pd.DataFrame({"t": ut})
    cols = {k: [[] for _ in range(len(ft))] for k in "GYR"}
    for ph, g in p.sort_values("t").groupby("phase"):
        m = pd.merge_asof(ft, g[["t", "state"]], on="t", direction="backward")
        for i, s in enumerate(m["state"].to_numpy()):
            if s == s and int(s) in STATE:
                cols[STATE[int(s)]][i].append(str(ph))
    joined = {k: ["-".join(x) for x in cols[k]] for k in "GYR"}
    return {k: [joined[k][i] for i in inv] for k in "GYR"}


def main():
    os.makedirs(OUT, exist_ok=True)
    def is_day(s):
        try: pd.to_datetime(s, format="%B-%d-%Y"); return os.path.isdir(os.path.join(SRC, s))
        except ValueError: return False
    days = sorted((s for s in os.listdir(SRC) if is_day(s)), key=lambda s: pd.to_datetime(s, format="%B-%d-%Y"))
    test = len(sys.argv) > 1 and sys.argv[1:] != ["--md-only"]
    if test: days = [x for x in days if x in sys.argv[1:]]                     # e.g. January-15-2026 (test run)
    suffix = "_test" if test else ""
    traffic = {}; t0 = time.time()
    if sys.argv[1:] == ["--md-only"]:                                          # rebuild the tables from january_traffic.json
        traffic = json.load(open(os.path.join(C.RESULTS, "january_traffic.json")))["days"]; days = []; suffix = ""
    for day in days:
        date = pd.to_datetime(day, format="%B-%d-%Y")
        d = load_tracks(day)
        loc = pd.to_datetime(d["t"], unit="s", utc=True).dt.tz_convert("America/New_York")
        d["hour"] = loc.dt.hour.to_numpy(); d["local"] = loc.dt.strftime("%Y-%m-%d %H:%M").to_numpy()
        veh = d["classtype"].isin(VEH_CODES)
        rows = []
        first = d[veh].groupby("id")["t"].min(); fh = pd.to_datetime(first, unit="s", utc=True).dt.tz_convert("America/New_York").dt.hour
        for h in range(24):
            sel = d["hour"] == h; frames = int(d.loc[sel, "t"].nunique()); vd = int((sel & veh).sum())
            rows.append({"hour": h, "observed_frames": frames, "observed_pct": round(100 * frames / 36000, 1), "vehicle_detections": vd,
                         "vehicle_detections_per_36000_ticks": round(vd / 36000, 3),
                         "vehicles_per_observed_frame": round(vd / frames, 2) if frames else None, "new_vehicle_tracks": int((fh == h).sum())})
        other = float((loc.dt.strftime("%Y-%m-%d") != date.strftime("%Y-%m-%d")).mean())
        traffic[date.strftime("%Y-%m-%d")] = {"weekday": date.day_name(), "hours": rows, "detections": int(len(d)), "tracks": int(d["id"].nunique()),
                                              "share_outside_folder_local_date": round(other, 5)}
        # drift window -> archive-format 5-minute files
        w = d[(d["hour"] >= WINDOW[0]) & (d["hour"] < WINDOW[1])].copy()
        if len(w):
            ph = phase_columns(day, w["t"].to_numpy()); w["green"], w["yellow"], w["red"] = ph["G"], ph["Y"], ph["R"]
            loc5 = pd.to_datetime(w["t"], unit="s", utc=True).dt.tz_convert("America/New_York").dt.floor("5min").dt.strftime("%Y-%m-%d %H-%M")
            for name, g in w.groupby(loc5.to_numpy()):
                g[["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype", "green", "yellow", "red"]].to_csv(
                    os.path.join(OUT, NAME.format(name)), index=False, quoting=csv.QUOTE_MINIMAL)
        print(f"{day}: {len(d)} detections, {traffic[date.strftime('%Y-%m-%d')]['tracks']} tracks, window rows {len(w)}  ({time.time() - t0:.0f} s)", flush=True)
    if days: C.save(f"january_traffic{suffix}.json", {"source": SRC, "drift_window_local_h": WINDOW, "days": traffic,
                                    "definitions": {"observed_frames": "distinct timestamps with at least one detection (lower bound on coverage: per-object files cannot show empty frames)",
                                                    "vehicles_per_observed_frame": "vehicle detections / observed frames", "vehicle classes": sorted(VEH_CODES)}})
    # weekday x hour summary (mean vehicles per observed frame)
    tab = pd.DataFrame([{"day": k, "weekday": v["weekday"], **r} for k, v in traffic.items() for r in v["hours"]])
    tab["weekend"] = tab["weekday"].isin(["Saturday", "Sunday"])
    piv = tab.groupby(["weekend", "hour"]).agg(v=("vehicles_per_observed_frame", "median"), cov=("observed_pct", "median"), new=("new_vehicle_tracks", "median")).reset_index()
    md = ["# January 2026 traffic profile (vendor export, archive sensor unit)", "",
          "Median over days of: vehicles per observed frame / observed frames (% of 0.1-s ticks, a lower bound on coverage) / new vehicle tracks per hour.", "",
          "| local hour | weekday vehicles/frame | weekday coverage (%) | weekday new tracks | weekend vehicles/frame | weekend coverage (%) | weekend new tracks |", "|---|---|---|---|---|---|---|"]
    def cell(we, h):
        r = piv[(piv.weekend == we) & (piv.hour == h)]
        return "- | - | -" if r.empty else f"{r.iloc[0].v:.2f} | {r.iloc[0]['cov']:.1f} | {r.iloc[0]['new']:.0f}"
    for h in range(24):
        md.append(f"| {h} | {cell(False, h)} | {cell(True, h)} |")
    md += ["", "| day | weekday | tracks | 15:00-18:00 vehicles/frame (mean of hours) | 15:00-18:00 coverage (%) |", "|---|---|---|---|---|"]
    for k, v in traffic.items():
        hh = [r for r in v["hours"] if 15 <= r["hour"] < 18]
        vals = [r["vehicles_per_observed_frame"] for r in hh if r["vehicles_per_observed_frame"] is not None]   # no observed frame: left out
        md.append(f"| {k} | {v['weekday']} | {v['tracks']} | {(f'{np.mean(vals):.2f}' if vals else '-')} | {np.mean([r['observed_pct'] for r in hh]):.1f} |")
    C.save_md(f"january_traffic{suffix}.md", md)
    print("\n".join(md[:30]))


if __name__ == "__main__":
    main()
