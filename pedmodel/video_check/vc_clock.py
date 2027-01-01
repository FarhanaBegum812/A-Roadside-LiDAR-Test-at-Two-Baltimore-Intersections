"""Video check, step 2 (PROTOCOL 2026-12-31): clock check from far-side vehicle signal heads on camera 2.

  py -3.12 tools/pedmodel/video_check/vc_clock.py

Two heads are in view (lit lamps at about x 384, y 230 and x 460, y 236 in the 1280 x 720 frame). For each frame a head is
"green" when its brightest green-minus-red pixel in a small box exceeds GREEN_T. The phase each head shows is found by
agreement with the logged green sets on the first piece (no timing is fitted for that). Clock events: changes to or from
green of the head, the first one in the video and then each next one at least 10 minutes after the last accepted one, until
10. Video time = recording_started_utc + piece start (_pieces csv) + frame time in the piece. Offset = video - logged time.
Rule: go on only if the 10 offsets span <= 0.5 s.
Output: video_check/out/clock_table.csv, clock_result.json
"""
import json
import os
import subprocess

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.join(HERE, "..", "..", "livetwin", "dataset", "2026-11-05_10-51")
OUT = os.path.join(HERE, "out")
HEADS = {"h1": (384, 230), "h2": (460, 236)}
BOX = (6, 6)           # half-size of the box around the lamp (px)
GREEN_T = 50
MIN_GAP = 600.0


def piece_frames(path):
    """frame times (s, from piece start) and per-head green score"""
    pts = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "frame=best_effort_timestamp_time",
                          "-of", "csv=p=0", path], capture_output=True, text=True).stdout.split()
    pts = np.array([float(x) for x in pts if x and x != "N/A"])
    X0, Y0, W, H = 370, 216, 104, 30            # crop that holds both lamp boxes; memory stays a few MB per piece
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vsync", "passthrough", "-vf", f"crop={W}:{H}:{X0}:{Y0}",
                          "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    n = len(raw) // (W * H * 3)
    a = np.frombuffer(raw, np.uint8, n * W * H * 3).reshape(n, H, W, 3).astype(np.int16)
    score = {}
    for h, (x, y) in HEADS.items():
        b = a[:, y - Y0 - BOX[1]:y - Y0 + BOX[1] + 1, x - X0 - BOX[0]:x - X0 + BOX[0] + 1]
        score[h] = (b[..., 1] - b[..., 0]).reshape(n, -1).max(axis=1).astype(float)
    del raw
    m = min(n, len(pts))
    return pts[:m], {h: s[:m] for h, s in score.items()}


def logged_green(sig, phase):
    """change times (epoch) and state of 'phase is green' from the signal change list"""
    g = sig.green.fillna("").apply(lambda s: phase in s.split("-")).to_numpy()
    t = sig.t.to_numpy()
    k = np.r_[0, np.flatnonzero(g[1:] != g[:-1]) + 1]
    return t[k], g[k]


def state_at(tc, gc, t):
    i = np.searchsorted(tc, t, side="right") - 1
    return np.where(i >= 0, gc[np.clip(i, 0, None)], False)


def main():
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    t0 = pd.Timestamp(seg[seg.camera == "cam2"].recording_started_utc.iloc[0], tz="UTC").timestamp()
    pieces = pd.read_csv(os.path.join(SESSION, "cam2", "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
    sig = pd.read_csv(os.path.join(OUT, "signal_changes.csv"))
    sig["t"] = (pd.to_datetime(sig.time_utc) - pd.Timestamp("1970-01-01")).dt.total_seconds()
    # which phase each head shows: agreement on the first piece (no offset)
    pts, sc = piece_frames(os.path.join(SESSION, "cam2", pieces.file.iloc[0]))
    tv = t0 + pieces.start.iloc[0] + pts
    phase_of = {}
    for h in HEADS:
        on = sc[h] > GREEN_T
        best = max(("1", "2", "3", "4", "5", "6", "7", "8"),
                   key=lambda p: np.mean(state_at(*logged_green(sig, p), tv) == on))
        agree = float(np.mean(state_at(*logged_green(sig, best), tv) == on))
        phase_of[h] = (best, round(agree, 4), round(float(on.mean()), 3))
    print("head -> phase (agreement, share green):", phase_of, flush=True)
    use = max(HEADS, key=lambda h: phase_of[h][1])
    ph = phase_of[use][0]; tc, gc = logged_green(sig, ph)
    rows, last = [], -1e18
    for _, p in pieces.iterrows():
        if len(rows) >= 10:
            break
        pts, sc = piece_frames(os.path.join(SESSION, "cam2", p.file))
        tv = t0 + p.start + pts; on = sc[use] > GREEN_T
        for i in np.flatnonzero(on[1:] != on[:-1]) + 1:
            if tv[i] - last < MIN_GAP:
                continue
            # the logged change of the same kind nearest in time
            kind = bool(on[i]); cand = tc[gc == kind]
            j = np.argmin(np.abs(cand - tv[i])); off = tv[i] - cand[j]
            # stable: the video state holds for 1 s on both sides of the change
            w0, w1 = np.searchsorted(tv, tv[i] - 1.0), np.searchsorted(tv, tv[i] + 1.0)
            if not (np.all(on[w0:i] != kind) and np.all(on[i:w1] == kind)):
                continue
            rows.append({"piece": p.file, "frame": int(i), "video_utc": pd.Timestamp(tv[i], unit="s", tz="UTC").isoformat(),
                         "change": "to green" if kind else "from green", "logged_utc": pd.Timestamp(cand[j], unit="s", tz="UTC").isoformat(),
                         "offset_s": round(float(off), 3)})
            last = tv[i]; print(rows[-1], flush=True)
            break
    T = pd.DataFrame(rows); T.to_csv(os.path.join(OUT, "clock_table.csv"), index=False)
    span = float(T.offset_s.max() - T.offset_s.min())
    res = {"head": use, "phase": ph, "heads": phase_of, "events": len(T), "median_offset_s": float(T.offset_s.median()),
           "span_s": round(span, 3), "rule": "go on only if span <= 0.5 s", "passed": bool(len(T) == 10 and span <= 0.5)}
    json.dump(res, open(os.path.join(OUT, "clock_result.json"), "w"), indent=1); print(res)


if __name__ == "__main__":
    main()
