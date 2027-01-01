"""Clock investigation, diagnosis addition (PROTOCOL 2026-12-31): frozen (repeated) frames around each clock event.
A frame is a repeat when the mean absolute difference to the previous frame, on the whole frame scaled to 160 x 90 grey,
is below REPEAT_T. For each event in out/diag/d2_events.csv (pieces 000-029 only): repeats within +-1 s of the change.
Output: out/diag/d2_events_freeze.csv"""
import os, subprocess
import numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
V = os.path.join(HERE, "..", "..", "livetwin", "dataset", "2026-11-05_10-51", "cam2")
REPEAT_T = 0.05

def repeats(f, pos, w=1.0):
    t0 = max(0.0, pos - w - 0.2)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-i", os.path.join(V, f), "-t", f"{2 * w + 0.4:.3f}",
                          "-vf", "scale=160:90,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, 90, 160).astype(np.int16)
    d = np.abs(np.diff(a, axis=0)).mean(axis=(1, 2))
    return int(np.sum(d < REPEAT_T)), len(d)

if __name__ == "__main__":
    E = pd.read_csv(os.path.join(HERE, "out", "diag", "d2_events.csv"))
    r = [repeats(f, p) for f, p in zip(E.piece, E.pos_in_piece_s)]
    E["repeats_pm1s"] = [x[0] for x in r]; E["frames_pm1s"] = [x[1] for x in r]
    E.to_csv(os.path.join(HERE, "out", "diag", "d2_events_freeze.csv"), index=False)
    E["fresh"] = E.repeats_pm1s == 0
    for k, g in E.groupby("fresh"):
        print("fresh" if k else "frozen", len(g), "offset min/median/max", g.offset_A_s.min(), g.offset_A_s.median(), g.offset_A_s.max())
    print(E[["piece", "pos_in_piece_s", "offset_A_s", "repeats_pm1s", "frames_pm1s"]].to_string())
