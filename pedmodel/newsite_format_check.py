"""Format, signal and vehicle checks for candidate test sites (33rd Street, Argonne). VEHICLES AND SIGNALS ONLY:
pedestrian rows are dropped right after reading; the only pedestrian output is whether the class occurs (yes/no).

  py -3.12 pedmodel/newsite_format_check.py

Signals (every frame of Nov 10-16 2025, Mon-Sun; first row per timestamp): phases seen in each column, share of frames
with no signal at all, frames where a phase seen that day is in no column (transition frames), changes of the green /
yellow sets, daytime (07-19 h) holds without any change > 120 s, green interval length per phase, cycle length (time
between successive green starts of the most frequent phase).
Vehicles (Nov 12, all hours): frame interval, frame gaps > 1 s per hour (07-19 h), class codes, car (class 2) size,
vehicle position extent (for the site definition).
Output: output/newsite_format_check.md
"""
import glob
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402

SITES = {"33rd Street": os.path.expanduser(r"~/Desktop/33rd Street/2025-11"), "Argonne": os.path.expanduser(r"~/Desktop/Argonne/2025-11")}
WEEK = [f"2025-11-{d:02d}" for d in range(10, 17)]
VEH = {str(c) for c in A.VEH}; PED = {str(c) for c in A.PED}; KNOWN = {str(c) for c in A.VEH | A.PED | A.CYC}
TZ = "America/New_York"


def sig_file(f):
    d = pd.read_csv(f, usecols=["time", "green", "yellow", "red"], dtype=str, keep_default_na=False)
    return d.drop_duplicates("time")


def ph(s):
    return frozenset(p for p in str(s).split("-") if p.strip())


def signals(files):
    with Pool(8) as pool:
        d = pd.concat(pool.map(sig_file, files), ignore_index=True)
    d["t"] = A.epoch(d.time); d = d.sort_values("t").drop_duplicates("t").reset_index(drop=True)
    G, Y, Rr = [ph(x) for x in d.green], [ph(x) for x in d.yellow], [ph(x) for x in d.red]
    seen = set().union(*G, *Y, *Rr)
    blank = np.array([not (g or y or r) for g, y, r in zip(G, Y, Rr)])
    missing = np.array([bool(seen - (g | y | r)) and not b for g, y, r, b in zip(G, Y, Rr, blank)])
    t = d.t.to_numpy(); st = [(g, y) for g, y in zip(G, Y)]
    ch = np.r_[True, np.array([st[i] != st[i - 1] for i in range(1, len(st))], bool)] & ~blank
    tc = t[ch]; gaps = np.diff(tc); lt = pd.to_datetime(tc[:-1], unit="s", utc=True).tz_convert(TZ); day = (lt.hour >= 7) & (lt.hour < 19)
    out = {"frames": len(d), "phases seen": sorted(seen, key=int), "share of frames with no signal": float(blank.mean()),
           "share of frames with a seen phase in no column": float(missing.mean()),
           "daytime holds > 120 s without any change": int((day & (gaps > 120)).sum()), "longest daytime hold s": float(gaps[day].max()) if day.any() else 0.0}
    grn = {}
    for p in sorted(seen, key=int):
        on = np.array([p in g for g in G]) & ~blank
        st_ = t[1:][~on[:-1] & on[1:]]; en = t[1:][on[:-1] & ~on[1:]]
        j = np.searchsorted(en, st_); ok = j < len(en); dur = en[j[ok]] - st_[ok]; dur = dur[dur < 300]
        grn[p] = (len(st_), float(np.median(dur)) if len(dur) else np.nan, float(np.median(np.diff(st_))) if len(st_) > 1 else np.nan)
    out["green per phase: starts, median green s, median start-to-start s"] = {p: f"{n}, {g:.1f}, {c:.1f}" for p, (n, g, c) in grn.items()}
    return out


def veh_file(f):
    d = pd.read_csv(f, usecols=["time", "id", "centerx", "centery", "width", "length", "classtype"], dtype={"id": str, "classtype": str, "time": str})
    d["classtype"] = d.classtype.str.strip(); codes = set(d.classtype.unique())
    return d[d.classtype.isin(VEH)], codes


def vehicles(files):
    with Pool(8) as pool:
        r = pool.map(veh_file, files)
    v = pd.concat([x[0] for x in r], ignore_index=True); codes = set().union(*[x[1] for x in r])
    v["t"] = A.epoch(v.time); ft = np.sort(v.t.unique()); dt = np.diff(ft)
    lt = pd.to_datetime(ft[:-1], unit="s", utc=True).tz_convert(TZ); day = (lt.hour >= 7) & (lt.hour < 19)
    car = v[v.classtype == "2"].groupby("id")[["width", "length"]].median()
    return {"vehicle frames": len(ft), "median frame interval s": float(np.median(dt)), "share of intervals ~0.1 s": float(np.mean(np.abs(dt - 0.1) < 0.03)),
            "frame gaps > 1 s per daytime hour": float(np.sum(day & (dt > 1.0)) / 12), "class codes all known to the pipeline": codes <= KNOWN,
            "unknown class codes": sorted(codes - KNOWN), "pedestrian class present": bool(codes & PED),
            "car width / length median m": f"{car.width.median():.2f} / {car.length.median():.2f}",
            "vehicle x range m (p1, p99)": f"{v.centerx.quantile(.01):.0f} .. {v.centerx.quantile(.99):.0f}",
            "vehicle y range m (p1, p99)": f"{v.centery.quantile(.01):.0f} .. {v.centery.quantile(.99):.0f}"}


def main():
    md = ["# Candidate test sites: format, signal and vehicle checks (no pedestrian statistic)", ""]
    for name, root in SITES.items():
        files = sorted(glob.glob(os.path.join(root, "*.csv")))
        wk = [f for f in files if os.path.basename(f)[:10] in WEEK]; d12 = [f for f in files if os.path.basename(f).startswith("2025-11-12")]
        print(name, len(files), "files", flush=True)
        S = signals(wk); V = vehicles(d12)
        md += [f"## {name} (sensor {os.path.basename(files[0]).split(' - ')[1][:-4]}; {len(files)} files, Nov 1-30 2025)", "", "Signals, Nov 10-16:", ""]
        md += [f"- {k}: {v}" for k, v in S.items()] + ["", "Vehicles, Nov 12:", ""] + [f"- {k}: {v}" for k, v in V.items()] + [""]
        print("\n".join(md[-(len(S) + len(V) + 6):]), flush=True)
    open(os.path.join(HERE, "output", "newsite_format_check.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")


if __name__ == "__main__":
    main()
