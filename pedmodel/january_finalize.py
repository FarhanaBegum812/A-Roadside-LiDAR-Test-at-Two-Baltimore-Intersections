"""January archive: finishing step after january_archive.py (PROTOCOL "Phase 6 rules"). Vehicles and signals only in
every number printed or written; no pedestrian statistic.

  py -3.12 pedmodel/january_finalize.py

1. Signals from the union of all day folders' phaseChange events. Each day's file starts at local midnight with no
   state for some phases for 75-200 s, and the previous day's file runs to about 00:00:15, so the per-day mapping of
   the converter leaves the first minutes of each day with incomplete signal columns. Events are pooled over all
   January folders (identical events counted once; overlapping events that disagree are counted and reported), and the
   green / yellow / red columns of every file starting at local 00:00, 00:05 and 00:10 are rewritten from the pooled
   events (same mapping as january_convert.phase_columns: codes 1/2/3 = G/Y/R, code 0 or no state = phase left out).
2. Rows duplicated across the two day folders in those files: exact duplicates (same id, time, position, size,
   rotation, class) are dropped; same id and time with different values are counted (vehicles) and kept.
3. Files whose local date is not in January 2026 (spillover of the Jan 31 folder) are moved to
   _jan2026/outside_january/ (not deleted; no role in PROTOCOL).
4. Verification: at the vehicle timestamps of every rewritten file and of one daytime file per day (12:00), the written
   signal columns are compared with the pooled events; mismatches are counted (expected 0).
5. Unknown-signal intervals: times when any of phases 2, 4, 6, 8 (the stages the model uses) has no state or code 0,
   from the pooled events, written to _jan2026/signal_unknown.json for the run's exclusion rule.
Output: _jan2026/finalize.md, signal_unknown.json
"""
import glob
import os
import shutil
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "livetwin", "paper"))
import archive as A  # noqa: E402
import common as C  # noqa: E402
from january_pilot import SRC  # noqa: E402

BASE = os.path.join(HERE, "_jan2026"); JAN = os.path.join(BASE, "2026-01")
STATE = {1: "G", 2: "Y", 3: "R"}
VEH = {str(c) for c in A.VEH}
KEYS = ["id", "time", "centerx", "centery", "width", "length", "rotation", "classtype"]


def pooled_events():
    ev = []
    for day in sorted(os.listdir(SRC), key=lambda s: pd.to_datetime(s, format="%B-%d-%Y")):
        p = pd.read_csv(os.path.join(SRC, day, "phaseChange", "phaseChange.csv"), header=None, names=["time", "phase", "state", "t2"], dtype={"time": str})
        p = p[(p.phase >= 1) & (p.phase <= 8)].copy(); p["t"] = C._epoch(p["time"] + "Z"); p["src"] = day
        ev.append(p[["t", "phase", "state", "src"]])
    E = pd.concat(ev, ignore_index=True)
    n_all = len(E); U = E.drop_duplicates(["t", "phase", "state"])
    clash = U.groupby(["t", "phase"]).state.nunique(); n_clash = int((clash > 1).sum())
    return U.sort_values(["t", "phase", "state"]).drop_duplicates(["t", "phase"], keep="last"), n_all - len(U), n_clash


def columns_at(E, frame_t):
    ft = pd.DataFrame({"t": np.asarray(frame_t, float)}).sort_values("t").reset_index(drop=True)
    st = {}
    for ph, g in E.groupby("phase"):
        st[int(ph)] = pd.merge_asof(ft, g[["t", "state"]], on="t", direction="backward")["state"].to_numpy()
    out = {k: [] for k in "GYR"}
    for i in range(len(ft)):
        lists = {k: [] for k in "GYR"}
        for ph in range(1, 9):
            s = st.get(ph, [np.nan] * len(ft))[i]
            if s == s and int(s) in STATE:
                lists[STATE[int(s)]].append(str(ph))
        for k in "GYR":
            out[k].append("-".join(lists[k]))
    return pd.DataFrame({"t": ft.t, "green": out["G"], "yellow": out["Y"], "red": out["R"]})


def unknown_intervals(E):
    E = E.sort_values("t"); cur, last, out = {}, None, []
    start = float(pd.Timestamp("2026-01-01 00:00", tz="America/New_York").timestamp())   # no state before the first event
    for t, ph, s in zip(E.t, E.phase, E.state):
        cur[int(ph)] = int(s)
        unk = any(cur.get(k, 0) == 0 for k in (2, 4, 6, 8))
        if unk and start is None:
            start = t
        if not unk and start is not None:
            out.append((float(start), float(t))); start = None
        last = t
    if start is not None:
        out.append((float(start), float(last)))
    return out


def main():
    E, n_dup_ev, n_clash = pooled_events()
    files = sorted(glob.glob(os.path.join(JAN, "*.csv")))
    out_dir = os.path.join(BASE, "outside_january"); moved = []
    for f in files:
        if not os.path.basename(f).startswith("2026-01-"):
            os.makedirs(out_dir, exist_ok=True); shutil.move(f, os.path.join(out_dir, os.path.basename(f))); moved.append(os.path.basename(f))
    files = sorted(glob.glob(os.path.join(JAN, "*.csv")))
    redo = [f for f in files if os.path.basename(f)[11:16] in ("00-00", "00-05", "00-10")]
    check = redo + [f for f in files if os.path.basename(f)[11:16] == "12-00"]
    n_exact, n_conflict_veh, changed_rows_veh = 0, 0, 0
    for f in redo:
        d = pd.read_csv(f, dtype=str).fillna("")
        before = len(d); d = d.drop_duplicates(KEYS); n_exact += before - len(d)
        dupk = d.duplicated(["id", "time"], keep=False); n_conflict_veh += int((dupk & d.classtype.str.strip().isin(VEH)).sum())
        d["_t"] = C._epoch(d["time"] + "Z"); S = columns_at(E, d["_t"].drop_duplicates().to_numpy())
        old = d[["green", "yellow", "red"]].copy()
        d = d.drop(columns=["green", "yellow", "red"]).merge(S.rename(columns={"t": "_t"}), on="_t", how="left")
        veh = d.classtype.str.strip().isin(VEH)
        changed_rows_veh += int((veh.to_numpy() & (old.reset_index(drop=True) != d[["green", "yellow", "red"]].reset_index(drop=True)).any(axis=1).to_numpy()).sum())
        d.sort_values(["_t", "id"], kind="stable").drop(columns="_t")[
            ["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype", "green", "yellow", "red"]].to_csv(f, index=False)
    mism, tot = 0, 0
    for f in check:
        d = pd.read_csv(f, dtype=str, usecols=["time", "classtype", "green", "yellow", "red"]).fillna("")
        d = d[d.classtype.str.strip().isin(VEH)].drop_duplicates("time")
        if not len(d):
            continue
        d["_t"] = C._epoch(d["time"] + "Z"); S = columns_at(E, d["_t"].to_numpy()).rename(columns={"t": "_t"})
        J = d.merge(S, on="_t", suffixes=("_w", "_e"))
        mism += int(((J.green_w != J.green_e) | (J.yellow_w != J.yellow_e) | (J.red_w != J.red_e)).sum()); tot += len(J)
    U = unknown_intervals(E)
    import json
    json.dump({"rule": "times when any of phases 2, 4, 6, 8 has no state or code 0 (pooled January phaseChange events)",
               "intervals_epoch_s": U}, open(os.path.join(BASE, "signal_unknown.json"), "w"), indent=1)
    loc = lambda t: pd.to_datetime(t, unit="s", utc=True).tz_convert("America/New_York").strftime("%m-%d %H:%M:%S")  # noqa: E731
    dur = np.array([b - a for a, b in U])
    md = ["# January archive: finishing step (vehicles and signals only)", "",
          f"- Pooled phase events: {len(E):,} after removing {n_dup_ev:,} identical copies; overlapping events that disagree: {n_clash}.",
          f"- Files outside January moved to `outside_january/`: {moved if moved else 'none'}.",
          f"- Files rewritten from the pooled events (local 00:00, 00:05, 00:10): {len(redo)}; vehicle rows whose signal columns "
          f"changed: {changed_rows_veh:,}.",
          f"- Exact duplicate rows dropped in those files (any class): {n_exact:,}; vehicle rows sharing id and time with "
          f"different values (kept): {n_conflict_veh}.",
          f"- Verification at vehicle timestamps ({len(check)} files: the rewritten ones + 12:00 of each day): {mism} mismatches "
          f"of {tot:,} timestamps between the written columns and the pooled events.",
          f"- Unknown-signal intervals (phases 2/4/6/8): {len(U)}, total {dur.sum() / 60:.1f} min; longest "
          f"{(dur.max() if len(dur) else 0):.0f} s" + (f" from {loc(U[int(np.argmax(dur))][0])}" if len(dur) else "") +
          "; listed in `signal_unknown.json`."]
    NL = chr(10); open(os.path.join(BASE, "finalize.md"), "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md))


if __name__ == "__main__":
    main()
