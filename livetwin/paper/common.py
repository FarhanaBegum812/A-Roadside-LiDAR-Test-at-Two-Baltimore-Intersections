"""Shared loaders for the paper analyses (tools/livetwin/paper/). Nothing here changes the live tools.

Recording formats (all start with the CAV team's columns time,id,centerx,centery,width,length,rotation,classtype,
green,yellow,red):
  recordings/*.csv                  no arrival time
  dataset/<session>/lidar.csv       + rx_time       true arrival time, ISO UTC  (session_recorder.py)
  recordings/paper/* paper.csv      + arrival_true  true arrival time, epoch s  (paper_collect.py), + clock_offset
  recordings/paper/<run>/* paper.csv                same, one folder per run (paper_collect.py from 2026-11-19)

Arrival stamps differ by recorder version (arrival_source): paper_collect's arrival_true and session_recorder's
rx_time from 2026-11-19 on are stamped in the stream thread on receipt; session_recorder's rx_time before that was
stamped after the recorder drained its queue, so it measures capture to recorder processing (local queueing
included; on 5 Nov it agreed with receipt stamping to a few milliseconds in the median, 0.242 vs 0.245 s).
"""
import csv
import glob
import hashlib
import json
import os
import re
import sys
import time

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
LT = os.path.dirname(HERE)
sys.path.insert(0, os.path.dirname(LT))
from livetwin.sources import Frame, Obj, parse_time, _phase_cols  # noqa: E402

try:                                                                    # 2026-12-02 (plan 10): paper scripts never run on a
    json.load(open(os.path.join(LT, "calibration.json")))["hillen-coldspring"]   # silently missing calibration (the live
except (OSError, ValueError, KeyError) as _e:                           # tool's sites.get_site falls back to zeros)
    raise SystemExit(f"calibration.json missing or unreadable ({_e}): paper results would use an uncalibrated LiDAR frame")

RESULTS = os.path.join(HERE, "results")
os.makedirs(RESULTS, exist_ok=True)


def sha1(path, head_only_over=200_000_000):
    """sha1 of a file; for files above the limit, of the first and last 50 MB plus the size (stated in the output)"""
    h = hashlib.sha1(); size = os.path.getsize(path)
    with open(path, "rb") as f:
        if size <= head_only_over:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
            return h.hexdigest()
        h.update(f.read(50_000_000)); f.seek(-50_000_000, 2); h.update(f.read()); h.update(str(size).encode())
        return "partial:" + h.hexdigest()


def file_info(path):
    return {"file": os.path.relpath(path, LT).replace("\\", "/"), "bytes": os.path.getsize(path), "sha1": sha1(path)}


def recording_files(min_bytes=100_000):
    """every LiDAR recording of the live twin: recordings/*.csv, dataset sessions and paper_collect files"""
    out = sorted(glob.glob(os.path.join(LT, "recordings", "*.csv"))) + sorted(glob.glob(os.path.join(LT, "dataset", "*", "lidar.csv")))
    out += sorted(glob.glob(os.path.join(LT, "recordings", "paper", "* paper.csv")))
    out += sorted(glob.glob(os.path.join(LT, "recordings", "paper", "*", "* paper.csv")))
    return [p for p in out if os.path.getsize(p) > min_bytes]


def arrival_source(path):
    """(column, label, description) of a recording's arrival stamp"""
    col = arrival_column(path)
    if col == "arrival_true":
        return col, "receipt", "paper_collect arrival_true: stamped in the stream thread on receipt, before queueing"
    if col == "rx_time":
        js = os.path.join(os.path.dirname(path), "session.json")
        meta = json.load(open(js)) if os.path.exists(js) else {}
        if "rx_time" in meta:
            return col, "receipt", "session_recorder rx_time: " + meta["rx_time"]
        return col, "recorder processing", ("session_recorder rx_time (recorder before 2026-11-19): stamped after the recorder "
                                            "drained its queue, i.e. capture to recorder processing, local queueing included")
    return None, None, "no arrival time"


def arrival_column(path):
    with open(path) as f:
        cols = f.readline().strip().split(",")
    return "rx_time" if "rx_time" in cols else "arrival_true" if "arrival_true" in cols else None


def _epoch(series):
    """ISO UTC strings -> epoch seconds (independent of pandas' datetime resolution)"""
    dt = pd.to_datetime(series, utc=True, format="ISO8601")
    return ((dt - pd.Timestamp("1970-01-01", tz="UTC")) / pd.Timedelta(seconds=1)).to_numpy(float)


def frame_times(path):
    """one row per frame: capture time t and true arrival time rx (epoch seconds, UTC), in file order"""
    col = arrival_column(path)
    if col is None:
        raise ValueError(f"{path} has no arrival-time column")
    parts = []
    for ch in pd.read_csv(path, usecols=["time", col], chunksize=2_000_000, dtype={"time": str}):
        parts.append(ch.drop_duplicates("time"))
    d = pd.concat(parts).drop_duplicates("time")
    t = _epoch(d["time"])
    if col == "rx_time":
        rx = _epoch(d[col])
    else:
        rx = d[col].to_numpy(float)
    return t, rx


def iter_frames(path):
    """stream a recording as Frame objects (with .rx = true arrival time or None); constant memory"""
    col = arrival_column(path)
    with open(path, newline="") as f:
        r = csv.reader(f); head = next(r); ix = {c: i for i, c in enumerate(head)}
        ic = ix.get(col) if col else None
        cur = None; fr = None
        for row in r:
            if not row:
                continue
            if row[0] != cur:
                if fr is not None:
                    yield fr
                cur = row[0]
                ph = _phase_cols({"green": row[ix["green"]], "yellow": row[ix["yellow"]], "red": row[ix["red"]]})
                fr = Frame(parse_time(cur), [], ph, cur)
                if ic is not None and len(row) > ic and row[ic]:
                    fr.rx = parse_time(row[ic]) if col == "rx_time" else float(row[ic])
                else:
                    fr.rx = None
            if row[1]:
                fr.objs.append(Obj(row[1], row[7].strip(), float(row[2]), float(row[3]), float(row[6]), float(row[4]), float(row[5])))
        if fr is not None:
            yield fr


def arrival_files():
    """every recording that has arrival times: dataset sessions and paper_collect files"""
    out = sorted(glob.glob(os.path.join(LT, "dataset", "*", "lidar.csv")))
    out += sorted(glob.glob(os.path.join(LT, "recordings", "paper", "* paper.csv")))
    out += sorted(glob.glob(os.path.join(LT, "recordings", "paper", "*", "* paper.csv")))
    return [p for p in out if os.path.getsize(p) > 10_000]


def code_version():
    """git commit of tools/livetwin when the result was made; '+dirty' if tracked .py files or calibration.json had
    uncommitted changes, '+untracked' if untracked .py files exist under paper/ (2026-12-02: calibration.json and
    untracked files added, implementation plan 10)"""
    import subprocess
    try:
        run = lambda *a: subprocess.run(["git", "-C", LT, *a], capture_output=True, text=True, timeout=10).stdout.strip()
        h = run("rev-parse", "--short=12", "HEAD")
        if not h: return None
        dirty = run("status", "--porcelain", "--untracked-files=no", "--", "*.py", "calibration.json")
        untracked = run("ls-files", "--others", "--exclude-standard", "--", "paper/*.py")
        return h + ("+dirty" if dirty else "") + ("+untracked" if untracked else "")
    except Exception:
        return None


def calibration_hash():
    p = os.path.join(LT, "calibration.json")
    return sha1(p) if os.path.exists(p) else None


SENSOR_ID = re.compile(r"OBC-[A-Z]{2}-[A-Z]{2}-[A-Z0-9]+", re.I)
ARCHIVE_ID = re.compile(r"\bC\d{6}\b")              # upper-case C only: commit hashes (lower-case hex) stay intact


def _named_ids():
    """the two known units, from the untracked site_private.json: full id -> a name that keeps them apart"""
    try:
        priv = json.load(open(os.path.join(LT, "site_private.json")))
    except (OSError, ValueError):
        return {}
    out = {}
    if priv.get("archive_udid"): out[priv["archive_udid"]] = "archive sensor unit"
    if (priv.get("hillen-coldspring") or {}).get("udid"): out[priv["hillen-coldspring"]["udid"]] = "live sensor unit"
    return out


NAMED_IDS = _named_ids()


def scrub(text):
    """sensor ids out of results text (2026-12-02, plan 0: never commit sensor ids). Corrected 2026-12-02 evening (code
    review): the two known units become 'archive sensor unit' and 'live sensor unit' so results can still tell them
    apart; any other id becomes 'sensor'; the archive-style pattern is upper-case only, so commit hashes such as
    c726785 are no longer replaced."""
    for full, name in NAMED_IDS.items():
        text = re.sub(re.escape(full), name, text, flags=re.I)
    return ARCHIVE_ID.sub("sensor", SENSOR_ID.sub("sensor", text))


def write_atomic(path, text=None, obj=None, mode="w"):
    """write a results file through a temporary name and rename it, so an interrupted run never leaves half a file;
    text results are scrubbed of sensor ids"""
    tmp = path + ".tmp"
    with open(tmp, mode, encoding=None if "b" in mode else "utf-8", newline=None if "b" in mode else "") as f:
        if obj is not None:
            f.write(scrub(json.dumps(obj, indent=1, default=_json_default)))
        elif "b" in mode:
            f.write(text)
        else:
            f.write(scrub(text))
    os.replace(tmp, path)
    return path


def _json_default(o):
    return float(o) if isinstance(o, np.floating) else int(o) if isinstance(o, np.integer) else str(o)


def save(name, obj):
    obj = dict(obj); obj["generated"] = time.strftime("%Y-%m-%d %H:%M"); obj["code_version"] = code_version()
    obj.setdefault("calibration_sha1", calibration_hash())
    return write_atomic(os.path.join(RESULTS, name), obj=obj)


def save_md(name, lines):
    return write_atomic(os.path.join(RESULTS, name), text=chr(10).join(lines) + chr(10))


def answer_pace(answered, shown=None):
    """seconds per answer for a judging tool (2026-12-02, post hoc: tally only). With shown times: answered - shown per
    item; without: gaps between consecutive answers in time order, gaps over 5 min (breaks) left out"""
    from datetime import datetime
    ts = lambda s: datetime.fromisoformat(s).timestamp()
    if shown is not None:
        d = [ts(a) - ts(s) for a, s in zip(answered, shown) if a and s]
    else:
        t = sorted(ts(a) for a in answered if a)
        d = [y - x for x, y in zip(t, t[1:]) if y - x <= 300]
    if not d:
        return None
    d = np.array(d, float)
    return {"items": int(len(d)), "median_s": round(float(np.median(d)), 1), "p10_s": round(float(np.percentile(d, 10)), 1),
            "share_under_2s": round(float((d < 2).mean()), 3), "share_under_5s": round(float((d < 5).mean()), 3),
            "total_min": round(float(d.sum()) / 60, 1), "basis": "shown to answered" if shown is not None else "gap between answers"}


def pct(a, q):
    return float(np.percentile(a, q))
