"""Video check, clock investigation, diagnosis (PROTOCOL 2026-12-31, "investigation of the clock spread").

  py -3.12 tools/pedmodel/video_check/vc_clock_diag.py

Pieces 000-029 of camera 2 only; pieces 030-060 are held out and not read here.
D1 lamp reading: h1 vs h2 at each change. D2 all stable changes of h2, offsets vs time, kind, place in piece, connection.
D3 time base: frame counts, frame gaps, _pieces start vs segments.csv start; offsets with both bases.
D4 signal log: resolution, time vs rx_time at each logged change, stream gaps.
Read-only companion script; reuses piece_frames / logged_green from vc_clock.py unchanged.
Output: video_check/out/diag/
"""
import json
import os
import re

import numpy as np
import pandas as pd

import vc_clock as VC

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = VC.SESSION
OUT = os.path.join(HERE, "out", "diag")
LAST_PIECE = 29
TZ_LOCAL = -5 * 3600  # 5 Nov 2026, EST


def utc(t):
    return (pd.to_datetime(t) - pd.Timestamp("1970-01-01")).dt.total_seconds()


def changes(tv, on):
    """indices of changes that hold for 1 s on both sides"""
    out = []
    for i in np.flatnonzero(on[1:] != on[:-1]) + 1:
        w0, w1 = np.searchsorted(tv, tv[i] - 1.0), np.searchsorted(tv, tv[i] + 1.0)
        k = on[i]
        if np.all(on[w0:i] != k) and np.all(on[i:w1] == k):
            out.append(i)
    return out


def reconnects(day0):
    rows = []
    for line in open(os.path.join(SESSION, "recorder.log"), encoding="utf-8", errors="replace"):
        m = re.match(r"(\d\d):(\d\d):(\d\d) \[bct\] streaming from", line)
        if m:
            h, mi, s = map(int, m.groups())
            rows.append(day0 + h * 3600 + mi * 60 + s - TZ_LOCAL)
    return np.array(rows)


def d4_signal_log(sig):
    """time and rx_time at each logged change; read lidar.csv in parts, two columns of interest"""
    want = set(sig.time_utc)
    got = {}
    for ch in pd.read_csv(os.path.join(SESSION, "lidar.csv"), usecols=["time", "rx_time"], chunksize=2_000_000):
        ch = ch[ch.time.isin(want)].drop_duplicates("time")
        for t, rx in zip(ch.time, ch.rx_time):
            got.setdefault(t, rx)
    s = sig.copy()
    s["rx_utc"] = s.time_utc.map(got)
    s["rx_minus_time_s"] = utc(s.rx_utc) - utc(s.time_utc)
    return s


def main():
    os.makedirs(OUT, exist_ok=True)
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    seg2 = seg[seg.camera == "cam2"].copy()
    seg2["file"] = seg2.file.str.split("\\").str[-1]
    seg2["t_seg"] = utc(seg2.recording_started_utc)
    t0 = seg2.t_seg.min()
    pieces = pd.read_csv(os.path.join(SESSION, "cam2", "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
    pieces = pieces.merge(seg2[["file", "t_seg"]], on="file", how="left")
    pieces["idx"] = pieces.file.str.extract(r"_(\d{3})\.mp4").astype(int)
    pieces = pieces[pieces.idx <= LAST_PIECE]
    sig = pd.read_csv(os.path.join(HERE, "out", "signal_changes.csv"))
    sig["t"] = utc(sig.time_utc)
    tc, gc = VC.logged_green(sig, "6")
    day0 = pd.Timestamp("2026-11-05").timestamp()
    rc = reconnects(day0)

    ev, base = [], []
    for _, p in pieces.iterrows():
        pts, sc = VC.piece_frames(os.path.join(SESSION, "cam2", p.file))
        dt = np.diff(pts)
        base.append({"piece": p.file, "frames": len(pts), "pts_last_s": round(float(pts[-1]), 3),
                     "piece_len_csv_s": round(p.end - p.start, 3), "gaps_over_0.1s": int(np.sum(dt > 0.1)),
                     "max_gap_s": round(float(dt.max()), 3),
                     "pieces_minus_segments_s": round(float(t0 + p.start - p.t_seg), 3)})
        tv_a = t0 + p.start + pts          # time base A, as in the clock check
        tv_b = p.t_seg + pts               # time base B, per-piece segments.csv start
        on1, on2 = sc["h1"] > VC.GREEN_T, sc["h2"] > VC.GREEN_T
        c1 = changes(tv_a, on1)
        for i in changes(tv_a, on2):
            kind = bool(on2[i]); cand = tc[gc == kind]
            j = np.argmin(np.abs(cand - tv_a[i]))
            h1 = [k for k in c1 if on1[k] == kind and abs(tv_a[k] - tv_a[i]) < 2.0]
            conn = int(np.searchsorted(rc, cand[j]) - 1)
            ev.append({"piece": p.file, "frame": int(i), "pos_in_piece_s": round(float(pts[i]), 2),
                       "change": "to green" if kind else "from green",
                       "logged_utc": pd.Timestamp(cand[j], unit="s", tz="UTC").isoformat(),
                       "offset_A_s": round(float(tv_a[i] - cand[j]), 3), "offset_B_s": round(float(tv_b[i] - cand[j]), 3),
                       "h1_minus_h2_s": round(float(tv_a[h1[0]] - tv_a[i]), 3) if h1 else np.nan,
                       "connection": conn, "s_since_reconnect": round(float(cand[j] - rc[conn]), 1)})
        print(p.file, len(ev), flush=True)
    E, B = pd.DataFrame(ev), pd.DataFrame(base)
    E = E[np.abs(E.offset_A_s) < 5]      # a change with no logged partner within 5 s is listed apart
    E.to_csv(os.path.join(OUT, "d2_events.csv"), index=False); B.to_csv(os.path.join(OUT, "d3_timebase.csv"), index=False)

    S = d4_signal_log(sig)
    S6 = S[S.t.between(t0, t0 + pieces.end.max())]
    S6.to_csv(os.path.join(OUT, "d4_signal_log.csv"), index=False)
    frac = np.round((S6.t * 10) % 1, 2)

    def q(x):
        x = pd.Series(x).dropna()
        return {"n": int(len(x)), "median": round(float(x.median()), 3), "p10": round(float(x.quantile(.1)), 3),
                "p90": round(float(x.quantile(.9)), 3), "min": round(float(x.min()), 3), "max": round(float(x.max()), 3)}
    res = {
        "D1_h1_minus_h2_s": q(E.h1_minus_h2_s),
        "D2_offset_A_s": q(E.offset_A_s), "D2_offset_B_s": q(E.offset_B_s),
        "D2_by_kind": {k: q(g.offset_A_s) for k, g in E.groupby("change")},
        "D2_by_connection": {int(k): q(g.offset_A_s) for k, g in E.groupby("connection")},
        "D2_corr_offset_vs_pos_in_piece": round(float(E.offset_A_s.corr(E.pos_in_piece_s)), 3),
        "D2_corr_offset_vs_s_since_reconnect": round(float(E.offset_A_s.corr(E.s_since_reconnect)), 3),
        "D3_pieces_minus_segments_s": q(B.pieces_minus_segments_s), "D3_gaps_over_0.1s_total": int(B["gaps_over_0.1s"].sum()),
        "D3_frames": q(B.frames),
        "D4_rx_minus_time_s": q(S6.rx_minus_time_s),
        "D4_logged_time_tenths_fraction_counts": {str(k): int(v) for k, v in frac.value_counts().head(5).items()},
        "D4_step_between_logged_changes_min_s": round(float(np.diff(S6.t).min()), 3),
        "reconnects_utc": [pd.Timestamp(x, unit="s", tz="UTC").isoformat() for x in rc],
    }
    json.dump(res, open(os.path.join(OUT, "diag_result.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
