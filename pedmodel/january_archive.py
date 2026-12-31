"""January 2026 vendor export -> archive-format 5-minute files, all classes, all hours (PROTOCOL "Phase 6 rules",
January conversion). Companion to livetwin/paper/january_convert.py, which is left unchanged (it writes 10:00-14:00
only); this script reuses its signal mapping (phase_columns) and the export location from january_pilot.py.

  py -3.12 pedmodel/january_archive.py [--days January-15-2026 ...] [--workers 3]

Locked-test rule: this script prints and writes NO pedestrian statistic. Printed per day: number of 5-minute files
written, number of malformed input files, seconds. Malformed input files (empty, unreadable, wrong columns) are listed
in <out>/conversion_log.json by path and reason, not skipped silently.
Output: tools/pedmodel/_jan2026/2026-01/<local YYYY-MM-DD HH-MM> - SENSOR_A_ID.csv, the development archive's
format (time, id, centerx, centery, width, length, rotation, classtype, green, yellow, red; time = the export's UTC
string, file names in local time). A 5-minute name produced by two exported day folders is merged in time order.
"""
import argparse
import glob
import json
import os
import shutil
import sys
import time
from multiprocessing import Pool

import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "livetwin", "paper"))
import common as C  # noqa: E402
from january_convert import NAME, phase_columns  # noqa: E402
from january_pilot import SRC  # noqa: E402

OUT = os.path.join(HERE, "_jan2026", "2026-01")
PARTS = os.path.join(HERE, "_jan2026", "_parts")
COLS = ["time", "id", "rotation", "centerx", "centery", "width", "length", "classtype"]
ORDER = ["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype", "green", "yellow", "red"]


def load_day(day):
    parts, bad = [], []
    for f in sorted(glob.glob(os.path.join(SRC, day, "frame", "*", "*.csv"))):
        try:
            d = pd.read_csv(f, header=None, usecols=list(range(8)), names=COLS, dtype={"id": str, "classtype": str, "time": str})
        except pd.errors.EmptyDataError:
            bad.append((f, "empty")); continue
        except (ValueError, pd.errors.ParserError) as e:
            bad.append((f, f"unreadable: {type(e).__name__}")); continue
        if d[["time", "centerx", "centery"]].isna().any().any():
            bad.append((f, "missing values in time/centerx/centery (those rows dropped)"))
            d = d.dropna(subset=["time", "centerx", "centery"])
        parts.append(d)
    d = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=COLS)
    d["classtype"] = d["classtype"].str.strip(); d["t"] = C._epoch(d["time"] + "Z")
    return d.sort_values(["t", "id"], kind="stable").reset_index(drop=True), bad


def convert_day(day):
    t0 = time.time(); d, bad = load_day(day); n_files = 0
    out = os.path.join(PARTS, day); os.makedirs(out, exist_ok=True)
    if len(d):
        ut = d["t"].drop_duplicates().to_numpy()                       # signal state once per frame, then mapped back
        ph = phase_columns(day, ut); S = pd.DataFrame({"t": ut, "green": ph["G"], "yellow": ph["Y"], "red": ph["R"]})
        d = d.merge(S, on="t", how="left")
        loc5 = pd.to_datetime(d["t"], unit="s", utc=True).dt.tz_convert("America/New_York").dt.floor("5min").dt.strftime("%Y-%m-%d %H-%M")
        for name, g in d.groupby(loc5.to_numpy()):
            g[ORDER].to_csv(os.path.join(out, NAME.format(name)), index=False); n_files += 1
    return day, n_files, bad, time.time() - t0


def merge_parts(days):
    os.makedirs(OUT, exist_ok=True); names = {}
    for day in days:
        for f in os.listdir(os.path.join(PARTS, day)):
            names.setdefault(f, []).append(os.path.join(PARTS, day, f))
    merged = []
    for f, src in names.items():
        if len(src) == 1:
            shutil.move(src[0], os.path.join(OUT, f))
        else:
            g = pd.concat([pd.read_csv(s, dtype=str) for s in src], ignore_index=True)
            g["_t"] = C._epoch(g["time"] + "Z"); g.sort_values(["_t", "id"], kind="stable").drop(columns="_t").to_csv(os.path.join(OUT, f), index=False)
            merged.append(f)
            for s in src:
                os.remove(s)
    return merged


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--days", nargs="*"); ap.add_argument("--workers", type=int, default=3); a = ap.parse_args()
    days = sorted(os.listdir(SRC), key=lambda s: pd.to_datetime(s, format="%B-%d-%Y"))
    if a.days:
        days = [x for x in days if x in a.days]
    if os.path.exists(OUT) and os.listdir(OUT) and not a.days:
        raise SystemExit(f"{OUT} is not empty: remove it first (no silent overwrite)")
    log = {"source": SRC, "out": OUT, "days": {}, "rule": "PROTOCOL Phase 6 rules: January conversion (no pedestrian statistic)"}
    with Pool(a.workers) as pool:
        for day, n, bad, sec in pool.imap_unordered(convert_day, days):
            log["days"][day] = {"files_written": n, "malformed": [{"path": p, "reason": r} for p, r in bad]}
            print(f"{day}: {n} five-minute files, {len(bad)} malformed input files ({sec:.0f} s)", flush=True)
    log["merged_across_day_folders"] = merge_parts(days)
    shutil.rmtree(PARTS, ignore_errors=True)
    json.dump(log, open(os.path.join(os.path.dirname(OUT), "conversion_log.json"), "w"), indent=1)
    print(f"done: {sum(v['files_written'] for v in log['days'].values())} files, {len(log['merged_across_day_folders'])} names merged "
          f"across day folders, {sum(len(v['malformed']) for v in log['days'].values())} malformed input files -> {OUT}")


if __name__ == "__main__":
    main()
