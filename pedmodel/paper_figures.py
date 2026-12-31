"""Paper figures (style b: Cold Spring Ln (first site) blue, Argonne orange, Okabe-Ito palette). Vector PDF + 600 dpi PNG.

  py -3.12 pedmodel/paper_figures.py [fig ...]     (default: all)

Inputs: output/paper/figdata (paper_figdata.py), saved run outputs, frozen parameters, crosswalk geometry, the Hillen
digital-twin render (livetwin/_check/calibrated_oblique.png). Output: output/paper/figures/
"""
import json
import math
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, LogNorm  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon, Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FD = os.path.join(HERE, "output", "paper", "figdata"); OUT = os.path.join(HERE, "output", "paper", "figures"); os.makedirs(OUT, exist_ok=True)
JAN = os.path.join(HERE, "output", "phase7_january_2026-11-24_22-04"); ARG = os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27")
HIL, ARGC, INK, GREY, LIGHT = "#0072B2", "#E69F00", "#222222", "#7f7f7f", "#d9d9d9"
SG, SY, SR = "#7fb069", "#f2c14e", "#d1495b"
STAGE_C = {"P green": "#7fb069", "after P, before X": "#f2c14e", "X green": "#8e6c9e", "after X, before P": "#9db4c0"}
W2, W1 = 7.0, 3.4
plt.rcParams.update({"font.family": "Arial", "font.size": 8, "axes.linewidth": 0.6, "axes.spines.top": False,
                     "axes.spines.right": False, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.direction": "out",
                     "ytick.direction": "out", "legend.frameon": False, "pdf.fonttype": 42, "ps.fonttype": 42, "axes.titlesize": 8.5,
                     "axes.titleweight": "bold", "axes.labelsize": 8, "savefig.dpi": 600})


def save(fig, name):
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(OUT, f"{name}.{ext}"), bbox_inches="tight", pad_inches=0.03)
    plt.close(fig); print("saved", name)


def tag(ax, s, x=-0.02, y=1.02):
    ax.text(x, y, s, transform=ax.transAxes, fontsize=10, fontweight="bold", va="bottom", ha="right")


# ---------------------------------------------------------------- Figure 1: study sites
def density(ax, W, V, cws, frame_flip, extent, label_map, highlight, cmap_hex, tested=None):
    x0, x1, y0, y1 = extent; f = (lambda P: np.c_[P[:, 0], -P[:, 1]]) if frame_flip else (lambda P: P)
    Wf, Vf = f(W), f(V); b = 0.25
    bx = np.arange(x0, x1 + b, b); by = np.arange(y0, y1 + b, b)
    hv, _, _ = np.histogram2d(Vf[:, 0], Vf[:, 1], bins=[bx, by]); hw, _, _ = np.histogram2d(Wf[:, 0], Wf[:, 1], bins=[bx, by])
    ax.imshow(np.log1p(hv.T), origin="lower", extent=extent, cmap=LinearSegmentedColormap.from_list("v", ["#ffffff", "#bdbdbd", "#525252"]), aspect="equal", interpolation="nearest")
    cm = LinearSegmentedColormap.from_list("w", [(1, 1, 1, 0), cmap_hex]); hw = np.ma.masked_less(hw.T, 1)
    ax.imshow(hw, origin="lower", extent=extent, cmap=cm, norm=LogNorm(vmin=1, vmax=np.percentile(hw.compressed(), 99.5)), aspect="equal", interpolation="nearest")
    for k, c in cws.items():
        poly = f(np.array(c["polygon"])); p0, p1 = f(np.array(c["centreline"])); d = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-d[1], d[0]])
        hl = k == highlight; ts = k in (tested or [highlight])
        ax.add_patch(Polygon(poly, closed=True, fill=False, ec=INK if ts else "#404040", lw=1.5 if hl else (1.0 if ts else 0.7), ls="-" if ts else "--"))
        for a, bb in c["medians_s"]:
            m = [p0 + a * d + n * 2.5, p0 + bb * d + n * 2.5, p0 + bb * d - n * 2.5, p0 + a * d - n * 2.5]
            ax.add_patch(Polygon(m, closed=True, fc="#ffffff", ec=INK, lw=0.6, hatch="////", alpha=0.9))
        for sv in c["roadway_s"]:
            q = p0 + sv * d; ax.plot(*q, "o", ms=2.4, mfc="white", mec=INK, mew=0.6)
        cen = poly.mean(0); ax.text(*(cen + n * 4.6 * (1 if k not in ("south", "roadA_neg", "roadB_neg") else -1)), label_map.get(k, k), ha="center", va="center",
                                     fontsize=7.5, fontweight="bold" if hl else "normal", color=INK, bbox=dict(fc="white", ec="none", pad=0.6, alpha=0.85))
    ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_xticks([]); ax.set_yticks([])
    for s in ax.spines.values():
        s.set_visible(True); s.set_linewidth(0.5); s.set_color("#999999")
    sx, sy = x0 + 3, y0 + 3; ax.plot([sx, sx + 10], [sy, sy], color=INK, lw=1.4, solid_capstyle="butt"); ax.text(sx + 5, sy + 1.2, "10 m", ha="center", fontsize=7)


def fig1():
    from PIL import Image
    img = Image.open(os.path.join(HERE, "..", "livetwin", "_check", "calibrated_oblique.png"))
    hz = np.load(os.path.join(HERE, "_cache_archive", "cw_points_2025-11.npz")); az = np.load(os.path.join(FD, "argonne_geo.npz"))
    hcw = json.load(open(os.path.join(HERE, "crosswalks_archive.json")))["crosswalks"]; acw = json.load(open(os.path.join(HERE, "_argonne", "crosswalks_argonne.json")))
    fig = plt.figure(figsize=(W2, 7.2)); gs = fig.add_gridspec(2, 2, height_ratios=[1.05, 1], hspace=0.12, wspace=0.06)
    a0 = fig.add_subplot(gs[0, :]); a0.imshow(img); a0.axis("off"); tag(a0, "a", 0.0, 1.0)
    a0.text(0.005, 0.015, "Hillen Rd & Cold Spring Ln, Baltimore: CARLA digital twin with vehicles placed from live LiDAR tracks", transform=a0.transAxes,
            fontsize=7.5, color="white", bbox=dict(fc="black", alpha=0.55, ec="none", pad=2))
    cx, cy = 302.6, 516.2
    a1 = fig.add_subplot(gs[1, 0]); density(a1, hz["W"], hz["V"], hcw, True, (cx - 36, cx + 36, cy - 36, cy + 36), {"north": "North (median)", "south": "South", "east": "East", "west": "West"}, "north", HIL)
    a1.set_title("Cold Spring Ln (first site)\npedestrian traces, ten November days", loc="left"); tag(a1, "b")
    c = json.load(open(os.path.join(HERE, "_argonne", "site.json")))["center"]
    a2 = fig.add_subplot(gs[1, 1]); density(a2, az["W"], az["V"], acw["crosswalks"], False, (c[0] - 36, c[0] + 36, c[1] - 36, c[1] + 36),
                                            {"roadA_pos": "A1 (median)", "roadA_neg": "A2", "roadB_pos": "B1", "roadB_neg": "B2"}, "roadA_pos", ARGC, tested=["roadA_pos", "roadA_neg", "roadB_pos", "roadB_neg"])
    a2.set_title("Argonne Dr (second site)\ngeometry week, pedestrian traces", loc="left"); tag(a2, "c")
    from matplotlib.lines import Line2D
    h = [Rectangle((0, 0), 1, 1, fc=HIL, alpha=0.7), Rectangle((0, 0), 1, 1, fc=ARGC, alpha=0.7), Rectangle((0, 0), 1, 1, fc="#7a7a7a"),
         Line2D([], [], color=INK, lw=1.0), Rectangle((0, 0), 1, 1, fc="white", ec=INK, hatch="////"), Line2D([], [], ls="", marker="o", mfc="white", mec=INK, ms=4)]
    fig.legend(h, ["walking pedestrians (Cold Spring Ln)", "walking pedestrians (Argonne Dr)", "moving vehicles", "tested crosswalk (solid; bold = also walking and median tests)", "median refuge", "curb"],
               loc="lower center", ncol=3, bbox_to_anchor=(0.5, 0.0), fontsize=7)
    fig.subplots_adjust(bottom=0.07); save(fig, "fig1_sites")


# ---------------------------------------------------------------- Figure 2: architecture
def box(ax, x, y, w, h, title, lines=(), fc="#ffffff", ec="#555555", lw=0.8, tsize=7.4, lsize=6.4, step=0.031, top=0.055, ls="-"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.012", fc=fc, ec=ec, lw=lw, ls=ls))
    ax.text(x + 0.011, y + h - 0.02, title, fontsize=tsize, fontweight="bold", va="top", color=INK)
    for i, s in enumerate(lines):
        ax.text(x + 0.011, y + h - top - i * step, s, fontsize=lsize, va="top", color="#333333")


def arrow(ax, p, q, color="#555555", ls="-", cs="arc3,rad=0"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=9, lw=0.9, color=color, ls=ls, connectionstyle=cs, shrinkA=0, shrinkB=0))


PUB_FC, REC_FC, NEW_FC, NAVY = "#ffffff", "#dbe9f6", "#9ecae9", "#08306b"


def node(ax, x, y, w, h, title, lines, kind, step=0.032, lsize=6.6, tsize=7.4, top=0.05, ttop=0.018):
    fc = {"published": PUB_FC, "recalibrated": REC_FC, "added": NEW_FC, "harness": "#f2f2f2", "optional": "#ffffff"}[kind]
    ec = {"published": "#666666", "recalibrated": NAVY, "added": NAVY, "harness": "#999999", "optional": "#777777"}[kind]
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.01", fc=fc, ec=ec,
                                lw=1.4 if kind == "added" else 1.0, ls="--" if kind == "optional" else "-"))
    ax.text(x + 0.01, y + h - ttop, title, fontsize=tsize, fontweight="bold", va="top", color=INK)
    for i, s in enumerate(lines):
        ax.text(x + 0.01, y + h - top - i * step, s, fontsize=lsize, va="top", color="#222222")


def fig2():
    """model architecture, layered (strategic / tactical / operational, after Hoogendoorn & Bovy 2004)"""
    plt.rcParams.update({"mathtext.fontset": "custom", "mathtext.rm": "Arial", "mathtext.it": "Arial:italic", "mathtext.bf": "Arial:bold"})
    fig = plt.figure(figsize=(W2, 5.3)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    # inputs column
    ax.text(0.015, 0.965, "Recorded scene (replayed)", fontsize=7.6, fontweight="bold", va="top")
    ins = [("Signal stage", ["P green, after P before X,", "X green, after X before P"]), ("Vehicles", ["tracks, footprints, speeds"]),
           ("Other pedestrians", ["tracks (density, leaders)"]), ("Crosswalk", ["curbs, median, length L;", "red length R"])]
    yy = 0.905
    for t, ls_ in ins:
        h = 0.05 + 0.032 * len(ls_); node(ax, 0.015, yy - h, 0.19, h, t, ls_, "harness"); yy -= h + 0.025
    ax.add_patch(FancyArrowPatch((0.21, 0.55), (0.255, 0.55), arrowstyle="simple,head_width=7,head_length=6,tail_width=3", color="#9a9a9a", lw=0))
    # layer bands
    bands = [("Strategic", 0.80, 0.135), ("Tactical", 0.45, 0.335), ("Operational", 0.08, 0.355)]
    for name, y0_, hh in bands:
        ax.add_patch(Rectangle((0.26, y0_), 0.535, hh, fc="#f7f7f7", ec="#cfcfcf", lw=0.6))
        ax.text(0.272, y0_ + hh / 2, name, rotation=90, ha="center", va="center", fontsize=7.6, fontweight="bold", color="#555555")
    node(ax, 0.295, 0.815, 0.485, 0.105, "Destination", ["2 m past the far curb; lateral position from the run's start: approach start", "(curb-entry test) or recorded curb entry (other tests); every model"], "harness")
    node(ax, 0.295, 0.605, 0.485, 0.175, "Curb stop/go decision, once a second within 4 m of the curb", [
        r"$P(\mathrm{go}) = \sigma\,(d_0 t_s + d_1 M_{veh} + d_2 L + d_3 + d_4 S_{XP} + d_5 S_{PX})$;  $M_{veh}$: nearest vehicle stopped",
        r"$t_s = \min(t_R, \max(R - t_R, 0))$: time to the nearer end of red; zero after $R$",
        "P green anywhere on the approach sets go; a decision to go is final",
        r"$d_0, d_1, d_3$ recalibrated;  $d_2$ published ($-0.12$/m);  stage terms $d_4, d_5$ added"], "recalibrated", step=0.034)
    node(ax, 0.295, 0.465, 0.485, 0.12, "Median stop/restart decision (median-decision variant only)", [
        "continue or stop on reaching the refuge; restart once a second", "logit on stage, nearest vehicle and far-lane gap"], "optional")
    node(ax, 0.295, 0.255, 0.235, 0.165, "Driving force", [r"$\mathbf{F}_d$ toward the destination", r"$v_d = a_0 t_w + a_1 \rho + a_2 + \varepsilon$", r"relaxation time $\tau$", "recalibrated"], "recalibrated")
    node(ax, 0.545, 0.255, 0.235, 0.165, "Interaction forces", [r"$\mathbf{F}_{ped}$, $\mathbf{F}_{trail}$, $\mathbf{F}_{veh}$, $\mathbf{F}_{b}$", "pedestrians, footprints,", "vehicles, crosswalk edges", "published (Zeng 2017)"], "published")
    node(ax, 0.295, 0.095, 0.485, 0.14, "Motion update every 0.04 s", [r"$\mathbf{F} = \mathbf{F}_d + \mathbf{F}_{ped} + \mathbf{F}_{trail} + \mathbf{F}_{veh} + \mathbf{F}_b\;(+\,\mathbf{F}_S)$",
        r"$\mathbf{F}_S$: clearance correction after P green ends (added, empirical)", "positions and speeds update; the decisions read the new state"], "added")
    for (x0, y0_), (x1, y1) in (((0.5375, 0.815), (0.5375, 0.782)), ((0.5375, 0.605), (0.5375, 0.587)), ((0.4125, 0.465), (0.4125, 0.422)),
                                ((0.4125, 0.255), (0.4125, 0.237)), ((0.6625, 0.255), (0.6625, 0.237))):
        arrow(ax, (x0, y0_), (x1, y1))
    ax.add_patch(FancyArrowPatch((0.80, 0.55), (0.83, 0.55), arrowstyle="simple,head_width=7,head_length=6,tail_width=3", color="#9a9a9a", lw=0))
    # outputs
    ax.text(0.835, 0.965, "Scored against\nthe recording", fontsize=7.6, fontweight="bold", va="top")
    outs = [("Curb-entry time", ["curb-entry test:", "start on the approach"]), ("Far-lane entry time", ["walking test: start at", "the recorded curb entry;", "median-decision test", "adds the median decision"]), ("Curb-to-curb time", ["and position error"])]
    yy = 0.905
    for t, ls_ in outs:
        h = 0.05 + 0.032 * len(ls_); node(ax, 0.835, yy - h, 0.15, h, t, ls_, "harness", lsize=6.3); yy -= h + 0.025
    # legend
    lx, ly = 0.835, 0.30
    ax.text(lx, ly + 0.012, "Parameters", fontsize=7.2, fontweight="bold")
    for i, (k, lab) in enumerate((("published", "published values kept"), ("recalibrated", "recalibrated locally"), ("added", "added by this study"), ("optional", "median decision only"), ("harness", "data and replay choices"))):
        yy = ly - 0.045 - i * 0.04
        ax.add_patch(FancyBboxPatch((lx, yy), 0.03, 0.024, boxstyle="round,pad=0.002,rounding_size=0.004", fc={"published": PUB_FC, "recalibrated": REC_FC, "added": NEW_FC, "optional": "#ffffff", "harness": "#f2f2f2"}[k],
                                    ec={"published": "#666666", "recalibrated": NAVY, "added": NAVY, "optional": "#777777", "harness": "#999999"}[k], lw=1.0, ls="--" if k == "optional" else "-"))
        ax.text(lx + 0.04, yy + 0.012, lab, fontsize=6.5, va="center")
    save(fig, "fig2_architecture")


def fig2b():
    """study workflow: development loop, freeze, locked tests, audit, with the dated protocol timeline"""
    fig = plt.figure(figsize=(W2, 3.2)); ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    steps = [(0.01, "Data", ["roadside LiDAR tracks,", "signal phase states"], "harness"), (0.17, "Crossings", ["person joining,", "bands from data,", "2 m curb rule"], "harness"),
             (0.34, "Development", ["Cold Spring Ln,", "Nov-Dec 2025;", "one change at a time,", "5 whole-day folds"], "recalibrated"), (0.53, "Fix model", ["parameters, code,", "SHA-256 manifest,", "test rules"], "published"),
             (0.70, "Held-out tests", ["Cold Spring Ln,", "Jan 2026;", "Argonne Dr, Nov 2025;", "one run each"], "added"), (0.865, "Reproduction", ["keys, signals,", "estimates", "reproduced; release"], "published")]
    w, y0_, h = 0.135, 0.50, 0.32
    for x, t, ls_, k in steps:
        node(ax, x, y0_, {"Development": 0.16, "Held-out tests": 0.145, "Reproduction": 0.13}.get(t, w), h, t, ls_, k, step=0.068 if len(ls_) < 4 else 0.056, lsize=6.3, tsize=7.6, top=0.115, ttop=0.035)
    xs = [s[0] for s in steps]; ws = [w, w, 0.16, w, 0.145, 0.13]
    for i in range(5):
        arrow(ax, (xs[i] + ws[i] + 0.004, y0_ + h / 2), (xs[i + 1] - 0.004, y0_ + h / 2))
    ax.annotate("", xy=(0.36, y0_ + h + 0.005), xytext=(0.48, y0_ + h + 0.005), arrowprops=dict(arrowstyle="-|>", lw=0.8, color=NAVY, connectionstyle="arc3,rad=0.55"))
    ax.text(0.42, y0_ + h + 0.085, "fit on 4 folds, score the held-out fold, apply the\ncomponent's own rule (fitted forces gained 0.10 s but\nwere kept at published values: unstable across folds)", ha="center", fontsize=6.3, color=NAVY)
    ax.plot([0.02, 0.98], [0.30, 0.30], color="#888888", lw=0.8)
    events = [(0.03, "6 Nov 2026", "data roles fixed"), (0.20, "21 Nov", "development data analysed"), (0.39, "23-24 Nov", "rules per step"), (0.56, "24 Nov", "model fixed;\ntest rules"),
              (0.72, "24 Nov", "January: signal rules,\nrun, check, release"), (0.885, "25 Nov", "second site: rules,\nrun, check, release")]
    for x, d, e in events:
        ax.plot(x, 0.30, "o", ms=4, color=INK); ax.text(x, 0.26, d, ha="center", va="top", fontsize=6.6, fontweight="bold"); ax.text(x, 0.19, e, ha="center", va="top", fontsize=6.2, color="#444444")
    ax.text(0.02, 0.33, "Protocol timeline: test rules written, with dates, before the test data were analysed for pedestrian behaviour; development rules dated as set or amended", fontsize=6.6, style="italic", color="#555555")
    save(fig, "fig2b_workflow")


# ---------------------------------------------------------------- Figure 3: signal cycle and stages
def stages_of(G, P, X):
    out, last = [], None
    for g in G:
        g = set(g)
        if P <= g:
            s = "P green"; last = "P"
        elif g & X:
            s = "X green"; last = "X"
        else:
            s = "after P, before X" if last == "P" else "after X, before P"
        out.append(s)
    return out


def fig3():
    cyc = json.load(open(os.path.join(FD, "cycles.json")))
    fig, axes = plt.subplots(2, 1, figsize=(W2, 4.8), sharex=True, gridspec_kw={"hspace": 0.35, "height_ratios": [1, 1.12]})
    for ax, (key, name, col, strips) in zip(axes, (("hillen", "Cold Spring Ln (first site)", HIL, [({"4", "8"}, {"2", "6"}, "north crosswalk")]),
                                                   ("argonne", "Argonne Dr (second site)", ARGC, [({"4", "8"}, {"2", "6"}, "A1, A2 (P = 4+8)"), ({"2", "6"}, {"4", "8"}, "B1, B2 (P = 2+6)")]))):
        t = np.array(cyc[key]["t"]); G, Y = cyc[key]["G"], cyc[key]["Y"]; phases = sorted({int(p) for g in G + Y for p in g})
        for r, p in enumerate(phases):
            st = np.array(["G" if str(p) in g else "Y" if str(p) in y else "R" for g, y in zip(G, Y)])
            ch = np.r_[0, np.where(st[1:] != st[:-1])[0] + 1, len(st) - 1]
            for a, b in zip(ch[:-1], ch[1:]):
                ax.add_patch(Rectangle((t[a], r - 0.38), t[b] - t[a], 0.76, fc={"G": SG, "Y": SY, "R": "#f3d1d6"}[st[a]], ec="none"))
        yts, ytl = list(range(len(phases))), [f"phase {p}" for p in phases]
        for k, (P, X, cwname) in enumerate(strips):
            stg = stages_of(G, P, X); ch = np.r_[0, [i for i in range(1, len(stg)) if stg[i] != stg[i - 1]], len(stg) - 1]
            yb = len(phases) + 0.25 + 1.1 * k
            for a, b in zip(ch[:-1], ch[1:]):
                ax.add_patch(Rectangle((t[a], yb), t[b] - t[a], 0.9, fc=STAGE_C[stg[a]], ec="white", lw=0.8))
                if t[b] - t[a] > 9:
                    ax.text((t[a] + t[b]) / 2, yb + 0.45, stg[a], ha="center", va="center", fontsize=6.6, color=INK)
            yts.append(yb + 0.45); ytl.append(f"stage, {cwname}")
        ax.set_yticks(yts); ax.set_yticklabels(ytl, fontsize=7)
        ax.set_ylim(-0.6, yb + 1.1); ax.set_xlim(0, t[-1]); ax.invert_yaxis()
        ax.set_title(f"{name}: one daytime cycle ({t[-1]:.0f} s), 12 Nov 2025" + ("; P = phases 4+8, X = phases 2+6" if len(strips) == 1 else ""), loc="left", color=col)
        for s_ in ("left",):
            ax.spines[s_].set_visible(False)
        ax.tick_params(axis="y", length=0)
    axes[-1].set_xlabel("time since P green started (s)")
    from matplotlib.lines import Line2D  # noqa: F401
    h = [Rectangle((0, 0), 1, 1, fc=c) for c in (SG, SY, "#f3d1d6")]
    axes[0].legend(h, ["green", "yellow", "red"], loc="upper right", bbox_to_anchor=(1.0, 1.32), ncol=3, fontsize=7)
    save(fig, "fig3_signal_stages")


# ---------------------------------------------------------------- Figure 4: entries on the cycle
def fig4():
    d = pd.read_csv(os.path.join(FD, "entry_cycle.csv")); bins = np.arange(0, 157, 3)
    fig, axes = plt.subplots(3, 1, figsize=(W2, 5.6), sharex=True, gridspec_kw={"hspace": 0.42})
    for ax, (site, col, g, cws, ttl) in zip(axes, (("Hillen", HIL, 33.9, None, "Cold Spring Ln (first site), north crosswalk (P = 4+8)"),
                                                ("Argonne", ARGC, 33.6, ("roadA_pos", "roadA_neg"), "Argonne Dr (second site), crosswalks A1, A2 (P = 4+8)"),
                                                ("Argonne", ARGC, 41.6, ("roadB_pos", "roadB_neg"), "Argonne Dr (second site), crosswalks B1, B2 (P = 2+6)"))):
        s = d[d.site == site]
        if cws:
            s = s[s.crosswalk.isin(cws)]
        o = s.drop_duplicates("episode_id")
        ax.axvspan(0, g, color=SG, alpha=0.18, lw=0)
        ax.text(g - 1, 0.62, "P green", transform=ax.get_xaxis_transform(), ha="right", va="top", fontsize=7, color="#3d6b2e")
        ins = ax.inset_axes([0.33, 0.36, 0.22, 0.56])
        for a_, lw_k in ((ax, 1.0), (ins, 0.7)):
            a_.hist(np.minimum(o.obs.dropna(), 155), bins=bins, density=True, color=LIGHT, ec="white", lw=0.3, label=f"recorded ({len(o):,} crossings)")
            for k, lab, ls in (("L", "local model", "-"), ("Z", "published model", "--")):
                h, e = np.histogram(np.minimum(s[k].dropna(), 155), bins=bins, density=True)
                a_.step(e, np.r_[h, h[-1]], where="post", color=col if k == "L" else INK, lw=(1.3 if k == "L" else 1.0) * lw_k, ls=ls, label=lab)
        ins.axvspan(0, g, color=SG, alpha=0.18, lw=0); ins.set_xlim(0, 156); ins.set_ylim(0, None)
        ins.tick_params(labelsize=5.5, length=2, pad=1); ins.set_xticks([0, 50, 100, 150])
        ins.set_title("full scale", fontsize=6.2, pad=2, loc="left")
        ax.set_ylabel("density (1/s)"); ax.set_title(f"{ttl}: curb entries by position in the signal cycle", loc="left", color=col); ax.set_ylim(0, 0.045)
        z = s.Z.dropna(); sh = np.mean(z < 3)
        ax.annotate(f"published: {sh:.0%} of runs\nin the first 3 s ({sh / 3:.2f}/s)", xy=(3, 0.044), xytext=(6, 0.041), fontsize=6.4, va="top", arrowprops=dict(arrowstyle="-", lw=0.6, color=INK))
    axes[-1].set_xlabel("time since the last detected start of P green at curb entry (s), not wrapped; values above 155 s in the last bin")
    h, l = axes[0].get_legend_handles_labels(); h2, l2 = axes[1].get_legend_handles_labels()
    fig.legend([h[0], h[1], h2[1], h[2]], ["recorded (crossings)", "local model, Cold Spring Ln", "local model, Argonne Dr", "published coefficients"], loc="lower center", ncol=4, bbox_to_anchor=(0.5, -0.02), fontsize=7)
    fig.subplots_adjust(bottom=0.12)
    save(fig, "fig4_entry_cycle")


# ---------------------------------------------------------------- Figure 5: curb decision mechanism
def fig5():
    A = json.load(open(os.path.join(HERE, "output", "frozen_model_2026-11-24_14-33", "frozen_model.json")))["arms"]; Lp, Zp = A["L_frozen"], A["Z_published"]
    R, Lc = 86.0, 27.0; tr = np.linspace(0, R, 400); ts = np.minimum(tr, R - tr); sig = lambda v: 1 / (1 + np.exp(-v))  # noqa: E731
    fig, (a, b) = plt.subplots(1, 2, figsize=(W2, 3.0), gridspec_kw={"wspace": 0.42, "width_ratios": [1, 1.15]})
    for m, ls in ((0, "-"), (1, ":")):
        a.plot(tr, sig(Zp["d0"] * ts + Zp["d1"] * m + Zp["d2"] * Lc + Zp["d3"]), color=INK, lw=1.0, ls=ls)
    for stg, dd in (("after P, before X", Lp["d5"]), ("after X, before P", Lp["d4"]), ("X green", 0.0)):
        a.plot(tr, sig(Lp["d0"] * ts + Lp["d2"] * Lc + Lp["d3"] + dd), color=STAGE_C[stg], lw=1.8, label=f"local: {stg}")
    for Ls, ls in ((13.5, "--"), (9.0, "-.")):
        a.plot(tr, sig(Lp["d0"] * ts + Lp["d2"] * Ls + Lp["d3"]), color=STAGE_C["X green"], lw=1.2, ls=ls, label=f"local: X green, L = {Ls:g} m")
    a.plot([], [], color=INK, lw=1.0, label="published (any stage)"); a.plot([], [], color=INK, ls=":", lw=1.0, label="published, nearest vehicle stopped")
    a.set_xlabel("time since P green ended, $t_R$ (s)"); a.set_ylabel("probability of leaving in a 1 s decision"); a.set_yscale("log"); a.set_ylim(1e-5, 1); a.set_xlim(0, R)
    a.set_title("Curb decision, L = 27 m unless stated", loc="left", fontsize=7.6); a.legend(fontsize=5.8, loc="center", bbox_to_anchor=(0.5, 0.34)); tag(a, "a")
    order = ["P green", "after P, before X", "X green", "after X, before P", "did not enter"]; cols = [STAGE_C[o] for o in order[:4]] + ["#ffffff"]
    sides = ["roadA_pos", "roadA_neg", "roadB_pos", "roadB_neg"]; y = 0; yt, yl = [], []
    for site, sd, sdir, col in (("Argonne Dr", sides, ARG, ARGC), ("Cold Spring Ln", None, JAN, HIL)):
        Lr, Zr = runs(sdir, "L_frozen", "approach", sd), runs(sdir, "Z_published", "approach", sd)
        rec = Lr.drop_duplicates("episode_id").obs_label
        for name, ser in (("published", Zr.sim_label), ("local", Lr.sim_label), ("recorded", rec)):
            sh = [np.mean(ser == o) for o in order]; left = 0
            for v, c in zip(sh, cols):
                b.barh(y, v, left=left, color=c, ec="#888888" if c == "#ffffff" else "white", lw=0.4, height=0.72)
                if v > 0.07:
                    b.text(left + v / 2, y, f"{v:.0%}", ha="center", va="center", fontsize=6.2, color=INK)
                left += v
            yt.append(y); yl.append(name); y += 1
        b.text(-0.24, y - 2, site, transform=b.get_yaxis_transform(), ha="center", va="center", fontsize=7.5, fontweight="bold", color=col, rotation=90)
        y += 0.6
    b.set_yticks(yt); b.set_yticklabels(yl, fontsize=7); b.set_xlim(0, 1); b.set_xlabel("share of curb entries by signal stage"); b.tick_params(axis="y", length=0)
    b.set_title("Signal stage at curb entry (curb-entry test, main population)", loc="left"); tag(b, "b", x=-0.12)
    h = [Rectangle((0, 0), 1, 1, fc=c, ec="#888888", lw=0.4) for c in cols]
    b.legend(h, order, loc="upper center", bbox_to_anchor=(0.45, -0.2), ncol=3, fontsize=6.4)
    save(fig, "fig5_curb_mechanism")


# ---------------------------------------------------------------- Figure 6: trajectory examples
def fig6():
    T = json.load(open(os.path.join(FD, "trajectories.json")))
    fig, axes = plt.subplots(2, 2, figsize=(W2, 4.6), sharey=True, gridspec_kw={"hspace": 0.42, "wspace": 0.08})
    for ax, ex, lab in zip(axes.flat, T, "abcd"):
        t0 = ex["t_in"]; L = ex["length"]; st = np.array(ex["stage_t"]) - t0; sg = ex["stage"]
        ch = [0] + [i for i in range(1, len(sg)) if sg[i] != sg[i - 1]] + [len(sg) - 1]
        for i0, i1 in zip(ch[:-1], ch[1:]):
            ax.axvspan(st[i0], st[i1], ymin=0.94, ymax=1.0, color=STAGE_C.get(sg[i0], "#eeeeee"), lw=0)
        ax.axhspan(0, L, color="#f6f6f6", lw=0, zorder=0)
        if ex["median"]:
            ax.axhspan(min(ex["median"]), max(ex["median"]), color="#e3e3e3", lw=0, zorder=0); ax.text(-24, np.mean(ex["median"]), "median", fontsize=6, va="center", color="#666666")
        for k, c, ls in (("L_frozen", HIL, "-"), ("Z_published", GREY, "--")):
            for q in ex.get("runs_other_seeds", {}).get(k, []):
                ax.plot(np.array(q["t"]) - t0, q["s"], color=c, lw=0.7, ls=ls, alpha=0.45)
        r = ex["recorded"]; ax.plot(np.array(r["t"]) - t0, r["s"], color=INK, lw=1.6, label="recorded")
        ax.plot(np.array(ex["runs"]["L_frozen"]["t"]) - t0, ex["runs"]["L_frozen"]["s"], color=HIL, lw=1.3, label="local model")
        ax.plot(np.array(ex["runs"]["Z_published"]["t"]) - t0, ex["runs"]["Z_published"]["s"], color=GREY, lw=1.1, ls="--", label="published model")
        for v, c in ((0, INK), (ex["runs"]["L_frozen"]["t_in"] - t0, HIL), (ex["runs"]["Z_published"]["t_in"] - t0, GREY)):
            if np.isfinite(v):
                ax.plot(v, 0, marker="v", color=c, ms=4, clip_on=False, zorder=5)
        ax.set_xlim(-25, 40); ax.set_ylim(-8, L + 4); ax.axhline(0, color="#999999", lw=0.5); ax.axhline(L, color="#999999", lw=0.5)
        ax.set_title(f"recorded entry: {ex['obs_label']}", loc="left", fontsize=7.8); tag(ax, lab)
        if lab in "ac":
            ax.set_ylabel("distance past the near curb (m)")
        if lab in "cd":
            ax.set_xlabel("time relative to the recorded curb entry (s)")
    lh, ll = axes[0, 0].get_legend_handles_labels()
    fig.legend(lh, ll, loc="lower center", ncol=3, fontsize=6.8, bbox_to_anchor=(0.5, 0.035), frameon=False)
    h = [Rectangle((0, 0), 1, 1, fc=c) for c in STAGE_C.values()]
    fig.legend(h, [f"strip: {k}" for k in STAGE_C], loc="lower center", ncol=4, fontsize=6.8, bbox_to_anchor=(0.5, -0.015), frameon=False)
    fig.subplots_adjust(bottom=0.19); save(fig, "fig6_trajectories")


# ---------------------------------------------------------------- Figure 7: main results
def fig7():
    J = json.load(open(os.path.join(JAN, "results.json")))["main (event hours out)"]; A_ = json.load(open(os.path.join(ARG, "results.json")))["main (event hours out)"]
    rows1 = [("curb entry", J["J1"], A_["J1"]), ("curb entry, side entries out", J["J1_side_entries_out"], A_["J1_side_entries_out"]),
             ("curb entry, crosswalk A1", None, A_["J1 roadA_pos"]), ("curb entry, crosswalk A2", None, A_["J1 roadA_neg"]), ("curb entry, crosswalk B1", None, A_["J1 roadB_pos"]), ("curb entry, crosswalk B2", None, A_["J1 roadB_neg"])]
    rows2 = [("far-lane entry", J["J2"], A_["J2"]), ("curb-to-curb time\n(secondary; second\nsite: all four crosswalks)",J["J2_curb_to_curb"], A_["J2_curb_to_curb"]), ("median decision", J["J3"], A_["J3"]),
             ("median decision,\nrecorded stoppers", J["J3_recorded_stoppers"], A_["J3_recorded_stoppers"]), ("median decision,\nrecorded walk-throughs", J["J3_recorded_walkthroughs"], A_["J3_recorded_walkthroughs"])]
    fig, (a, b) = plt.subplots(1, 2, figsize=(W2, 3.6), gridspec_kw={"wspace": 0.85, "width_ratios": [1, 1]})
    for ax, rows, xl, title in ((a, rows1, (-14, 1), "Curb-entry test: local minus published"), (b, rows2, (-2.9, 1.3), "Walking test: local minus published\nMedian-decision test: with minus without")):
        y = 0
        for name, h, g in rows:
            for r, col, mk, dy in ((h, HIL, "o", 0.17), (g, ARGC, "D", -0.17)):
                if r is None:
                    continue
                ax.plot([r["lo"], r["hi"]], [y + dy] * 2, color=col, lw=1.4, solid_capstyle="butt"); ax.plot(r["est"], y + dy, mk, color=col, ms=4.2, mec="white", mew=0.5)
                ax.text(xl[1] + (xl[1] - xl[0]) * 0.03, y + dy, f"{r['crossings']:,}", ha="left", va="center", fontsize=6.6, color=col)
            ax.text(xl[0] - (xl[1] - xl[0]) * 0.03, y, name, ha="right", va="center", fontsize=7.8)
            y -= 1
        ax.axvline(0, color=INK, lw=0.7); ax.set_xlim(*xl); ax.set_ylim(y + 0.4, 0.6); ax.set_yticks([]); ax.spines["left"].set_visible(False)
        ax.set_xlabel("difference in mean absolute error (s), 95% CI"); ax.set_title(title, loc="left", fontsize=7.6, pad=10)
        ax.text(xl[1] + (xl[1] - xl[0]) * 0.03, 0.75, "n", ha="left", va="center", fontsize=5.8, color="#555555", fontweight="bold")
        ax.text(0.0, -0.3, "\u2190 first model closer", transform=ax.transAxes, fontsize=6, color="#555555", ha="left")
        ax.text(1.0, -0.3, "second model closer \u2192", transform=ax.transAxes, fontsize=6, color="#555555", ha="right")
    from matplotlib.lines import Line2D
    fig.legend([Line2D([], [], color=HIL, marker="o", lw=1.4), Line2D([], [], color=ARGC, marker="D", lw=1.4)], ["Cold Spring Ln (first site), January 2026", "Argonne Dr (second site), Nov 8-30 2025"],
               loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.05), fontsize=7.2)
    fig.subplots_adjust(bottom=0.24, right=0.95); save(fig, "fig7_results")


# ---------------------------------------------------------------- Figure 8: error distributions
def runs(site_dir, arm, start, sides=None):
    if sides is None:
        D = pd.read_csv(os.path.join(site_dir, f"runs_{arm}_{start}.csv")); el = pd.read_csv(os.path.join(site_dir, "eligibility.csv"))
    else:
        D = pd.concat([pd.read_csv(os.path.join(site_dir, s, f"runs_{arm}_{start}.csv")) for s in sides]); el = pd.concat([pd.read_csv(os.path.join(site_dir, s, "eligibility.csv")) for s in sides])
    main = set(el.episode_id[el.eligible & ~el.event_hour.astype(bool)]); return D[D.episode_id.isin(main)]


def fig8():
    sides = ["roadA_pos", "roadA_neg", "roadB_pos", "roadB_neg"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(W2, 3.0), gridspec_kw={"wspace": 0.28})
    for ax, start, col_err, title, sub in ((a, "approach", "sim_t_in_err", "Curb-entry error", sides), (b, "entry", "sim_t_far_err", "Far-lane entry error", ["roadA_pos"])):
        pos = 0; ticks, labs = [], []
        for site, sd, sdir, col in (("Cold\nSpring Ln", None, JAN, HIL), ("Argonne\nDr", sub, ARG, ARGC)):
            Lr, Zr = runs(sdir, "L_frozen", start, sd), runs(sdir, "Z_published", start, sd)
            J = Lr.merge(Zr, on=["episode_id", "seed"], suffixes=("_L", "_Z")).dropna(subset=[col_err + "_L", col_err + "_Z"])
            for k, c, lab in (("_L", col, "local"), ("_Z", GREY, "published")):
                raw = J[col_err + k].abs().to_numpy(); v = np.log10(np.clip(raw, 0.1, 120))
                vp = ax.violinplot([v], positions=[pos], widths=0.8, showextrema=False, bw_method=0.15)
                for bdy in vp["bodies"]:
                    bdy.set_facecolor(c); bdy.set_alpha(0.35 if k == "_Z" else 0.55); bdy.set_edgecolor("none")
                q1, q2, q3 = np.percentile(v, [25, 50, 75]); ax.plot([pos, pos], [q1, q3], color=c if k == "_L" else INK, lw=3, solid_capstyle="butt"); ax.plot(pos, q2, "o", color="white", ms=3, mec=INK, mew=0.6)
                ax.text(pos, np.log10(160), f"{np.mean(raw <= 2):.0%}", ha="center", fontsize=6.6, color=c if k == "_L" else INK)
                ticks.append(pos); labs.append(f"{site}\n{lab}"); pos += 1
            pos += 0.5
        ax.set_xticks(ticks); ax.set_xticklabels(labs, fontsize=6.8); ax.set_ylim(-1, np.log10(220)); ax.set_yticks(np.log10([0.1, 1, 2, 10, 60]))
        ax.set_yticklabels(["0.1", "1", "2", "10", "60"]); ax.axhline(np.log10(2), color="#999999", lw=0.5, ls=":"); ax.set_ylabel("absolute error (s), log scale")
        ax.set_title(title, loc="left"); ax.text(1.0, 1.0, "share within 2 s on top", transform=ax.transAxes, ha="right", va="bottom", fontsize=6.3, color="#555555")
    tag(a, "a"); tag(b, "b"); save(fig, "fig8_error_distributions")


# ---------------------------------------------------------------- supplementary figures
def figS1():
    U = json.load(open(os.path.join(HERE, "_jan2026", "signal_unknown_v2.json")))["intervals_epoch_s"]
    M = np.zeros((31, 24)); tz = "America/New_York"
    for a_, b_ in U:
        t = a_
        while t < b_:
            lt = pd.Timestamp(t, unit="s", tz="UTC").tz_convert(tz); e = min(b_, (lt.floor("h") + pd.Timedelta(hours=1)).timestamp())
            if lt.month == 1:
                M[lt.day - 1, lt.hour] += (e - t) / 3600
            t = e
    fig, ax = plt.subplots(figsize=(W2, 3.6)); im = ax.imshow(M, aspect="auto", cmap="Greys", vmin=0, vmax=1, origin="upper", extent=(-0.5, 23.5, 31.5, 0.5))
    ax.set_xlabel("local hour"); ax.set_ylabel("day of January 2026"); ax.set_title("Unknown signal at Cold Spring Ln, January 2026 (share of each hour)", loc="left")
    cb = fig.colorbar(im, ax=ax, fraction=0.03, pad=0.02); cb.set_label("unknown share")
    save(fig, "figS1_january_signal_unknown")


def figS2():
    c = pd.read_csv(os.path.join(HERE, "output", "paper", "supplement", "argonne", "coverage_by_direction.csv"))
    fig, ax = plt.subplots(figsize=(W1, 2.2)); y = np.arange(len(c))[::-1]
    ax.barh(y, c.eligible_crossings, color=LIGHT, label="eligible"); ax.barh(y, c.crossings_with_a_run, color=ARGC, label="with a replay run")
    ax.set_yticks(y); ax.set_yticklabels([f"{a} {d}" for a, d in zip(c.paper_label, c.direction)], fontsize=7); ax.set_xlabel("crossings"); ax.legend(fontsize=6.8, loc="lower right")
    for yy, e_, w_ in zip(y, c.eligible_crossings, c.crossings_with_a_run):
        ax.text(e_ + 15, yy, f"{w_:,}/{e_:,} ({w_ / e_:.0%})", va="center", fontsize=6.2)
    ax.set_xlim(0, c.eligible_crossings.max() * 1.45)
    ax.set_title("Argonne Dr (second site): coverage by walking direction", loc="left"); save(fig, "figS2_argonne_coverage")


FIGS = {"1": fig1, "2": fig2, "2b": fig2b, "3": fig3, "4": fig4, "5": fig5, "6": fig6, "7": fig7, "8": fig8, "S1": figS1, "S2": figS2}
if __name__ == "__main__":
    for k in (sys.argv[1:] or list(FIGS)):
        FIGS[k]()
