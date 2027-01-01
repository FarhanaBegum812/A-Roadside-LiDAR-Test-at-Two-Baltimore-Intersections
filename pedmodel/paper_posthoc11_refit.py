"""Eleventh post hoc round (PROTOCOL 2026-12-31): refitted-inputs curb decision on the test crossings.

  py -3.12 tools/pedmodel/paper_posthoc11_refit.py --check     # one small hour per crosswalk
  py -3.12 tools/pedmodel/paper_posthoc11_refit.py             # full run (PEDMODEL_WORKERS, default 14)

Companion script; nothing earlier is changed. Uses the unchanged replay.simulate (approach start, destination rule
"entry"). Arms: local (L_frozen), pub (Z_published), refit (L_frozen with the all-days fit of the published curb inputs,
d4 = d5 = 0). local and pub must reproduce the archived runs (checked in paper_posthoc11_score.py).
Output: output/posthoc11_2026-12-31/refit_runs.csv (private, per run)
"""
import csv
import json
import os
import pickle
import sys
import time
import types
from collections import defaultdict
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path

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

out = root / "output"
OUT = out / "posthoc11_2026-12-31"
fz = json.loads((out / "frozen_model_2026-11-24_14-33/frozen_model.json").read_text())
cp = json.loads((out / "phase5_curb_2026-11-22_23-41/curb_params.json").read_text())
assert cp["cues"] is False and cp["d2"] == -0.12
local = Z.Params(**fz["arms"]["L_frozen"])
ad = cp["all_days"]
ARMS = {"local": local, "pub": Z.Params(**fz["arms"]["Z_published"]),
        "refit": replace(local, d0=ad["d0"], d1=ad["d1"], d3=ad["d3"], d4=0.0, d5=0.0)}
assert ARMS["refit"].d2 == -0.12
CW0 = R.CWS
MAPPING = AR.crosswalks()["mapping"]


def group(job):
    side, hour, keys = job
    if side == "jan":
        R.CWS = CW0; R.SIDE = "north"; R.P_PH = {"4", "8"}; R.X_PH = {"2", "6"}
        cache = root / "_jan2026/_cache/ctx"; red = fz["R_red_median_s"]
    else:
        AR.set_side(side); cache = root / "_argonne/_cache/ctx" / side; red = MAPPING[side]["R"]
    with open(cache / (hour + ".pkl"), "rb") as f:
        episodes = pickle.load(f)["episodes"]
    rows = []
    for ep in episodes:
        eid = ep["episode_id"]
        if eid not in keys:
            continue
        for name, prm in ARMS.items():
            for seed in range(3):
                r = R.simulate(ep, prm, seed, red, "approach", None, "entry")
                rows.append([side, eid, seed, name, r["sim_t_in_err"], r["sim_label"], r["obs_label"]])
    return rows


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


if __name__ == "__main__":
    T = tasks()
    if "--check" in sys.argv:
        for s in ["jan", *MAPPING]:
            t0 = time.time(); r = group(next(t for t in reversed(T) if t[0] == s))
            print(s, len(r), round(time.time() - t0, 1), "s", r[0], flush=True)
        sys.exit()
    OUT.mkdir(parents=True, exist_ok=True)
    start = time.time(); n = 0
    with open(OUT / "refit_runs.csv", "x", newline="") as f, Pool(int(os.environ.get("PEDMODEL_WORKERS", "14"))) as pool:
        w = csv.writer(f); w.writerow(["side", "episode_id", "seed", "model", "err", "sim_label", "obs_label"])
        for rows in pool.imap_unordered(group, T):
            w.writerows(rows); n += len(rows)
    print(n, round(time.time() - start)); assert n == 3845 * 3 * 3
