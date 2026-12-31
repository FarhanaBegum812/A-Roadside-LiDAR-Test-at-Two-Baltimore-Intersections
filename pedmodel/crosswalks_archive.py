"""Crosswalk bands for the Nov-Dec 2025 archive (sensor SENSOR_A_ID, archive calibration), refitted from archive data
with the same method as crosswalks.py (which stays the definition for the 2026 live sensor).

  py -3.12 tools/pedmodel/crosswalks_archive.py

Sample: every 3rd day of each development month, 07:00-19:00 local. Per file: walking pedestrians (0.5-3 m/s over
5 samples of one sensor id), moving vehicles (> 2 m/s, every 3rd point), all pedestrian points (every 5th, for the
picture). Each month is fitted separately and both together; the combined fit is written, and the month-to-month
difference is reported as a stability check.
Outputs: crosswalks_archive.json, crosswalks_archive.png, crosswalks_archive.md
"""
import json
import math
import os
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import crosswalks as CW  # noqa: E402
from crosswalks import HALF_WIDTH, band, inside, refit_line  # noqa: E402

CACHE = os.path.join(HERE, "_cache_archive"); os.makedirs(CACHE, exist_ok=True)
HOURS = (7, 19)
OCC_FRAC = 0.01          # a 0.5 m bin is roadway if it holds >= 1 % of the busy-bin level (95th pct of non-empty bins)


def roadway_span(p0, p1, V, step=0.5, min_gap=3.0, **_):
    """crosswalks.roadway_span with a threshold relative to the traffic volume. The fixed '>= 20 vehicles per bin'
    of crosswalks.py was set on one 6.75 h session; on weeks of data the thin tail of stray detections beyond the
    curb (< 0.5 % of the busy-bin level) passes it and pushed the south and east curbs 12-20 m out. Medians are
    interior runs >= min_gap of bins below the same threshold."""
    p0, p1 = np.array(p0), np.array(p1); L = np.linalg.norm(p1 - p0); d = (p1 - p0) / L; n = np.array([-d[1], d[0]])
    q = V - p0; s = q @ d; m = np.abs(q @ n) < 1.0
    bins = np.arange(-4, L + 4 + step, step); h = np.histogram(s[m], bins=bins)[0]
    thr = OCC_FRAC * np.percentile(h[h > 0], 95)
    occ = np.where(h >= thr)[0]
    a, b = float(bins[occ[0]]), float(bins[occ[-1] + 1])
    medians, run = [], None
    for i in range(occ[0], occ[-1] + 1):
        if h[i] < thr:
            run = i if run is None else run
        elif run is not None:
            if (i - run) * step >= min_gap: medians.append([float(bins[run]), float(bins[i])])
            run = None
    return a, b, medians


CW.roadway_span = roadway_span          # refit_line() looks it up in its module at call time


def points(f):
    s = A.archive_site()
    try:
        d = A.read_points(f, s)
    except Exception as e:                                       # noqa: BLE001
        return f, None, str(e)
    d = d.sort_values(["id", "t"]); g = d.groupby("id")
    dt = g.t.diff(5).values; sp = np.hypot(g.X.diff(5).values, g.Y.diff(5).values) / dt
    ok = dt < 1.0
    ped = d.cls.isin(A.PED).values; veh = d.cls.isin(A.VEH).values
    W = d[ped & ok & (sp > 0.5) & (sp < 3.0)][["X", "Y"]].values
    V = d[veh & ok & (sp > 2.0)][["X", "Y"]].values[::3]
    P = d[ped][["X", "Y"]].values[::5]
    return f, (W.astype(np.float32), V.astype(np.float32), P.astype(np.float32)), None


def month_points(month):
    path = os.path.join(CACHE, f"cw_points_{month}.npz")
    if os.path.exists(path):
        z = np.load(path); return z["W"], z["V"], z["P"], int(z["nfiles"])
    days = A.by_local_day(A.dev_files(month)); keep = sorted(days)[::3]
    files = [f for d in keep for f in days[d] if HOURS[0] <= A.file_start_local(f).hour < HOURS[1]]
    print(f"{month}: {len(keep)} days, {len(files)} files", flush=True)
    W, V, P, err = [], [], [], []
    with Pool(16) as pool:
        for f, r, e in pool.imap_unordered(points, files, chunksize=4):
            if r is None: err.append((f, e)); continue
            W.append(r[0]); V.append(r[1]); P.append(r[2])
    if err: print(f"  {len(err)} unreadable files, e.g. {err[0]}")
    W, V, P = np.vstack(W), np.vstack(V), np.vstack(P)
    np.savez(path, W=W, V=V, P=P, nfiles=len(files), days=np.array([str(d) for d in keep]))
    return W, V, P, len(files)


def fit(W, V, ref):
    out = {}
    for k, c in ref.items():
        p0, p1 = c["centreline"]
        q0, q1, nw = refit_line(k, W.astype(float), V.astype(float), np.subtract(p1, p0))
        a, b, med = roadway_span(q0, q1, V.astype(float))
        L = float(np.linalg.norm(np.subtract(q1, q0)))
        out[k] = {"centreline": [q0, q1], "length_m": round(L, 2), "half_width_m": HALF_WIDTH,
                  "polygon": [list(map(float, p)) for p in band(q0, q1, HALF_WIDTH)],
                  "roadway_s": [a, b], "medians_s": med, "walking_points": nw}
    return out


def angle(c):
    (x0, y0), (x1, y1) = c["centreline"]; return math.degrees(math.atan2(y1 - y0, x1 - x0))


def offset(c, r):
    """perpendicular distance between two centrelines at r's midpoint"""
    p0, p1 = np.array(c["centreline"]); d = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-d[1], d[0]])
    return float((np.mean(r["centreline"], axis=0) - p0) @ n)


def main():
    ref = json.load(open(os.path.join(HERE, "crosswalks.json")))["crosswalks"]       # live-sensor fit: direction only
    pts = {m: month_points(m) for m in A.DEV_MONTHS}
    fits = {m: fit(*pts[m][:2], ref) for m in A.DEV_MONTHS}
    W = np.vstack([pts[m][0] for m in A.DEV_MONTHS]); V = np.vstack([pts[m][1] for m in A.DEV_MONTHS])
    P = np.vstack([pts[m][2] for m in A.DEV_MONTHS])
    allfit = fit(W, V, ref)

    md = ["# Crosswalks for the Nov-Dec 2025 archive", "",
          f"Archive calibration {A.ARCHIVE_CAL}. Sample: every 3rd day, {HOURS[0]:02d}:00-{HOURS[1]:02d}:00 local; "
          + ", ".join(f"{m}: {pts[m][3]} files, {len(pts[m][0])} walking points, {len(pts[m][1])} moving-vehicle points" for m in A.DEV_MONTHS) + ".", "",
          "| crosswalk | length (m) | roadway s (m) | medians s (m) | angle (deg) | Nov vs Dec: angle / offset / length | vs live-sensor fit: angle / offset |",
          "|---|---|---|---|---|---|---|"]
    for k, c in allfit.items():
        n, d = fits["2025-11"][k], fits["2025-12"][k]
        md.append(f"| {k} | {c['length_m']} | {c['roadway_s'][0]:.1f}-{c['roadway_s'][1]:.1f} | {c['medians_s']} | {angle(c):.1f} | "
                  f"{angle(n) - angle(d):+.1f} / {offset(n, d):+.2f} m / {n['length_m'] - d['length_m']:+.1f} m | "
                  f"{angle(c) - angle(ref[k]):+.1f} / {offset(c, ref[k]):+.2f} m |")
    md += ["", "Month rows (roadway s, medians):"]
    for m in A.DEV_MONTHS:
        md.append(f"- {m}: " + "; ".join(f"{k} {c['roadway_s'][0]:.1f}-{c['roadway_s'][1]:.1f} {c['medians_s']}" for k, c in fits[m].items()))
    md += ["", "Pedestrian points (every 5th) inside each band, by half-width: " + "; ".join(
        f"{k} " + "/".join(str(int(inside(P.astype(float), band(*c['centreline'], h)).sum())) for h in (1.5, 2.5, 3.5))
        for k, c in allfit.items()) + " (+-1.5 / 2.5 / 3.5 m)."]
    open(os.path.join(HERE, "crosswalks_archive.md"), "w").write("\n".join(md) + "\n"); print("\n".join(md))
    for c in allfit.values():
        c["roadway_source"] = "moving vehicles within 1 m of the centreline (>= 1 % of the busy-bin level per 0.5 m bin), Nov-Dec 2025 sample"
    json.dump({"source": "crosswalks.py method on the Nov-Dec 2025 archive (crosswalks_archive.py)", "frame": "CARLA m",
               "calibration": A.ARCHIVE_CAL, "crosswalks": allfit,
               "per_month": fits}, open(os.path.join(HERE, "crosswalks_archive.json"), "w"), indent=1)

    from PIL import Image, ImageDraw
    cx, cy, R, PX = 302.6, -516.2, 45.0, 12
    n = int(2 * R * PX); img = np.zeros((n, n))
    i = ((P[:, 1] - cy + R) * PX).astype(int); j = ((P[:, 0] - cx + R) * PX).astype(int)
    m = (i >= 0) & (i < n) & (j >= 0) & (j < n); np.add.at(img, (i[m], j[m]), 1)
    g = np.clip(np.log1p(img) / np.log1p(np.percentile(img[img > 0], 99)), 0, 1)
    rgb = np.zeros((n, n, 3)); rgb[..., 1] = g * 150; rgb[..., 2] = g * 255
    im = Image.fromarray(rgb.astype(np.uint8)); dr = ImageDraw.Draw(im)
    px = lambda p: ((p[0] - cx + R) * PX, (p[1] - cy + R) * PX)
    for k in range(-int(R), int(R) + 1, 10):
        dr.line([(0, (k + R) * PX), (n, (k + R) * PX)], fill=(70, 70, 70)); dr.line([((k + R) * PX, 0), ((k + R) * PX, n)], fill=(70, 70, 70))
    for k, c in ref.items():
        dr.polygon([px(p) for p in c["polygon"]], outline=(150, 150, 150), width=1)
    for k, c in allfit.items():
        dr.polygon([px(p) for p in c["polygon"]], outline=(255, 210, 0), width=3)
        p0, p1 = np.array(c["centreline"]); dd = (p1 - p0) / np.linalg.norm(p1 - p0)
        for a, b in [c["roadway_s"]] + c["medians_s"]:
            for sv in (a, b):
                q = p0 + sv * dd; dr.ellipse([px(q)[0] - 4, px(q)[1] - 4, px(q)[0] + 4, px(q)[1] + 4], fill=(255, 80, 80))
        q = px(np.mean(c["polygon"], axis=0)); dr.text((q[0] + 8, q[1] + 8), k, fill=(255, 255, 255))
    dr.text((10, 10), "archive crosswalk bands (yellow; grey = live-sensor fit) over Nov-Dec 2025 pedestrian density; red = curbs/median edges", fill=(255, 255, 255))
    im.save(os.path.join(HERE, "crosswalks_archive.png")); print("saved crosswalks_archive.json/.png/.md")


if __name__ == "__main__":
    main()
