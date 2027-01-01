"""Video check: draw the sample and build the labelling packet (PROTOCOL 2026-12-31, amended rule and addenda).

  py -3.12 tools/pedmodel/video_check/vc_sample_sheets.py

Needs out/amended/clock_amended.json with accepted = true. Offset (video - LiDAR) = its median_all_s, for both cameras.
Population: complete crossings with a valid curb-entry time on the north, west and east crosswalks whose 20 s clip window
(after the shift) lies inside the video of both cameras. Draw: seed 20261231, 40 + 20 replacements, written to
out/amended/sample_key.csv BEFORE any clip is cut. Clip window: LiDAR entry + offset - 10 s + shift, 20 s, shift ~ U(-3, 3).
Packet (labelling_packet/): clips/<id>_cam1.mp4, <id>_cam2.mp4 with frame numbers burned in; plans/<id>.png; forms for
Labeller 1 and 2; INSTRUCTIONS.txt. The key (LiDAR times, frame times per clip) stays in out/amended/, not in the packet.
"""
import json
import os
import string
import subprocess

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = os.path.join(HERE, "..", "..", "livetwin", "dataset", "2026-11-05_10-51")
OUT = os.path.join(HERE, "out", "amended")
PACK = os.path.join(HERE, "labelling_packet")
SEED, N_MAIN, N_REPL = 20261231, 40, 20
CAMS = ("cam1", "cam2")
FONT = "C\\:/Windows/Fonts/arial.ttf"


def utc(s):
    return (pd.to_datetime(s) - pd.Timestamp("1970-01-01")).dt.total_seconds()


def cam_timeline(cam):
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    t0 = utc(seg[seg.camera == cam].recording_started_utc).min()
    p = pd.read_csv(os.path.join(SESSION, cam, "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
    p["t_start"] = t0 + p.start
    p["t_end"] = t0 + p.end
    return p.reset_index(drop=True)


_PTS = {}


def pts(cam, f):
    if (cam, f) not in _PTS:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries",
                              "frame=best_effort_timestamp_time", "-of", "csv=p=0", os.path.join(SESSION, cam, f)],
                             capture_output=True, text=True).stdout.split()
        _PTS[(cam, f)] = np.array([float(x) for x in out if x and x != "N/A"])
    return _PTS[(cam, f)]


def cut(cam, tl, w0, w1, dst):
    """clip [w0, w1) in video time; returns the video time of every output frame"""
    k = tl.index[(tl.t_end > w0) & (tl.t_start < w1)].tolist()
    times = np.concatenate([tl.t_start[i] + pts(cam, tl.file[i]) for i in k])
    keep = (times >= w0) & (times < w1)
    times = times[keep]
    lst = dst + ".txt"
    with open(lst, "w") as fh:
        for i in k:
            fh.write("file '" + os.path.abspath(os.path.join(SESSION, cam, tl.file[i])).replace("\\", "/") + "'\n")
    ss = w0 - tl.t_start[k[0]]
    vf = (f"drawtext=fontfile='{FONT}':text='frame %{{frame_num}}':x=w-260:y=h-50:fontsize=36:fontcolor=white:"
          f"box=1:boxcolor=black@0.7")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-ss", f"{ss:.4f}",
                    "-frames:v", str(len(times)), "-fps_mode", "passthrough", "-vf", vf, "-an",
                    "-c:v", "libx264", "-crf", "22", "-preset", "veryfast", dst], check=True)
    os.remove(lst)
    n = int(subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v", "-show_entries",
                            "stream=nb_read_frames", "-of", "csv=p=0", dst], capture_output=True, text=True).stdout.strip())
    if n != len(times):
        raise RuntimeError(f"{dst}: {n} frames written, {len(times)} expected")
    return times


def words(cw, direction, cws):
    c = np.array(cws[cw]["centreline"])
    a, b = (c[1], c[0]) if direction == "p1->p0" else (c[0], c[1])
    if cw in ("north", "south"):
        return f"{cw} crosswalk, walking from the {'east' if a[0] > b[0] else 'west'} side to the {'west' if a[0] > b[0] else 'east'} side"
    return f"{cw} crosswalk, walking from the {'north' if a[1] < b[1] else 'south'} side to the {'south' if a[1] < b[1] else 'north'} side"


def plan(ep, cws, dst):
    fig, ax = plt.subplots(figsize=(6, 6), dpi=110)
    for k, v in cws.items():
        poly = np.array(v["polygon"] + [v["polygon"][0]])
        ax.fill(poly[:, 0], poly[:, 1], color="#dddddd" if k != ep["crosswalk"] else "#ffe08a", zorder=1)
        cx, cy = np.mean(v["centreline"], axis=0)
        ax.text(cx, cy, k, ha="center", va="center", fontsize=9, color="#555555", zorder=2)
    tr = ep["traj"]
    m = (tr[:, 0] >= ep["t_curb_in"] - 5.0) & (tr[:, 0] <= ep["t_curb_in"] + 2.0)
    x, y = tr[m, 1], tr[m, 2]
    if len(x) >= 2:
        ax.plot(x, y, "-", color="#c0392b", lw=2.5, zorder=3)
        ax.annotate("", xy=(x[-1], y[-1]), xytext=(x[-2], y[-2]), arrowprops=dict(arrowstyle="->", color="#c0392b", lw=2.5), zorder=4)
        ax.plot(x[0], y[0], "o", color="#c0392b", zorder=4)
    ax.set_aspect("equal"); ax.invert_yaxis()      # map y grows to the south; north up
    ax.set_xlim(270, 340); ax.set_ylim(-545, -485)
    ax.set_xticks([]); ax.set_yticks([])
    ax.set_title("Person to label: red path (dot = 5 s before stepping off the curb)\nnorth is up; yellow = this crosswalk", fontsize=9)
    fig.savefig(dst, bbox_inches="tight"); plt.close(fig)


def main():
    clk = json.load(open(os.path.join(OUT, "clock_amended.json")))
    if not clk.get("accepted"):
        raise SystemExit("amended clock rule not accepted: the check stops (PROTOCOL)")
    off = float(clk["median_all_s"])
    d = pd.read_pickle(os.path.join(HERE, "out", "crossings_live.pkl"))
    cws, eps = d["crosswalks"], {e["episode_id"]: e for e in d["episodes"]}
    tls = {c: cam_timeline(c) for c in CAMS}
    lo = max(tl.t_start.min() for tl in tls.values()); hi = min(tl.t_end.max() for tl in tls.values())
    C = pd.read_csv(os.path.join(HERE, "out", "crossings_live.csv"))
    C = C[C.crosswalk.isin(["north", "west", "east"]) & C.t_curb_in.notna()].sort_values("episode_id").reset_index(drop=True)
    rng = np.random.default_rng(SEED)
    C["shift_s"] = rng.uniform(-3, 3, len(C))
    C["w0"] = C.t_curb_in + off - 10 + C.shift_s
    C["w1"] = C.w0 + 20
    C = C[(C.w0 >= lo) & (C.w1 <= hi)].reset_index(drop=True)
    order = rng.permutation(len(C))[:N_MAIN + N_REPL]
    S = C.iloc[order].reset_index(drop=True)
    S.insert(0, "order", np.arange(1, len(S) + 1))
    S.insert(1, "set", np.where(S.order <= N_MAIN, "sample", "replacement"))
    ids, letters = set(), np.array(list(string.ascii_uppercase))
    while len(ids) < len(S):
        ids.add("".join(rng.choice(letters, 4)))
    S.insert(2, "clip_id", sorted(ids, key=lambda _: rng.random()))
    S["offset_s"] = off
    S["population_n"] = len(C)
    os.makedirs(OUT, exist_ok=True)
    S.to_csv(os.path.join(OUT, "sample_key.csv"), index=False)        # written before any clip is cut
    print(f"population {len(C)}; sample key written ({len(S)})", flush=True)

    os.makedirs(os.path.join(PACK, "clips"), exist_ok=True); os.makedirs(os.path.join(PACK, "plans"), exist_ok=True)
    ftimes = {}
    for _, r in S.iterrows():
        for cam in CAMS:
            dst = os.path.join(PACK, "clips", f"{r.clip_id}_{cam}.mp4")
            ftimes[f"{r.clip_id}_{cam}"] = cut(cam, tls[cam], r.w0, r.w1, dst).tolist()
        plan(eps[r.episode_id], cws, os.path.join(PACK, "plans", f"{r.clip_id}.png"))
        print(r.order, r.clip_id, flush=True)
    json.dump(ftimes, open(os.path.join(OUT, "frame_times.json"), "w"))

    form = pd.DataFrame({"order": S.order, "clip_id": S.clip_id,
                         "what_to_look_for": [words(c, dr, cws) for c, dr in zip(S.crosswalk, S.direction)],
                         "screen_reason (blank, a, b or c)": "", "camera_used (cam1 or cam2)": "",
                         "first_frame_foot_on_roadway": "", "not_visible (yes/no)": "", "notes": ""})
    for L in ("Labeller1", "Labeller2"):
        form.to_csv(os.path.join(PACK, f"form_{L}.csv"), index=False)
    print("packet done", flush=True)


if __name__ == "__main__":
    main()
