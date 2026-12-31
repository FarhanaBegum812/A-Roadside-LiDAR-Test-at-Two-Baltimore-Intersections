"""Shared helpers for the Nov-Dec 2025 CAV archive (sensor SENSOR_A_ID): file lists by data role, archive calibration,
fast vectorised LiDAR -> CARLA conversion, and a pandas reader that yields the same Frame objects as
livetwin.sources.load_csv.

Data roles are in PROTOCOL.md. Only DEVELOPMENT months are listed by dev_files(); anything else raises.
"""
import glob
import math
import os
import re
import sys
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from livetwin.sites import get_site  # noqa: E402
from livetwin.sources import Frame, Obj  # noqa: E402

ARCHIVE = os.path.join(os.path.expanduser("~"), "Desktop", "November & December Data")
DEV_MONTHS = ("2025-11", "2025-12")                    # PROTOCOL.md: development
# median of the 61 daily lane-based fits, livetwin/paper/results/drift_archive.json (Nov 0.025/-2.75/3.25,
# Dec -0.03/-2.5/3.25)
ARCHIVE_CAL = {"rot_deg": 0.01, "dx": -2.75, "dy": 3.25}
NAME_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2}) (\d{2})-(\d{2})")

PED = {0, 10, 11, 14, 16}
CYC = {12, 13, 17}
VEH = {1, 2, 3, 4, 5, 6, 7, 9, 15}


def archive_site():
    s = get_site("hillen-coldspring")
    s.cal = dict(ARCHIVE_CAL)
    return s


def file_start_local(f):
    """file name time = local start of the 5-min file"""
    m = NAME_RE.search(os.path.basename(f))
    return datetime(*map(int, m.groups())) if m else None


def dev_files(month=None):
    """development files, in time order; month = '2025-11' / '2025-12' / None (both)"""
    months = [month] if month else DEV_MONTHS
    out = []
    for m in months:
        if m not in DEV_MONTHS:
            raise ValueError(f"{m} is not development data (PROTOCOL.md)")
        out += sorted(glob.glob(os.path.join(ARCHIVE, m, "*.csv")))
    return out


def by_local_day(files):
    days = {}
    for f in files:
        st = file_start_local(f)
        if st is not None:
            days.setdefault(st.date(), []).append(f)
    return days


def to_carla_xy(s, cx, cy):
    """vectorised Site.to_carla"""
    x, y = -np.asarray(cx) + s.off[0], -np.asarray(cy) + s.off[1]
    dn = x * math.cos(s._t) - y * math.sin(s._t); de = y * math.cos(s._t) + x * math.sin(s._t)
    r = math.radians(s.cal["rot_deg"]); c, sn = math.cos(r), math.sin(r)
    return s.ox + c * de - sn * (-dn) + s.cal["dx"], s.oy + sn * de + c * (-dn) + s.cal["dy"]


def epoch(series):
    return ((pd.to_datetime(series, format="ISO8601") - pd.Timestamp("1970-01-01")) / pd.Timedelta(seconds=1)).values


def read_points(f, s):
    """one 5-min file -> DataFrame t, id, cls, X, Y (CARLA m)"""
    d = pd.read_csv(f, usecols=["time", "id", "centerx", "centery", "classtype"], dtype={"id": str})
    d = d.dropna(subset=["id"])
    X, Y = to_carla_xy(s, d.centerx.values, d.centery.values)
    return pd.DataFrame({"t": epoch(d.time), "id": d.id.values, "cls": d.classtype.astype(int).values, "X": X, "Y": Y})


def _phases(g, y, r):
    ph = {}
    for col, st in ((g, "G"), (y, "Y"), (r, "R")):
        if isinstance(col, str):
            for p in col.split("-"):
                if p.strip():
                    ph[p.strip()] = st
    return ph or None


def load_frames(files):
    """5-min files -> Frame list (same objects as livetwin.sources.load_csv), in time order"""
    parts = []
    for f in files:
        try:
            parts.append(pd.read_csv(f, dtype={"id": str, "classtype": str, "green": str, "yellow": str, "red": str},
                                     keep_default_na=False, na_values={"centerx": [""], "centery": [""]}))
        except (pd.errors.EmptyDataError, ValueError):
            continue
    if not parts:
        return []
    d = pd.concat(parts, ignore_index=True)
    d["t"] = epoch(d.time)
    d = d.sort_values("t", kind="stable").reset_index(drop=True)
    t = d.t.values; cut = np.concatenate([[0], np.flatnonzero(np.diff(t)) + 1, [len(t)]])
    ids, cls = d.id.tolist(), d.classtype.tolist()
    cx, cy, ro = d.centerx.astype(float).tolist(), d.centery.astype(float).tolist(), d.rotation.astype(float).tolist()
    w, l = d.width.astype(float).tolist(), d.length.astype(float).tolist()
    gr, ye, re_, st = d.green.tolist(), d.yellow.tolist(), d.red.tolist(), d.time.tolist()
    frames = []
    for a, b in zip(cut[:-1], cut[1:]):
        objs = [Obj(ids[k], cls[k].strip(), cx[k], cy[k], ro[k], w[k], l[k]) for k in range(a, b) if ids[k]]
        frames.append(Frame(float(t[a]), objs, _phases(gr[a], ye[a], re_[a]), st[a]))
    return frames
