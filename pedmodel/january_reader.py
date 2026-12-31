"""Phase 7 reader for January 2026 (locked test 1): the "read January" change of PROTOCOL "Phase 6 rules".

No frozen file is edited. This companion supplies only what the frozen pipeline needs to read January:
  - jan_files():  the role-gated January file list (_jan2026/2026-01, local dates in January 2026 only; anything else
                  raises), the counterpart of archive.dev_files(), which refuses January;
  - jan_jobs():   hourly work units built exactly as ped_crossings_archive.jobs() does (core hour + one 5-min file of
                  padding on each side), from jan_files();
  - init_win / init_ctx: Pool initializers that point the frozen workers (ped_crossings_archive.run_hour,
                  replay.context_hour) at January cache folders (_jan2026/_cache/win, _jan2026/_cache/ctx) instead of
                  the development caches, then call the frozen initializers unchanged;
  - eligibility (PROTOCOL Amendment (v) + the Phase 7 eligibility rule): an episode is eligible when its signal window
                  [t_in - PRE_S - SIG_PRE, t_out + POST_S] (replay.py constants: the span of signal changes the
                  context stores and the replay can use, including the backward look-up of the last end of P green and
                  of X green) overlaps no interval of _jan2026/signal_unknown_v2.json ([start, end), epoch s);
  - event_hours(): the development event-hour rule unchanged (complete crossings, all crosswalks, per local day and
                  hour > 3 x the median of the same weekday and hour within the month, and >= 30).
"""
import hashlib
import json
import os
import sys
from datetime import date, datetime, timedelta

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as R  # noqa: E402

JAN = os.path.join(HERE, "_jan2026", "2026-01")
CACHE = os.path.join(HERE, "_jan2026", "_cache")
WIN_DIR, CTX_DIR = os.path.join(CACHE, "win"), os.path.join(CACHE, "ctx")
UNKNOWN = os.path.join(HERE, "_jan2026", "signal_unknown_v2.json")
FIRST, LAST = date(2026, 1, 1), date(2026, 1, 31)


def jan_files(folder=JAN):
    """January 2026 converted files in time order; raises on any file whose local date is not in January 2026"""
    out = []
    for f in sorted(os.listdir(folder)):
        if not f.endswith(".csv"):
            continue
        st = A.file_start_local(f)
        if st is None or not FIRST <= st.date() <= LAST:
            raise ValueError(f"{f}: not a January 2026 file (PROTOCOL Amendment (ii))")
        out.append(os.path.join(folder, f))
    return out


def jobs_from(files, ndays=None):
    """ped_crossings_archive.jobs() with the file list given (same hour units and padding)"""
    starts = [A.file_start_local(f) for f in files]
    days = sorted({s.date() for s in starts})
    if ndays:
        days = days[:: max(1, len(days) // ndays)][:ndays]
    out = []
    for d in days:
        for h in range(24):
            h0 = datetime(d.year, d.month, d.day, h); h1 = h0 + timedelta(hours=1)
            core = [i for i, s in enumerate(starts) if h0 <= s < h1]
            if not core:
                continue
            lo, hi = max(0, core[0] - 1), min(len(files), core[-1] + 2)
            out.append((h0.strftime("%Y-%m-%d_%H"), [files[i] for i in range(lo, hi)], [files[i] for i in core]))
    return out


def jan_jobs(ndays=None):
    return jobs_from(jan_files(), ndays)


def init_win(key, win_dir=WIN_DIR):
    os.makedirs(win_dir, exist_ok=True); PCA.WIN = win_dir; PCA._init(key)


def init_ctx(key, ctx_dir=CTX_DIR):
    os.makedirs(ctx_dir, exist_ok=True); R.CTX = ctx_dir; R._init(key)


def load_unknown(path=UNKNOWN):
    d = json.load(open(path))
    U = np.array(d["intervals_epoch_s"], float).reshape(-1, 2)
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    return U, d.get("version"), sha


def signal_window(t_in, t_out):
    """span of signal information one replay of this crossing can use (replay.py constants)"""
    return t_in - R.PRE_S - R.SIG_PRE, t_out + R.POST_S


def overlaps(U, a, b):
    """does [a, b] overlap any [start, end) interval of U (sorted, non-overlapping)?"""
    if not len(U):
        return False
    i = int(np.searchsorted(U[:, 0], b, side="right"))          # intervals starting at or before b
    return bool(i > 0 and (U[:i, 1] > a).any())


def eligible(U, t_in, t_out):
    return not overlaps(U, *signal_window(t_in, t_out))


def event_hours(rows):
    """rows: Phase 2 crossing rows (dicts with status, day_local, hour_local). Returns the set of flagged
    (day_local, hour_local) and the per-hour table, by the development rule (PROTOCOL Event days amendment)."""
    import pandas as pd
    d = pd.DataFrame([r for r in rows if r["status"] == "complete"], columns=["status", "day_local", "hour_local"])
    n = d.groupby(["day_local", "hour_local"]).size().rename("n").reset_index()
    n["weekday"] = pd.to_datetime(n.day_local).dt.day_name()
    n["median_same_weekday_hour"] = n.groupby(["weekday", "hour_local"]).n.transform("median")
    n["flag"] = (n.n > 3 * n.median_same_weekday_hour) & (n.n >= 30)
    return {(a, int(b)) for a, b in zip(n.day_local[n.flag], n.hour_local[n.flag])}, n
