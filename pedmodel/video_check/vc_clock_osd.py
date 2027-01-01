"""Clock investigation, diagnosis addition (PROTOCOL 2026-12-31): the burned-in camera clock around each clock event.
The seconds digits of the overlay (full-frame crop 52 x 26 at x 728, y 2) change once per camera second. For each event of
out/diag/d2_events.csv (pieces 000-029 only), the frames within +-3 s where that crop changes are found; their spacing shows
whether the video runs evenly there, and their place in the video second (time base A, mod 1) shows the camera-clock phase.
Output: out/diag/d2_events_osd.csv"""
import os, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
V = os.path.join(HERE, "..", "..", "livetwin", "dataset", "2026-11-05_10-51", "cam2")
SESSION = os.path.join(HERE, "..", "..", "livetwin", "dataset", "2026-11-05_10-51")
X, Y, W, H = 728, 2, 52, 26
FPS = 15.0

def ticks(f, pos, w=3.0):
    t0 = max(0.0, pos - w)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", os.path.join(V, f), "-t", f"{2 * w:.3f}",
                          "-vf", f"crop={W}:{H}:{X}:{Y},format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, H, W).astype(np.int16)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    k = np.flatnonzero(d > 8) + 1                       # frame index (from t0) of each digit change
    k = k[np.r_[True, np.diff(k) > 3]] if len(k) else k  # one per change
    return t0, k

if __name__ == "__main__":
    E = pd.read_csv(os.path.join(HERE, "out", "diag", "d2_events.csv"))
    pieces = pd.read_csv(os.path.join(SESSION, "cam2", "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    T0 = (pd.to_datetime(seg[seg.camera == "cam2"].recording_started_utc).min() - pd.Timestamp("1970-01-01")).total_seconds()
    start = dict(zip(pieces.file, pieces.start))
    out = []
    for f, p in zip(E.piece, E.pos_in_piece_s):
        t0, k = ticks(f, p)
        tt = T0 + start[f] + t0 + k / FPS                 # video time (base A) of each tick, approx. frame grid
        sp = np.diff(k) / FPS
        out.append({"n_ticks": len(k), "tick_spacing_min_s": round(float(sp.min()), 3) if len(sp) else np.nan,
                    "tick_spacing_max_s": round(float(sp.max()), 3) if len(sp) else np.nan,
                    "tick_phase_s": round(float(np.median(tt % 1.0)), 3) if len(k) else np.nan})
    E = pd.concat([E, pd.DataFrame(out)], axis=1)
    E.to_csv(os.path.join(HERE, "out", "diag", "d2_events_osd.csv"), index=False)
    E["late"] = E.offset_A_s > -0.2
    print(E.groupby("late")[["n_ticks", "tick_spacing_min_s", "tick_spacing_max_s", "tick_phase_s"]].describe().T.to_string())
    print(E[["piece", "pos_in_piece_s", "offset_A_s", "n_ticks", "tick_spacing_min_s", "tick_spacing_max_s", "tick_phase_s"]].to_string())
