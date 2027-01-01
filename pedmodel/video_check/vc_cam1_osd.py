"""Camera 1 vs camera 2 timing from the burned-in clocks (PROTOCOL 2026-12-31, addendum before any camera 1 reading).
At the first 30 events of out/diag/d2_events.csv, the median place of the second ticks in the video second (time base A)
on each camera; difference camera 1 - camera 2. Output: out/amended/cam1_vs_cam2.csv, cam1_vs_cam2.json"""
import json, os
import numpy as np, pandas as pd
import vc_clock_osd as O
HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = O.SESSION

def phase(cam, f, pos):
    O.V = os.path.join(SESSION, cam)
    t0, k = O.ticks(f.replace("cam2", cam), pos)
    pieces = pd.read_csv(os.path.join(SESSION, cam, "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    T0 = (pd.to_datetime(seg[seg.camera == cam].recording_started_utc).min() - pd.Timestamp("1970-01-01")).total_seconds()
    st = dict(zip(pieces.file, pieces.start))[f.replace("cam2", cam)]
    tt = T0 + st + t0 + k / O.FPS
    return float(np.median(tt % 1.0)) if len(k) else np.nan

if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "out", "amended"), exist_ok=True)
    E = pd.read_csv(os.path.join(HERE, "out", "diag", "d2_events.csv")).head(30)
    rows = []
    for f, p in zip(E.piece, E.pos_in_piece_s):
        a, b = phase("cam1", f, p), phase("cam2", f, p)
        d = (a - b + 0.5) % 1.0 - 0.5
        rows.append({"piece": f, "pos_s": p, "cam1_phase": round(a, 3), "cam2_phase": round(b, 3), "cam1_minus_cam2_s": round(d, 3)})
    R = pd.DataFrame(rows); R.to_csv(os.path.join(HERE, "out", "amended", "cam1_vs_cam2.csv"), index=False)
    res = {"n": int(R.cam1_minus_cam2_s.notna().sum()), "median_s": round(float(R.cam1_minus_cam2_s.median()), 3),
           "min_s": float(R.cam1_minus_cam2_s.min()), "max_s": float(R.cam1_minus_cam2_s.max()),
           "within_0.10": bool(abs(R.cam1_minus_cam2_s.median()) <= 0.10)}
    json.dump(res, open(os.path.join(HERE, "out", "amended", "cam1_vs_cam2.json"), "w"), indent=1); print(res)
