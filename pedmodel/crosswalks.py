"""Crosswalk bands for the pedestrian model, from the LiDAR-fitted centrelines (livetwin/_check/crosswalk_lines.py).

  py -3.12 tools/pedmodel/crosswalks.py

Writes tools/pedmodel/crosswalks.json (polygons in CARLA metres) and crosswalks.png (bands over the pedestrian
density of the Nov 5 session), and prints how many pedestrian points each band holds at several widths.
Read-only on the recordings.
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HERE, "..", "livetwin", "_check", "_fit_cache")
HALF_WIDTH = 2.5                       # m each side of the centreline (assumption; checked at 1.5 and 3.5 below)
END_EXT = 1.0                          # m added beyond each fitted end


def band(p0, p1, half, ext=END_EXT):
    p0, p1 = np.array(p0), np.array(p1)
    d = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-d[1], d[0]])
    a, b = p0 - ext * d, p1 + ext * d
    return [a + half * n, b + half * n, b - half * n, a - half * n]


def inside(P, poly):
    a, b, _, d = [np.array(p) for p in poly]
    u, v = b - a, d - a
    t = (P - a) @ u / (u @ u); s = (P - a) @ v / (v @ v)
    return (t >= 0) & (t <= 1) & (s >= 0) & (s <= 1)


def vehicle_points():
    """MOVING vehicle positions (CARLA m, > 2 m/s over ~0.5 s within one sensor id) of the Nov 5 session, every 3rd;
    cached in _veh_nov5_moving.npy. Moving only: static clutter reported as a vehicle must not widen the roadway."""
    path = os.path.join(HERE, "_veh_nov5_moving.npy")
    if not os.path.exists(path):
        import math
        import sys
        import pandas as pd
        sys.path.insert(0, os.path.join(HERE, ".."))
        from livetwin.sites import get_site
        s = get_site("hillen-coldspring")
        d = pd.read_csv(os.path.join(HERE, "..", "livetwin", "dataset", "2026-11-05_10-51", "lidar.csv"),
                        usecols=["time", "id", "centerx", "centery", "classtype"])
        d = d[d.classtype.isin([1, 2, 3, 4, 5, 6, 7, 9, 15])]
        cx, cy = -d.centerx.values + s.off[0], -d.centery.values + s.off[1]   # same formula as Site.to_carla
        dn = cx * math.cos(s._t) - cy * math.sin(s._t); de = cy * math.cos(s._t) + cx * math.sin(s._t)
        r = math.radians(s.cal["rot_deg"]); c, sn = math.cos(r), math.sin(r)
        X = s.ox + c * de - sn * (-dn) + s.cal["dx"]; Y = s.oy + sn * de + c * (-dn) + s.cal["dy"]
        d = d.assign(X=X, Y=Y, t=(pd.to_datetime(d.time, format="ISO8601") - pd.Timestamp("1970-01-01")) / pd.Timedelta(seconds=1)).sort_values(["id", "t"])
        g = d.groupby("id"); dt = g.t.diff(5); sp = np.hypot(g.X.diff(5), g.Y.diff(5)) / dt
        mv = d[(sp > 2.0) & (dt < 1.0)]
        np.save(path, mv[["X", "Y"]].values[::3])
    return np.load(path)


def moving_peds():
    """WALKING pedestrian positions (CARLA m, 0.5-3 m/s over ~0.5 s within one sensor id), Nov 5; cached"""
    path = os.path.join(HERE, "_ped_nov5_moving.npy")
    if not os.path.exists(path):
        import math
        import sys
        import pandas as pd
        sys.path.insert(0, os.path.join(HERE, ".."))
        from livetwin.sites import get_site
        s = get_site("hillen-coldspring")
        d = pd.read_csv(os.path.join(HERE, "..", "livetwin", "dataset", "2026-11-05_10-51", "lidar.csv"),
                        usecols=["time", "id", "centerx", "centery", "classtype"])
        d = d[d.classtype.isin([0, 10, 11, 14, 16])]
        cx, cy = -d.centerx.values + s.off[0], -d.centery.values + s.off[1]
        dn = cx * math.cos(s._t) - cy * math.sin(s._t); de = cy * math.cos(s._t) + cx * math.sin(s._t)
        r = math.radians(s.cal["rot_deg"]); c, sn = math.cos(r), math.sin(r)
        X = s.ox + c * de - sn * (-dn) + s.cal["dx"]; Y = s.oy + sn * de + c * (-dn) + s.cal["dy"]
        d = d.assign(X=X, Y=Y, t=(pd.to_datetime(d.time, format="ISO8601") - pd.Timestamp("1970-01-01")) / pd.Timedelta(seconds=1)).sort_values(["id", "t"])
        g = d.groupby("id"); dt = g.t.diff(5); sp = np.hypot(g.X.diff(5), g.Y.diff(5)) / dt
        np.save(path, d[(sp > 0.5) & (sp < 3.0) & (dt < 1.0)][["X", "Y"]].values)
    return np.load(path)


BOXES = {"north": (291, 321, -534, -526), "south": (287, 316, -503, -495),     # same boxes as
         "west": (280, 290, -527, -503), "east": (316, 326, -526, -502)}         # livetwin/_check/crosswalk_lines.py


def refit_line(name, W, V, ref, half=2.5, iters=5, wait=2.5):
    """refit a crosswalk centreline to WALKING pedestrians (standing ones bias it towards the corners) inside the
    crosswalk's box from crosswalk_lines.py, trimming to +-half m of the line; ends `wait` m beyond the curbs found
    from moving vehicles"""
    x0, x1, y0, y1 = BOXES[name]
    Q = W[(W[:, 0] > x0) & (W[:, 0] < x1) & (W[:, 1] > y0) & (W[:, 1] < y1)]
    c = Q.mean(0); _, _, vt = np.linalg.svd(Q - c, full_matrices=False)
    d = vt[0] if vt[0] @ ref > 0 else -vt[0]                          # keep the original p0 -> p1 direction
    for _ in range(iters):
        n = np.array([-d[1], d[0]]); m = np.abs((Q - c) @ n) < half
        c = Q[m].mean(0); _, _, vt = np.linalg.svd(Q[m] - c, full_matrices=False)
        d = vt[0] if vt[0] @ d > 0 else -vt[0]
    a, b, _ = roadway_span(c - 25 * d, c + 25 * d, V)
    return (c + (a - 25 - wait) * d).tolist(), (c + (b - 25 + wait) * d).tolist(), int(m.sum())


def roadway_span(p0, p1, V, step=0.5, min_veh=20, min_gap=3.0):
    """curb-to-curb span along the centreline from where vehicles were detected (+-1 m of the line), and
    vehicle-free interior stretches >= min_gap (medians / refuges). The road map can't be used: its lanes leave
    out parts of these crossings and sit ~1 m off the LiDAR."""
    p0, p1 = np.array(p0), np.array(p1); L = np.linalg.norm(p1 - p0); d = (p1 - p0) / L; n = np.array([-d[1], d[0]])
    q = V - p0; s = q @ d; m = np.abs(q @ n) < 1.0
    bins = np.arange(-4, L + 4 + step, step); h = np.histogram(s[m], bins=bins)[0]
    occ = np.where(h >= min_veh)[0]
    a, b = float(bins[occ[0]]), float(bins[occ[-1] + 1])
    medians, run = [], None
    for i in range(occ[0], occ[-1] + 1):
        if h[i] < 5:
            run = i if run is None else run
        elif run is not None:
            if (i - run) * step >= min_gap: medians.append([float(bins[run]), float(bins[i])])
            run = None
    return a, b, medians


def main():
    lines = json.load(open(os.path.join(CACHE, "crosswalks.json")))
    P = np.load(os.path.join(CACHE, "peds.npy")); V = vehicle_points(); W = moving_peds()
    out = {}
    for k, ln in lines.items():                                       # refit to walking pedestrians only
        q0, q1, nw = refit_line(k, W, V, np.subtract(ln["p1"], ln["p0"]))
        ang = math.degrees(math.atan2(q1[1] - q0[1], q1[0] - q0[0]) - math.atan2(ln["p1"][1] - ln["p0"][1], ln["p1"][0] - ln["p0"][0]))
        print(f"  refit {k:5s}: {nw} walking points, turned {(ang + 180) % 360 - 180:+.1f} deg")
        ln["p0"], ln["p1"] = q0, q1
    print("pedestrian points (Nov 5, every 3rd frame) inside each band, by half-width:")
    for k, ln in lines.items():
        counts = {h: int(inside(P, band(ln["p0"], ln["p1"], h)).sum()) for h in (1.5, 2.5, 3.5)}
        length = float(np.linalg.norm(np.array(ln["p1"]) - np.array(ln["p0"])))
        a, b, med = roadway_span(ln["p0"], ln["p1"], V)
        print(f"  {k:5s} length {length:4.1f} m   " + "   ".join(f"+-{h} m: {c:6d}" for h, c in counts.items())
              + f"   roadway s {a:.1f}..{b:.1f} m, medians {med}")
        out[k] = {"centreline": [ln["p0"], ln["p1"]], "length_m": round(length, 2), "half_width_m": HALF_WIDTH,
                  "polygon": [list(map(float, p)) for p in band(ln["p0"], ln["p1"], HALF_WIDTH)],
                  "roadway_s": [a, b], "medians_s": med,
                  "roadway_source": "vehicle detections within 1 m of the centreline (>= 20 per 0.5 m bin), Nov 5"}
    json.dump({"source": "start: crosswalk_lines.py (all pedestrian points); refit to WALKING pedestrians (0.5-3 m/s) inside the crosswalk_lines.py boxes; ends 2.5 m beyond the curbs (moving vehicles); Nov 5", "frame": "CARLA m",
               "crosswalks": out}, open(os.path.join(HERE, "crosswalks.json"), "w"), indent=1)

    cx, cy, R, PX = 302.6, -516.2, 45.0, 12
    n = int(2 * R * PX); img = np.zeros((n, n))
    i = ((P[:, 1] - cy + R) * PX).astype(int); j = ((P[:, 0] - cx + R) * PX).astype(int)
    m = (i >= 0) & (i < n) & (j >= 0) & (j < n); np.add.at(img, (i[m], j[m]), 1)
    g = np.clip(np.log1p(img) / np.log1p(np.percentile(img[img > 0], 99)), 0, 1)
    rgb = np.zeros((n, n, 3)); rgb[..., 1] = g * 150; rgb[..., 2] = g * 255
    im = Image.fromarray(rgb.astype(np.uint8)); d = ImageDraw.Draw(im)
    px = lambda p: ((p[0] - cx + R) * PX, (p[1] - cy + R) * PX)
    for k in range(-int(R), int(R) + 1, 10):
        d.line([(0, (k + R) * PX), (n, (k + R) * PX)], fill=(70, 70, 70))
        d.line([((k + R) * PX, 0), ((k + R) * PX, n)], fill=(70, 70, 70))
    for k, c in out.items():
        d.polygon([px(p) for p in c["polygon"]], outline=(255, 210, 0), width=3)
        q = px(np.mean(c["polygon"], axis=0)); d.text((q[0] + 8, q[1] + 8), k, fill=(255, 255, 255))
    d.text((10, 10), f"crosswalk bands (+-{HALF_WIDTH} m) over Nov 5 pedestrian density, 10 m grid", fill=(255, 255, 255))
    im.save(os.path.join(HERE, "crosswalks.png")); print("saved crosswalks.json, crosswalks.png")


if __name__ == "__main__":
    main()
