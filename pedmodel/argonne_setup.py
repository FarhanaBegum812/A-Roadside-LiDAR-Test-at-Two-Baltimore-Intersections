"""Argonne steps 1-4 (PROTOCOL "Argonne: locked test between sites"): site centre, crosswalk geometry and phase mapping
from the GEOMETRY WEEK (Nov 1-7, 07-19 h; positions and directions only), R and the unknown-signal list from the TEST
DAYS' SIGNAL COLUMNS only. No crossing, waiting, timing or speed statistic of pedestrians is computed or printed.

  py -3.12 pedmodel/argonne_setup.py

1. Road axes: the two dominant travel directions of moving vehicles (> 2 m/s); each axis line = the median
   perpendicular offset of the vehicles moving along it; centre = the axes' intersection; road half-width = p99 of the
   perpendicular offsets + 1 m.
2. Crosswalks: on each leg, walking pedestrians (0.5-3 m/s) on the road (within half-width + 2 m of the axis) moving
   across it (|cos| to the axis < 0.5), beyond the other road's half-width and within 50 m of the centre; the peak of
   their positions along the leg (0.5 m bins, smoothed over 2 m) = the crosswalk; legs with < 300 such points have
   none. The band is then refitted as crosswalks.refit_line does (SVD on the points within 3 m of the peak, trimmed to
   +-2.5 m, 5 iterations) and its curbs and medians found from moving vehicles (crosswalks_archive.roadway_span).
3. Phase mapping: for vehicles moving along each axis within 40 m of the centre, the share of points seen while 2+6 vs
   4+8 are green; the pair that dominates an axis is that road's through pair; crosswalks crossing road A take
   P = road B's pair, X = road A's pair.
4. Signals of the test days (Nov 8-30, columns only): R per P pair = median of end of P green -> next P green (< 300 s);
   unknown intervals by the PROTOCOL rule.
Outputs: _argonne/site.json, crosswalks_argonne.json, signal_unknown.json, setup.md, crosswalks_argonne.png
"""
import json
import math
import os
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import argonne_reader as AR  # noqa: E402
import crosswalks_archive as CWA  # noqa: E402
from crosswalks import HALF_WIDTH, band  # noqa: E402

TZ = "America/New_York"; PAIRS = {"2-6": {"2", "6"}, "4-8": {"4", "8"}}


def geo_points(f):
    if not 7 <= A.file_start_local(f).hour < 19:
        return None
    d = pd.read_csv(f, usecols=["time", "id", "centerx", "centery", "classtype", "green"], dtype={"id": str, "green": str},
                    keep_default_na=False, na_values={"centerx": [""], "centery": [""]}).dropna(subset=["centerx", "centery"])
    d = d[d.id != ""]; d["t"] = A.epoch(d.time); d["cls"] = pd.to_numeric(d.classtype, errors="coerce")
    d = d.sort_values(["id", "t"]); g = d.groupby("id")
    dt = g.t.diff(5).to_numpy(); vx = g.centerx.diff(5).to_numpy() / dt; vy = g.centery.diff(5).to_numpy() / dt
    sp = np.hypot(vx, vy); ok = dt < 1.0
    ped = d.cls.isin(A.PED).to_numpy(); veh = d.cls.isin(A.VEH).to_numpy()
    xy = d[["centerx", "centery"]].to_numpy()
    w = ped & ok & (sp > 0.5) & (sp < 3.0); v = veh & ok & (sp > 2.0)
    vi = np.where(v)[0][::3]
    gr = d.green.to_numpy()[vi]
    pair = np.array([2 if PAIRS["2-6"] <= set(s.split("-")) else 4 if PAIRS["4-8"] <= set(s.split("-")) else 0 for s in gr], np.int8)
    return (np.c_[xy[w], vx[w], vy[w]].astype(np.float32), np.c_[xy[vi], vx[vi], vy[vi]].astype(np.float32), pair)


def sig_points(f):
    d = pd.read_csv(f, usecols=["time", "green", "yellow", "red"], dtype=str, keep_default_na=False).drop_duplicates("time")
    return d


def axes(V):
    ang = np.degrees(np.arctan2(V[:, 3], V[:, 2])) % 180.0
    h, e = np.histogram(ang, bins=90, range=(0, 180)); k = np.convolve(np.r_[h[-2:], h, h[:2]], np.ones(5), "valid")
    a1 = int(np.argmax(k)); m = np.ones(90, bool)
    for j in range(-15, 16):
        m[(a1 + j) % 90] = False
    a2 = int(np.argmax(np.where(m, k, -1)))
    out = []
    for a in (a1, a2):
        th = math.radians(e[a] + 1.0); d = np.array([math.cos(th), math.sin(th)]); n = np.array([-d[1], d[0]])
        sel = np.abs(((ang - (e[a] + 1.0) + 90) % 180) - 90) < 10
        off = V[sel, :2] @ n; c = float(np.median(off))
        out.append({"d": d, "n": n, "c": c, "half": float(np.percentile(np.abs(off - c), 99) + 1.0), "sel": sel})
    A_, B_ = out; M = np.array([A_["n"], B_["n"]]); center = np.linalg.solve(M, [A_["c"], B_["c"]])
    return out, center


def find_crosswalks(W, V, ax, center):
    out = {}
    for i, a in enumerate(ax):
        b = ax[1 - i]; rel = W[:, :2] - center
        s = rel @ a["d"]; perp = rel @ a["n"]
        wd = W[:, 2:4] / np.maximum(np.hypot(W[:, 2], W[:, 3]), 1e-6)[:, None]
        across = np.abs(wd @ a["d"]) < 0.5
        for sign, tag in ((1, "pos"), (-1, "neg")):
            ss = sign * s; m = across & (np.abs(perp) < a["half"] + 2) & (ss > b["half"]) & (ss < 50)
            if m.sum() < 300:
                continue
            h, e = np.histogram(ss[m], bins=np.arange(0, 50.5, 0.5)); hs = np.convolve(h, np.ones(5) / 5, "same")
            pk = float(e[int(np.argmax(hs))] + 0.25)
            Q = W[m & (np.abs(ss - pk) < 3.0), :2].astype(float)
            if len(Q) < 300:
                continue
            c = Q.mean(0); _, _, vt = np.linalg.svd(Q - c, full_matrices=False); d = vt[0]
            for _ in range(5):
                nn = np.array([-d[1], d[0]]); mm = np.abs((Q - c) @ nn) < 2.5
                c = Q[mm].mean(0); _, _, vt = np.linalg.svd(Q[mm] - c, full_matrices=False); d = vt[0] if vt[0] @ d > 0 else -vt[0]
            lo, hi, _ = CWA.roadway_span(c - 25 * d, c + 25 * d, V[:, :2].astype(float))
            q0, q1 = c + (lo - 25 - 2.5) * d, c + (hi - 25 + 2.5) * d
            ra, rb, med = CWA.roadway_span(q0, q1, V[:, :2].astype(float))
            name = f"road{'AB'[i]}_{tag}"
            out[name] = {"centreline": [q0.tolist(), q1.tolist()], "length_m": round(float(np.linalg.norm(q1 - q0)), 2), "half_width_m": HALF_WIDTH,
                         "polygon": [list(map(float, p)) for p in band(q0, q1, HALF_WIDTH)], "roadway_s": [ra, rb], "medians_s": med,
                         "walking_points": int(mm.sum()), "crosses_road": "AB"[i], "peak_along_leg_m": round(pk, 1)}
    return out


def signal_rule(S):
    """PROTOCOL unknown-signal rule on the signal columns; returns intervals [start, end) and the change table"""
    S["t"] = A.epoch(S.time); S = S.sort_values("t").drop_duplicates("t").reset_index(drop=True)
    t = S.t.to_numpy(); G = [frozenset(x for x in g.split("-") if x) for g in S.green]; Y = [frozenset(x for x in y.split("-") if x) for y in S.yellow]
    Rd = [frozenset(x for x in r.split("-") if x) for r in S.red]
    blank = np.array([not (g or y or r) for g, y, r in zip(G, Y, Rd)])
    st = [(g, y) for g, y in zip(G, Y)]
    ch = np.r_[True, np.array([st[i] != st[i - 1] for i in range(1, len(st))], bool)] & ~blank
    tc = t[ch]; iv = []
    state = lambda i, p: "G" if p in G[i] else "Y" if p in Y[i] else "R" if p in Rd[i] else "-"   # noqa: E731
    for k in np.where(np.diff(tc) > 120)[0]:
        a, b = tc[k], tc[k + 1]; i = int(np.searchsorted(t, b)); rec = b
        for p in ("2", "4", "6", "8"):
            s0 = state(i, p); j = i + 1
            while j < len(t) and state(j, p) == s0:
                j += 1
            rec = max(rec, t[j] if j < len(t) else t[-1])
        iv.append((float(a), float(rec)))
    run = None                                                  # blank stretches
    for i, bl in enumerate(blank):
        if bl and run is None:
            run = t[i - 1] if i else t[i]
        if not bl and run is not None:
            iv.append((float(run), float(t[i]))); run = None
    nog = np.array([not g for g in G]) & ~blank; yel = np.array([bool(y) for y in Y])
    for mask in (nog, yel):                                     # impossible holds > 10 s
        idx = np.where(np.diff(np.r_[0, mask.astype(int), 0]))[0].reshape(-1, 2)
        for i0, i1 in idx:
            if t[min(i1, len(t) - 1)] - t[i0] > 10:
                iv.append((float(t[i0]), float(t[min(i1, len(t) - 1)])))
    iv.sort(); M = []
    for a, b in iv:
        if M and a <= M[-1][1]:
            M[-1][1] = max(M[-1][1], b)
        else:
            M.append([a, b])
    return [(float(a), float(b)) for a, b in M], S, G


def red_lengths(t, G, pair):
    on = np.array([pair <= g for g in G]); st = t[1:][~on[:-1] & on[1:]]; en = t[1:][on[:-1] & ~on[1:]]
    j = np.searchsorted(st, en); ok = j < len(st); d = st[j[ok]] - en[ok]; d = d[d < 300]
    k = np.searchsorted(en, st); ok2 = k < len(en); gdur = en[k[ok2]] - st[ok2]; gdur = gdur[gdur < 300]
    return float(np.median(d)), int(len(d)), float(np.median(gdur))


def main():
    gf = AR.files("geometry"); tf = AR.files("test")
    with Pool(8) as pool:
        r = [x for x in pool.map(geo_points, gf, chunksize=4) if x is not None]
    W = np.vstack([x[0] for x in r]); V = np.vstack([x[1] for x in r]); pair = np.concatenate([x[2] for x in r])
    ax, center = axes(V)
    json.dump({"sensor": "SENSOR_B_ID", "frame": "sensor metres (identity)", "center": center.tolist(),
               "axes": [{"dir": a["d"].tolist(), "offset": a["c"], "half_width": a["half"]} for a in ax]}, open(AR.SITE_FILE, "w"), indent=1)
    cws = find_crosswalks(W, V, ax, center)
    # phase mapping
    mapping, mtab = {}, []
    road_pair = {}
    for i, a in enumerate(ax):
        rel = V[:, :2] - center; m = a["sel"] & (np.abs(rel @ a["d"]) < 40) & (np.abs(rel @ a["n"]) < a["half"])
        n26, n48 = int((pair[m] == 2).sum()), int((pair[m] == 4).sum())
        road_pair["AB"[i]] = "2-6" if n26 > n48 else "4-8"; mtab.append((("AB")[i], n26, n48))
    for k, c in cws.items():
        a = c["crosses_road"]; b = "B" if a == "A" else "A"
        mapping[k] = {"P": sorted(PAIRS[road_pair[b]]), "X": sorted(PAIRS[road_pair[a]])}
    # signals of the test days
    with Pool(8) as pool:
        S = pd.concat(pool.map(sig_points, tf, chunksize=8), ignore_index=True)
    U, S, G = signal_rule(S)
    t = S.t.to_numpy(); Rr = {}
    for pk, ps in PAIRS.items():
        Rr[pk] = red_lengths(t, G, ps)
    for k in cws:
        mapping[k]["R"] = Rr["-".join(mapping[k]["P"])][0]
    json.dump({"source": "argonne_setup.py (PROTOCOL Argonne rules); geometry week Nov 1-7 2025, 07-19 h", "frame": "sensor metres",
               "crosswalks": cws, "mapping": mapping}, open(AR.CW_FILE, "w"), indent=1)
    json.dump({"version": 1, "rule": "PROTOCOL Argonne: signal columns, > 120 s without a change of the green/yellow sets or blank, until "
               "phases 2/4/6/8 have each changed; no phase green or any yellow > 10 s", "intervals_epoch_s": U}, open(AR.UNKNOWN, "w"), indent=1)
    dur = sum(b - a for a, b in U) / 3600
    md = ["# Argonne setup (geometry week positions; test-day signal columns; no pedestrian statistic)", "",
          f"Geometry week: {len(r)} daytime files, {len(W):,} walking points, {len(V):,} moving-vehicle points.",
          f"Centre (sensor m): {center[0]:.1f}, {center[1]:.1f}. Axes: " + "; ".join(
              f"road {'AB'[i]} direction {math.degrees(math.atan2(a['d'][1], a['d'][0])):.1f} deg, half-width {a['half']:.1f} m" for i, a in enumerate(ax)), "",
          "Phase mapping (moving-vehicle points along each road while a pair is green): " + "; ".join(
              f"road {a}: 2+6 {x:,}, 4+8 {y:,} -> {road_pair[a]}" for a, x, y in mtab), "",
          "| crosswalk | crosses road | length curb to curb (m) | median(s) along the line (m) | walking points in band | P | X | R (s) |",
          "|---|---|---|---|---|---|---|---|"]
    for k, c in cws.items():
        md.append(f"| {k} | {c['crosses_road']} | {c['roadway_s'][1] - c['roadway_s'][0]:.1f} | {c['medians_s'] or 'none'} | {c['walking_points']:,} | "
                  f"{'+'.join(mapping[k]['P'])} | {'+'.join(mapping[k]['X'])} | {mapping[k]['R']:.1f} |")
    md += ["", "Signals, test days (Nov 8-30): " + "; ".join(f"pair {k}: median red {v[0]:.1f} s (n {v[1]}), median green {v[2]:.1f} s" for k, v in Rr.items()),
           f"Unknown-signal intervals: {len(U)}, total {dur:.2f} h of {23 * 24} h."]
    open(os.path.join(AR.BASE, "setup.md"), "w", encoding="utf-8").write("\n".join(md) + "\n"); print("\n".join(md))
    from PIL import Image, ImageDraw
    cx, cy, Rad, PX = center[0], center[1], 50.0, 10; n = int(2 * Rad * PX)
    img = np.zeros((n, n)); vimg = np.zeros((n, n))
    for P_, im in ((W, img), (V, vimg)):
        i = ((cy + Rad - P_[:, 1]) * PX).astype(int); j = ((P_[:, 0] - cx + Rad) * PX).astype(int)
        ok = (i >= 0) & (i < n) & (j >= 0) & (j < n); np.add.at(im, (i[ok], j[ok]), 1)
    nz = lambda a: np.clip(np.log1p(a) / np.log1p(max(np.percentile(a[a > 0], 99), 1)), 0, 1)   # noqa: E731
    rgb = np.zeros((n, n, 3)); rgb[..., 0] = nz(vimg) * 120; rgb[..., 1] = nz(img) * 200; rgb[..., 2] = nz(img) * 255
    imo = Image.fromarray(rgb.astype(np.uint8)); dr = ImageDraw.Draw(imo); px = lambda p: ((p[0] - cx + Rad) * PX, (cy + Rad - p[1]) * PX)   # noqa: E731
    for k, c in cws.items():
        dr.polygon([px(p) for p in c["polygon"]], outline=(255, 210, 0), width=3)
        p0, p1 = np.array(c["centreline"]); dd = (p1 - p0) / np.linalg.norm(p1 - p0)
        for a_, b_ in [c["roadway_s"]] + c["medians_s"]:
            for sv in (a_, b_):
                q = px(p0 + sv * dd); dr.ellipse([q[0] - 4, q[1] - 4, q[0] + 4, q[1] + 4], fill=(255, 80, 80))
        q = px(np.mean(c["polygon"], axis=0)); dr.text((q[0] + 8, q[1] + 8), k, fill=(255, 255, 255))
    dr.text((10, 10), "Argonne geometry week: vehicles (red), walking pedestrians (cyan), crosswalk bands (yellow), curbs/medians (red dots); y up", fill=(255, 255, 255))
    imo.save(os.path.join(AR.BASE, "crosswalks_argonne.png")); print("saved", AR.BASE)


if __name__ == "__main__":
    main()
