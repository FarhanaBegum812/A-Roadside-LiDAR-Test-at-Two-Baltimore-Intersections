"""Manual vehicle clock rule, step 1 (PROTOCOL 2026-12-31): LiDAR events at the chosen lines, isolation, seeded draw.

  py -3.12 tools/pedmodel/video_check/vc_vehicle_line.py

Reads lidar.csv in parts (vehicle classes only), builds tracks with livetwin.conflicts.build_tracks (unchanged), finds the
time the FRONT EDGE of each eastbound vehicle box crosses the west band edge of the west crosswalk (camera 1) and of the
east crosswalk (camera 2). Filters: length 3.0-6.5 m, heading within 30 deg of east normal, speed > 5 m/s over +-1 s with
range <= 2 m/s, isolation (no other eastbound vehicle at the same line within ISO s). Draw: seed 20270101, 12 per
camera-half (pieces 000-029 / 030-059) from vehicles whose 20 s clip window fits inside both cameras' video.
Output: out/vehicle_manual/events_all.csv, vehicle_key.csv (PRIVATE: LiDAR times), draw_log.json
No video is compared with LiDAR here.
"""
import json
import os
import sys
from collections import OrderedDict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PM = os.path.dirname(HERE)
sys.path.insert(0, PM); sys.path.insert(0, os.path.join(PM, ".."))
from livetwin.conflicts import VEHICLE, build_tracks  # noqa: E402
from livetwin.sites import get_site  # noqa: E402
from livetwin.sources import Frame, Obj, parse_time  # noqa: E402

SESSION = os.path.join(PM, "..", "livetwin", "dataset", "2026-11-05_10-51")
OUT = os.path.join(HERE, "out", "vehicle_manual")
LINES = {"cam1": "west", "cam2": "east"}
SEED, PER_HALF, PROV_OFF = 20270101, 12, -0.70
ISO_STEPS = (12.0, 8.0, 6.0)


def band_edge(cw):
    p0, p1 = np.array(cw["centreline"][0]), np.array(cw["centreline"][1])
    d = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-d[1], d[0]])
    if n[0] < 0:
        n = -n                                     # n points east
    q = p0 - cw["half_width_m"] * n                # a point on the west band edge
    return q, n


def load_tracks():
    frames = OrderedDict()
    for c in pd.read_csv(os.path.join(SESSION, "lidar.csv"), chunksize=1_000_000, dtype=str, keep_default_na=False,
                         usecols=["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype"]):
        c = c[c.classtype.str.strip().isin(VEHICLE)]
        for r in c.itertuples(index=False):
            fr = frames.get(r.time)
            if fr is None:
                fr = frames[r.time] = Frame(parse_time(r.time), [], None, r.time)
            fr.objs.append(Obj(r.id, r.classtype.strip(), float(r.centerx), float(r.centery), float(r.rotation),
                               float(r.width), float(r.length)))
    frames = sorted(frames.values(), key=lambda fr: fr.t)
    return build_tracks(frames, get_site("hillen-coldspring"))


def events(tracks, q, n):
    out = []
    for tr in tracks:
        if tr.kind != "veh" or not (3.0 <= tr.l <= 6.5):
            continue
        h = np.radians(tr.hd); u = np.c_[np.cos(h), np.sin(h)]
        front = np.c_[tr.x, tr.y] + 0.5 * tr.l * u
        s = (front - q) @ n                                         # signed distance east of the line
        k = np.flatnonzero((s[:-1] < 0) & (s[1:] >= 0))
        for i in k:
            if tr.t[i + 1] - tr.t[i] > 0.25:
                continue
            te = tr.t[i] + (-s[i]) / (s[i + 1] - s[i]) * (tr.t[i + 1] - tr.t[i])
            vel = np.array([tr.vx[i], tr.vy[i]]); sp = float(np.hypot(*vel))
            if sp < 1e-6 or np.degrees(np.arccos(np.clip(vel @ n / sp, -1, 1))) > 30:
                continue
            w = (tr.t >= te - 1) & (tr.t <= te + 1)
            if w.sum() < 10:
                continue
            out.append({"track_id": tr.id, "t_lidar": float(te), "speed_ms": round(sp, 2),
                        "speed_min": round(float(tr.sp[w].min()), 2), "speed_max": round(float(tr.sp[w].max()), 2),
                        "length_m": round(tr.l, 2), "width_m": round(tr.w, 2), "cls": tr.cls})
    E = pd.DataFrame(out).sort_values("t_lidar").reset_index(drop=True)
    return E


def video_span():
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    span = {}
    for cam in ("cam1", "cam2"):
        t0 = (pd.to_datetime(seg[seg.camera == cam].recording_started_utc).min() - pd.Timestamp("1970-01-01")).total_seconds()
        p = pd.read_csv(os.path.join(SESSION, cam, "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
        p["idx"] = p.file.str.extract(r"_(\d{3})\.mp4", expand=False).astype(int)
        p = p[p.idx <= 59]
        span[cam] = (t0 + p.start.min(), t0 + p.end.max(), t0 + float(p[p.idx == 30].start.iloc[0]))
    return span


def main():
    os.makedirs(OUT, exist_ok=True)
    cws = json.load(open(os.path.join(PM, "crosswalks.json")))["crosswalks"]
    tracks = load_tracks()
    print(len(tracks), "tracks", flush=True)
    span = video_span()
    lo = max(s[0] for s in span.values()); hi = min(s[1] for s in span.values())
    rng = np.random.default_rng(SEED)
    allE, keys, log = [], [], {}
    for cam, cname in LINES.items():
        q, n = band_edge(cws[cname])
        E = events(tracks, q, n); E["camera"] = cam; E["crosswalk"] = cname
        steady = (E.speed_min > 5.0) & ((E.speed_max - E.speed_min) <= 2.0)
        t = E.t_lidar.to_numpy()
        gap = np.minimum(np.r_[np.inf, np.diff(t)], np.r_[np.diff(t), np.inf])     # to the nearest other eastbound crossing
        E["nearest_other_s"] = gap
        E["shift_s"] = rng.uniform(-3, 3, len(E))
        E["w0"] = E.t_lidar + PROV_OFF - 10 + E.shift_s; E["w1"] = E.w0 + 20
        inside = (E.w0 >= lo) & (E.w1 <= hi)
        E["half"] = np.where(E.t_lidar + PROV_OFF < span[cam][2], "000-029", "030-059")
        allE.append(E)
        log[cam] = {"events": int(len(E)), "steady": int(steady.sum()), "inside_video": int((steady & inside).sum())}
        for half in ("000-029", "030-059"):
            for iso in ISO_STEPS:
                pool = E[steady & inside & (E.half == half) & (E.nearest_other_s > iso)]
                if len(pool) >= PER_HALF:
                    break
            log[cam][half] = {"isolation_s": iso, "pool": int(len(pool))}
            pick = pool.iloc[np.sort(rng.permutation(len(pool))[:PER_HALF])].copy()
            pick["isolation_s"] = iso
            keys.append(pick)
    pd.concat(allE).to_csv(os.path.join(OUT, "events_all.csv"), index=False)
    K = pd.concat(keys).reset_index(drop=True)
    letters = np.array(list("ABCDEFGHJKLMNPQRSTUVWXYZ")); ids = []
    while len(ids) < len(K):
        c = "V" + "".join(rng.choice(letters, 3))
        if c not in ids:
            ids.append(c)
    K.insert(0, "clip_id", ids)
    K = K.sample(frac=1, random_state=SEED).reset_index(drop=True)          # labelling order mixes cameras and halves
    K.insert(0, "order", np.arange(1, len(K) + 1))
    K.to_csv(os.path.join(OUT, "vehicle_key.csv"), index=False)
    json.dump(log, open(os.path.join(OUT, "draw_log.json"), "w"), indent=1)
    print(json.dumps(log, indent=1))


if __name__ == "__main__":
    main()
