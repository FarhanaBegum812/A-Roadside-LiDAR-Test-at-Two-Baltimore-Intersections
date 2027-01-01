"""Tenth post hoc round, part A (PROTOCOL 2026-12-31): waiting-target variant, 0.3 m -> 1.8 m short of the mapped curb line.

  py -3.12 tools/pedmodel/paper_posthoc10_waittarget.py --check     # one small hour per crosswalk
  py -3.12 tools/pedmodel/paper_posthoc10_waittarget.py             # full run (PEDMODEL_WORKERS, default 14)

Companion script; replay procedure copied from Revision 03 curb.py (same arms, seeds, start rule, five scoring lines).
zeng2017.py is NOT edited: a copy of zeng2017.step is compiled at run time with the waiting point moved, and used only
for the 1.8 m version. The 0.3 m version uses the original step and must reproduce the archived errors (checked in score).
Output: output/posthoc10_2026-12-31/waittarget_runs.csv (private, per run), summary_A.json
"""
import csv
import inspect
import json
import os
import pickle
import sys
import textwrap
import time
import types
import zlib
from collections import defaultdict
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root))
try:
    import carla  # noqa: F401
except ModuleNotFoundError:
    sys.modules["carla"] = types.ModuleType("carla")
import argonne_reader as AR  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402

OUT = root / "output" / "posthoc10_2026-12-31"
out = root / "output"
fz = json.loads((out / "frozen_model_2026-11-24_14-33/frozen_model.json").read_text())
local = Z.Params(**fz["arms"]["L_frozen"])
zero = dict(d0=0., d1=0., d2=0., d4=0., d5=0.)
ARMS = {"local": local, "pub": Z.Params(**fz["arms"]["Z_published"]),
        "go": replace(local, **zero, d3=20.), "const": replace(local, **zero, d3=-2.192564736658172)}
CW0 = R.CWS
MAPPING = AR.crosswalks()["mapping"]
OFFSETS = (-.5, -.25, 0., .25, .5)
COLS = ["m50", "m25", "base", "p25", "p50"]
WAIT_BACK = 1.8
ORIG = "wait_pt = ped.p + (-prog - 0.3) * cw.sign * cw.d"
NEW = "wait_pt = ped.p + max(-prog - WAIT_BACK, 0.0) * cw.sign * cw.d"


def _variant_step():
    src = textwrap.dedent(inspect.getsource(Z.step))
    assert src.count(ORIG) == 1, "waiting-point line not found exactly once"
    g = dict(vars(Z)); g["WAIT_BACK"] = WAIT_BACK
    exec(compile(src.replace(ORIG, NEW), "zeng2017_step_wait18", "exec"), g)
    return g["step"]


STEP = {"0.3": Z.step, "1.8": _variant_step()}


def times(t, s):
    return [R.cross_time(t, s, x, 1.) for x in OFFSETS]


def group(job):
    side, hour, keys = job
    if side == "jan":
        R.CWS = CW0; R.SIDE = "north"; R.P_PH = {"4", "8"}; R.X_PH = {"2", "6"}
        cache = root / "_jan2026/_cache/ctx"; red = fz["R_red_median_s"]
    else:
        AR.set_side(side); cache = root / "_argonne/_cache/ctx" / side; red = MAPPING[side]["R"]
    with open(cache / (hour + ".pkl"), "rb") as f:
        episodes = pickle.load(f)["episodes"]
    result = []
    for ep in episodes:
        eid = ep["episode_id"]
        if eid not in keys:
            continue
        cw = Z.Crosswalk.from_json(R.CWS[R.SIDE], ep["direction"])
        S = ep["subject"]; t, x, y = S[:, 0], S[:, 1], S[:, 2]
        obs = R.summarize_path(t, x, y, np.hypot(S[:, 3], S[:, 4]), cw)
        prog = ((np.c_[x, y] - cw.p0) @ cw.d - cw.near) * cw.sign
        k_in = int(np.searchsorted(t, obs["t_in"])); past = np.where(prog[:k_in] > 0)[0]
        run0 = past[-1] + 1 if len(past) else 0
        before = np.where((np.arange(len(t)) >= run0) & (t < obs["t_in"]) & (prog <= -5.0))[0]
        ts = max(t[run0], obs["t_in"] - 30., t[before[-1]] if len(before) else t[run0])
        i = min(int(np.searchsorted(t, ts)), k_in - 1); ts = t[i]
        ref = times(t[i:], prog[i:])
        te = obs["t_out"] + R.POST_S - 1
        j = min(int(np.searchsorted(t, obs["t_out"] + 2.)), len(t) - 1)
        sw = R.SigWin(ep["signal"], red)
        for name, prm in ARMS.items():
            scene = R.Scene(ep, ts, te, prm)
            for ver, step in STEP.items():
                for seed in range(3):
                    rng = np.random.default_rng(zlib.crc32(f"{eid}|{seed}".encode()))
                    ped = Z.new_ped((x[i], y[i]), (S[i, 3], S[i, 4]), (x[j], y[j]), prm, rng)
                    R._sensitivity(ped, cw, (x[i], y[i]), eid, seed, None, "entry")
                    a = np.empty((scene.n + 1, 3)); a[0] = (ts, *ped.p)
                    waitp = []
                    for k in range(scene.n):
                        tk = ts + k * prm.dt; green, tr, _ = sw.at(tk)
                        stage = sw.stage(tk) if (prm.d4 or prm.d5 or prm.med_on or prm.arr_on) else None
                        info = step(ped, scene.env(k, green, tr, red, stage), cw, prm, rng, tk)
                        a[k + 1] = (tk + prm.dt, *ped.p)
                        if info["state"] == "wait" and not ped.entered:
                            waitp.append(-cw.progress(ped.p))
                        if cw.progress(ped.p) > .5:
                            break
                    a = a[:k + 2]
                    sim = times(a[:, 0], ((a[:, 1:] - cw.p0) @ cw.d - cw.near) * cw.sign)
                    errors = [p - q if prog[i] < o else np.nan for p, q, o in zip(sim, ref, OFFSETS)]
                    wd = float(np.median(waitp[-10:])) if len(waitp) >= 10 else np.nan   # last 1 s of waiting
                    result.append([side, eid, seed, name, ver, prog[i], *errors, len(waitp) * prm.dt, wd])
    return result


def tasks():
    jobs = defaultdict(set)
    for s in ["jan", *MAPPING]:
        d = out / "phase7_january_2026-11-24_22-04" if s == "jan" else out / "phase7_argonne_2026-11-25_13-27" / s
        e = pd.read_csv(d / "eligibility.csv")
        eligible = set(e.loc[e.eligible & ~e.event_hour, "episode_id"])
        for eid in pd.read_csv(d / "runs_L_frozen_approach.csv").episode_id.unique():
            if eid in eligible:
                jobs[s, eid.split("|")[0]].add(eid)
    T = sorted([(s, h, a) for (s, h), a in jobs.items()], key=lambda v: -len(v[-1]))
    assert sum(len(a) for _, _, a in T) == 3845
    return T


HEAD = ["side", "episode_id", "seed", "model", "version", "progress", *COLS, "wait_s", "wait_dist_m"]

if __name__ == "__main__":
    T = tasks()
    if "--check" in sys.argv:
        for s in ["jan", *MAPPING]:
            t0 = time.time(); r = group(next(t for t in reversed(T) if t[0] == s))
            print(s, len(r), round(time.time() - t0, 1), "s", flush=True)
        sys.exit()
    OUT.mkdir(parents=True, exist_ok=True)
    start = time.time(); n = 0
    with open(OUT / "waittarget_runs.csv", "x", newline="") as f, Pool(int(os.environ.get("PEDMODEL_WORKERS", "14"))) as pool:
        w = csv.writer(f); w.writerow(HEAD)
        for rows in pool.imap_unordered(group, T):
            w.writerows(rows); n += len(rows)
            if n // 5000 != (n - len(rows)) // 5000:
                f.flush(); print(n, round(time.time() - start), flush=True)
    print(n, round(time.time() - start)); assert n == 46140 * 2
