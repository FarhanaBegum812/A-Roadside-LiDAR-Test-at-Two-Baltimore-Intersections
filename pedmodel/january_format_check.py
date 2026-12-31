"""January format checks before the locked run (PROTOCOL "Phase 6 rules"): VEHICLES AND SIGNALS ONLY; no pedestrian
row is used in any number printed or written (pedestrian rows are dropped right after reading).

  py -3.12 pedmodel/january_format_check.py

Vehicles (classes in archive.VEH), January converted files vs the development archive, one week each
(Jan 12-18 2026, Mon-Sun; Nov 10-16 2025, Mon-Sun):
  sample intervals within tracks (share ~0.1 s / ~0.2 s / longer), frame gaps > 1 s between vehicle timestamps in
  07-19 h, track duration and the share of tracks shorter than 1 s, tracks with an internal gap > 5 s (ID reuse /
  breaks), position jitter (median |second difference| of the centre at consecutive samples), rotation convention
  (median |rotation - direction of motion| for vehicles moving > 3 m/s), car (class 2) width and length.
Signals (all January days from phaseChange.csv, mapped as january_convert.phase_columns does; development from the
trajectory cache): phases 1-8 present per day, share of time a phase is unknown (code 0), P green (4 and 8 green)
durations, red length (P green end to next P green start; the frozen R = 86.0 s stays either way).
Class codes: whether every class code in the converted files is one the pipeline knows, and whether the export's
Pedestrian folder carries only pedestrian codes (yes/no only).
Output: _jan2026/format_check.md
"""
import glob
import math
import os
import sys
from datetime import date, timedelta

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "livetwin", "paper"))
import archive as A  # noqa: E402
import common as C  # noqa: E402
import ped_tracks_archive as T  # noqa: E402
from january_pilot import SRC  # noqa: E402

JAN = os.path.join(HERE, "_jan2026", "2026-01")
COLS = ["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype"]
VEH = {str(c) for c in A.VEH}
KNOWN = {str(c) for c in A.VEH | A.PED | A.CYC}


def week(d0):
    return [(d0 + timedelta(days=i)).isoformat() for i in range(7)]


def read_vehicles(files):
    parts, codes = [], set()
    for f in files:
        d = pd.read_csv(f, usecols=COLS, dtype={"id": str, "classtype": str, "time": str})
        d["classtype"] = d["classtype"].astype(str).str.strip(); codes |= set(d["classtype"].unique())
        parts.append(d[d["classtype"].isin(VEH)])                     # pedestrian and other rows dropped here
    v = pd.concat(parts, ignore_index=True)
    v["t"] = A.epoch(v["time"]); return v.sort_values(["id", "t"], kind="stable").reset_index(drop=True), codes


def wrap(a):
    return (a + np.pi) % (2 * np.pi) - np.pi


def vehicle_stats(v):
    g = v.groupby("id", sort=False)
    dt = g["t"].diff(); same = dt.notna()
    d = dt[same]
    dur = g["t"].agg(lambda s: s.iloc[-1] - s.iloc[0])
    gap5 = (dt > 5.0).groupby(v["id"]).any()
    dx, dy = g["centerx"].diff(), g["centery"].diff()
    ddx, ddy = dx.groupby(v["id"]).diff(), dy.groupby(v["id"]).diff()
    jit = np.hypot(ddx, ddy).dropna()
    sp = np.hypot(dx, dy) / dt
    m = same & (sp > 3.0) & (dt < 0.3)
    mot = np.arctan2(dy[m], dx[m]); rot = v.loc[m, "rotation"].astype(float)
    lt = pd.to_datetime(v["t"], unit="s", utc=True).dt.tz_convert("America/New_York"); hrs = lt.dt.hour
    day_m = (hrs >= 7) & (hrs < 19); n_gap = 0; n_hours = 0
    for _, tt in v.loc[day_m, "t"].groupby(lt[day_m].dt.date):          # gaps within each local day only
        ft = np.sort(tt.unique()); n_gap += int(np.sum(np.diff(ft) > 1.0)); n_hours += 12
    car = v[v["classtype"] == "2"].groupby("id")[["width", "length"]].median()
    return {"tracks": int(len(dur)), "dt ~0.1 s": float(np.mean(np.abs(d - 0.1) < 0.03)), "dt ~0.2 s": float(np.mean(np.abs(d - 0.2) < 0.03)),
            "dt > 0.25 s": float(np.mean(d > 0.25)), "frame gaps > 1 s per hour (07-19 h, within each day)": float(n_gap / max(n_hours, 1)),
            "track duration median s": float(dur.median()), "tracks < 1 s": float(np.mean(dur < 1.0)), "tracks with an internal gap > 5 s": float(gap5.mean()),
            "position jitter median m": float(jit.median()), "rotation - motion, median |deg|": float(np.degrees(np.median(np.abs(wrap(rot - mot))))),
            "rotation - motion + 90 deg, median |deg|": float(np.degrees(np.median(np.abs(wrap(rot - mot + np.pi / 2))))),
            "rotation range": f"{rot.min():.2f} .. {rot.max():.2f}", "car width median m": float(car.width.median()), "car length median m": float(car.length.median())}


def jan_signals():
    rows = []
    for day in sorted(os.listdir(SRC), key=lambda s: pd.to_datetime(s, format="%B-%d-%Y")):
        p = pd.read_csv(os.path.join(SRC, day, "phaseChange", "phaseChange.csv"), header=None, names=["time", "phase", "state", "time2"], dtype={"time": str})
        p = p[(p.phase >= 1) & (p.phase <= 8)].copy(); p["t"] = C._epoch(p["time"] + "Z"); p = p.sort_values("t")
        present = sorted(p.phase.unique().tolist())
        cur, last_t, unk, tot, sig = {}, None, 0.0, 0.0, []
        for t, ph, st in zip(p.t, p.phase, p.state):
            if last_t is not None:
                span = t - last_t; tot += span; unk += span * any(cur.get(k, 0) == 0 for k in range(1, 9))
            cur[int(ph)] = int(st); last_t = t
            sig.append((t, "-".join(str(k) for k in sorted(cur) if cur[k] == 1)))
        rows.append({"day": day, "phases present": present, "unknown share": unk / tot if tot else np.nan, "sig": sig})
    return rows


def p_intervals(sig):
    t = np.array([s[0] for s in sig]); pg = np.array([{"4", "8"} <= set(s[1].split("-")) for s in sig])
    on = t[1:][~pg[:-1] & pg[1:]]; off = t[1:][pg[:-1] & ~pg[1:]]
    j = np.searchsorted(off, on); ok = j < len(off); green = off[j[ok]] - on[ok]
    k = np.searchsorted(on, off); ok2 = k < len(on); red = on[k[ok2]] - off[ok2]
    return green[green < 300], red[red < 300]


def q(x):
    x = np.asarray(x)
    return f"{np.median(x):.1f} ({np.quantile(x, .1):.1f}, {np.quantile(x, .9):.1f}), n {len(x)}" if len(x) else "-"


def main():
    jd, dd = week(date(2026, 1, 12)), week(date(2025, 11, 10))
    jf = [f for f in sorted(glob.glob(os.path.join(JAN, "*.csv"))) if os.path.basename(f)[:10] in jd]
    df = [f for f in A.dev_files() if os.path.basename(f)[:10] in dd]
    vj, cj = read_vehicles(jf); vd, cdv = read_vehicles(df)
    sj, sd = vehicle_stats(vj), vehicle_stats(vd)
    md = ["# January format checks (vehicles and signals only; no pedestrian statistic)", "",
          f"Vehicles: January {jd[0]}..{jd[-1]} ({len(jf)} files) vs development {dd[0]}..{dd[-1]} ({len(df)} files).", "",
          "| vehicle measure | January | development |", "|---|---|---|"]
    for k in sj:
        a, b = sj[k], sd[k]
        md.append(f"| {k} | {a:.3f} | {b:.3f} |" if isinstance(a, float) else f"| {k} | {a} | {b} |")
    md += ["", f"Class codes in the January files all known to the pipeline: {'yes' if cj <= KNOWN else 'NO: ' + str(sorted(cj - KNOWN))}; "
           f"development: {'yes' if cdv <= KNOWN else 'NO: ' + str(sorted(cdv - KNOWN))}."]
    pf = sorted(glob.glob(os.path.join(SRC, "January-15-2026", "frame", "Pedestrian", "*.csv")))[:200]
    pc = set()
    for f in pf:
        try:
            pc |= set(pd.read_csv(f, header=None, usecols=[7], dtype=str)[7].str.strip().unique())
        except (pd.errors.EmptyDataError, ValueError):
            pass
    md.append(f"Export Pedestrian folder (Jan 15, first 200 files): codes all in the pipeline's pedestrian set: "
              f"{'yes' if pc and pc <= {str(c) for c in A.PED} else 'NO'}.")
    S = jan_signals(); sig_dev, _ = T.load_all()
    gd, rd = p_intervals(sig_dev); gj = np.concatenate([p_intervals(r["sig"])[0] for r in S]); rj = np.concatenate([p_intervals(r["sig"])[1] for r in S])
    md += ["", "Signals:", "", "| | January (all days) | development |", "|---|---|---|",
           f"| P green duration s, median (p10, p90) | {q(gj)} | {q(gd)} |", f"| red length s, median (p10, p90) | {q(rj)} | {q(rd)} |",
           f"| days with phases 1-8 all present | {sum(r['phases present'] == list(range(1, 9)) for r in S)} of {len(S)} | |",
           f"| share of time with a phase unknown (code 0), median over days | {np.median([r['unknown share'] for r in S]):.3f} | |"]
    bad = [r["day"] for r in S if r["phases present"] != list(range(1, 9))]
    if bad:
        md.append(f"| days missing a phase | {', '.join(bad)} | |")
    md += ["", "Pose: checked on Jan 15 by `livetwin/paper/january_pilot.py` (same pose as the archive; clock UTC)."]
    NL = chr(10); open(os.path.join(HERE, "_jan2026", "format_check.md"), "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md))


if __name__ == "__main__":
    main()
