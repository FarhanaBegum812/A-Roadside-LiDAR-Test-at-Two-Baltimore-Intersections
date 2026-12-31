"""January signal quality: PROTOCOL "Phase 6 rules", January conversion, Amendment (v). Signal logs and the derived
archive's signal columns only; no pedestrian row is read for any number.

  py -3.12 pedmodel/january_signal_quality.py [--no-blank]

1. Unknown intervals from the pooled phase events (january_finalize.pooled_events):
   - outages: gaps > 120 s between consecutive distinct event timestamps (phases 1-8), unknown from the last event
     before the gap until phases 2, 4, 6 and 8 have each had a valid (code 1/2/3) event after it; the month start
     likewise from Jan 1 00:00 local; a gap > 120 s before Feb 1 00:00 local is unknown to the end of the month;
   - code 0 on phase 2, 4, 6 or 8: a transition (not unknown) when <= 1.0 s, the same phase goes G->Y, Y->R or R->G
     across it, and it does not overlap an outage; otherwise unknown for its whole length (until the next event on
     that phase).
   Union -> _jan2026/signal_unknown_v2.json (version, rules, this script's SHA-256). v1 is renamed
   signal_unknown_v1_superseded.json.
2. Blanking: in every derived-archive file overlapping an interval, green/yellow/red are set to "" for rows whose time
   lies in [start, end). Vendor export untouched. Re-running gives the same files.
3. Check: rows inside intervals all blank; rows outside equal the pooled-event mapping (january_finalize.columns_at)
   at vehicle timestamps of every rewritten file and of the 12:00 file of each day.
4. Coverage: unknown hours per day, full day and 07-19 h, after recovery -> _jan2026/signal_quality.md.
"""
import argparse
import glob
import hashlib
import json
import os
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "livetwin", "paper"))
import common as C  # noqa: E402
import january_finalize as F  # noqa: E402

BASE = os.path.join(HERE, "_jan2026"); JAN = os.path.join(BASE, "2026-01")
TZ = "America/New_York"; GAP = 120.0; SHORT = 1.0; REQ = (2, 4, 6, 8)
T0 = pd.Timestamp("2026-01-01 00:00", tz=TZ).timestamp(); T1 = pd.Timestamp("2026-02-01 00:00", tz=TZ).timestamp()
OK_STEP = {(1, 2), (2, 3), (3, 1)}


def merge(iv):
    out = []
    for a, b in sorted(iv):
        if out and a <= out[-1][1]:
            out[-1][1] = max(out[-1][1], b)
        else:
            out.append([a, b])
    return [(float(a), float(b)) for a, b in out]


def overlaps(iv, a, b):
    s = np.array([x[0] for x in iv]); e = np.array([x[1] for x in iv])
    i = np.searchsorted(s, b, side="left")                 # intervals starting before b
    return bool(i > 0 and (e[:i] > a).any())


def intervals(E):
    t = np.sort(E.t.unique())
    valid = {ph: np.sort(E[(E.phase == ph) & E.state.isin([1, 2, 3])].t.to_numpy()) for ph in REQ}

    def recovered(after):
        r = []
        for ph in REQ:
            j = np.searchsorted(valid[ph], after, side="left")
            r.append(valid[ph][j] if j < len(valid[ph]) else T1)
        return float(max(r))
    out_iv = [(T0, recovered(T0))]
    n_gap = 0
    for a, b in zip(t[:-1], t[1:]):
        if b - a > GAP:
            out_iv.append((float(a), recovered(b))); n_gap += 1
    if T1 - t[-1] > GAP:
        out_iv.append((float(t[-1]), T1)); n_gap += 1
    outage = merge(out_iv)
    z_iv, n_tr, n_z = [], 0, 0
    for ph in REQ:
        q = E[E.phase == ph].sort_values("t"); st = q.state.to_numpy(); tt = q.t.to_numpy()
        for i in np.where(st == 0)[0]:
            a = tt[i]; b = tt[i + 1] if i + 1 < len(tt) else T1; n_z += 1
            br = 0 < i < len(st) - 1 and (int(st[i - 1]), int(st[i + 1])) in OK_STEP
            if b - a <= SHORT and br and not overlaps(outage, a, b):
                n_tr += 1
            else:
                z_iv.append((float(a), float(b)))
    U = merge([(max(a, T0), min(b, T1)) for a, b in outage + z_iv if min(b, T1) > max(a, T0)])
    return U, {"gaps_over_120s": n_gap, "outage_intervals_after_recovery": len(outage), "code0_records_required_phases": n_z,
               "code0_transitions": n_tr, "code0_unknown": len(z_iv)}


def in_iv(U, x):
    s = np.array([a for a, _ in U]); e = np.array([b for _, b in U])
    i = np.searchsorted(s, x, side="right") - 1
    return (i >= 0) & (x < e[np.clip(i, 0, None)])


def file_window(f):
    n = os.path.basename(f); s = pd.Timestamp(n[:10] + " " + n[11:16].replace("-", ":"), tz=TZ).timestamp()
    return s, s + 300.0


def coverage(U):
    days = pd.date_range("2026-01-01", "2026-01-31").date
    full = pd.Series(0.0, index=days); dayt = pd.Series(0.0, index=days)
    for a, b in U:                       # exact: each interval split at local hour boundaries (audit correction 2026-11-24)
        t = a
        while t < b:
            lt = pd.Timestamp(t, unit="s", tz="UTC").tz_convert(TZ)
            e = min(b, (lt.floor("h") + pd.Timedelta(hours=1)).timestamp()); d_ = lt.date()
            if d_ in full.index:
                full[d_] += e - t
                if 7 <= lt.hour < 19:
                    dayt[d_] += e - t
            t = e
    return full / 3600, dayt / 3600


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--no-blank", action="store_true"); a = ap.parse_args()
    E, _, _ = F.pooled_events()
    U, info = intervals(E)
    sha = hashlib.sha256(open(__file__, "rb").read()).hexdigest()
    v1 = os.path.join(BASE, "signal_unknown.json")
    if os.path.exists(v1):
        os.replace(v1, os.path.join(BASE, "signal_unknown_v1_superseded.json"))
    json.dump({"version": 2, "protocol": "PROTOCOL Phase 6 rules, January conversion, Amendment (v)",
               "rules": {"gap_s": GAP, "short_code0_s": SHORT, "required_phases": list(REQ), "transition_steps": "G->Y, Y->R, R->G",
                         "interval": "[start, end) epoch seconds UTC", "month": "2026-01 local (America/New_York)"},
               "script": "january_signal_quality.py", "script_sha256": sha, "counts": info, "intervals_epoch_s": U},
              open(os.path.join(BASE, "signal_unknown_v2.json"), "w"), indent=1)
    files = sorted(glob.glob(os.path.join(JAN, "*.csv")))
    hit = [f for f in files if overlaps(U, *file_window(f))]
    n_rows = n_veh = 0
    VEH = F.VEH
    if not a.no_blank:
        for f in hit:
            d = pd.read_csv(f, dtype=str, keep_default_na=False)
            m = in_iv(U, np.asarray(C._epoch(d["time"] + "Z"), float))
            if m.any():
                d.loc[m, ["green", "yellow", "red"]] = ""; d.to_csv(f, index=False)
                n_rows += int(m.sum()); n_veh += int((m & d.classtype.str.strip().isin(VEH).to_numpy()).sum())
    # check
    chk = sorted(set(hit) | {f for f in files if os.path.basename(f)[11:16] == "12-00"})
    in_bad = out_bad = n_in = n_out = 0
    for f in chk:
        d = pd.read_csv(f, dtype=str, keep_default_na=False, usecols=["time", "classtype", "green", "yellow", "red"])
        d = d[d.classtype.str.strip().isin(VEH)].drop_duplicates("time")
        if not len(d):
            continue
        d["_t"] = np.asarray(C._epoch(d["time"] + "Z"), float); m = in_iv(U, d["_t"].to_numpy())
        I = d[m]; n_in += len(I); in_bad += int(((I.green != "") | (I.yellow != "") | (I.red != "")).sum())
        O = d[~m]
        if len(O):
            S = F.columns_at(E, O["_t"].to_numpy()).rename(columns={"t": "_t"}); J = O.merge(S, on="_t", suffixes=("_w", "_e"))
            out_bad += int(((J.green_w != J.green_e) | (J.yellow_w != J.yellow_e) | (J.red_w != J.red_e)).sum()); n_out += len(J)
    full, dayt = coverage(U)
    loc = lambda t: pd.Timestamp(t, unit="s", tz="UTC").tz_convert(TZ).strftime("%m-%d %H:%M:%S")  # noqa: E731
    long = [(a_, b_) for a_, b_ in U if b_ - a_ > 300]
    md = ["# January signal quality (Amendment (v); signal logs only, no pedestrian statistic)", "",
          f"- Gaps > 120 s in the pooled event stream: {info['gaps_over_120s']}; outage intervals after recovery and merging: "
          f"{info['outage_intervals_after_recovery']} (incl. the month start).",
          f"- Code-0 records on phases 2/4/6/8: {info['code0_records_required_phases']:,}; transitions (<= 1 s, bracketed, outside "
          f"outages): {info['code0_transitions']:,}; unknown: {info['code0_unknown']}.",
          f"- Unknown intervals (union): {len(U)}; full month {full.sum():.2f} of 744 h ({full.sum() / 744:.1%}); "
          f"07-19 h {dayt.sum():.2f} of 372 h ({dayt.sum() / 372:.1%}).",
          f"- Derived-archive files overlapping an interval: {len(hit)}; rows blanked: {n_rows:,} (vehicle rows {n_veh:,})"
          + (" [--no-blank: not written]" if a.no_blank else "") + ".",
          f"- Check at vehicle timestamps ({len(chk)} files): inside intervals {in_bad} of {n_in:,} not blank; outside "
          f"{out_bad} of {n_out:,} differ from the pooled events.",
          f"- List: `signal_unknown_v2.json` (SHA-256 of the script {sha[:12]}...); v1 kept as `signal_unknown_v1_superseded.json`.",
          "", "Unknown intervals longer than 5 min (local):", ""]
    md += [f"- {loc(a_)} to {loc(b_)} ({(b_ - a_) / 60:.1f} min)" for a_, b_ in long]
    md += ["", "| day | unknown h (full day) | unknown h (07-19) |", "|---|---|---|"]
    md += [f"| {d_} | {full.get(d_, 0):.2f} | {dayt.get(d_, 0):.2f} |" for d_ in full.index if full.get(d_, 0) >= 0.005]
    md += ["", "Days not listed: under 0.005 h unknown. Excluded crossings are counted inside the locked run."]
    NL = chr(10); open(os.path.join(BASE, "signal_quality.md"), "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md))


if __name__ == "__main__":
    main()
