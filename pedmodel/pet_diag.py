"""PET diagnostic on the selected model (PROTOCOL Phase 5 plan: "After model selection: PET by vehicle movement, with
incomplete simulations reported separately"). Diagnostic only, never a calibration target: the replay is one way
(recorded drivers cannot react to the simulated pedestrian).

  py -3.12 pedmodel/pet_diag.py --params <json> [<json> ...] --tag <name>

Same sample, seeds and harness as the step 3 replays (start at the recorded curb entry, straight-across destination).
Per crossing and path (recorded / simulated): the minimum PET over vehicles (Phase 3 rule, replay.min_pet), the
vehicle that gives it, and that vehicle's movement (through / left / right / unknown) and approach from its stored
moving headings (the ped_tracks_archive.movement rule on the context track; context tracks are cut to the crossing
window, so more vehicles are "unknown" than in Phase 3).
Output: output/phase5_pet_<tag>_<date>/ pet_runs.csv, pet.md
"""
import argparse
import json
import math
import os
import pickle
import sys
from dataclasses import replace
from datetime import datetime
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import folds as FO  # noqa: E402
import ped_tracks_archive as PT  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402

_G = {}


def movement(a):
    sp = np.hypot(a[:, 3], a[:, 4]); m = np.where(sp > 2.0)[0]
    if len(m) < 10:
        return None, "unknown"
    path = float(np.hypot(np.diff(a[m, 1]), np.diff(a[m, 2])).sum())
    h = a[m, 5]; k = min(8, len(m) // 3)
    h0 = math.degrees(math.atan2(np.sin(h[:k]).mean(), np.cos(h[:k]).mean()))
    h1 = math.degrees(math.atan2(np.sin(h[-k:]).mean(), np.cos(h[-k:]).mean()))
    d = PT.wrap(h1 - h0)
    mv = "unknown" if path < 20.0 else "through" if abs(d) < 30 else "right" if 45 < d < 135 else "left" if -135 < d < -45 else "unknown"
    return PT.approach_of(h0), mv


def pet_by_vehicle(t, x, y, ep, t_lo, t_hi):
    """(min PET, vehicle index) with the replay.min_pet rule, one vehicle at a time"""
    best, j = float("inf"), None
    for i, v in enumerate(ep["vehs"]):
        p = RP.min_pet(t, x, y, {**ep, "vehs": [v]}, t_lo, t_hi)
        if p < best:
            best, j = p, i
    return best, j


def _init(prm, by_fold, fold_of_day, R):
    _G.update(prm=prm, by_fold=by_fold, fold_of_day=fold_of_day, R=R)


def _file(args):
    path, eids = args
    ctx = pickle.load(open(path, "rb")); rows = []
    for ep in ctx["episodes"]:
        if ep["episode_id"] not in eids:
            continue
        f = str(_G["fold_of_day"][ep["episode_id"][:10]]); prm = replace(_G["prm"], **_G["by_fold"][f])
        S = ep["subject"]; cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], ep["direction"])
        obs = RP.summarize_path(S[:, 0], S[:, 1], S[:, 2], np.hypot(S[:, 3], S[:, 4]), cw)
        po, jo = pet_by_vehicle(S[:, 0], S[:, 1], S[:, 2], ep, obs["t_in"], obs["t_out"])
        mo = movement(RP.absolute(ep["vehs"][jo]["a"], ep)) if jo is not None else (None, None)
        for s in range(3):
            res = RP.simulate(ep, prm, s, _G["R"], "entry", None, "entry", return_path=True)
            if res is None:
                continue
            r, out = res
            done = np.isfinite(r["sim_t_out"]) if "sim_t_out" in r else np.isfinite(r["sim_cross_s"])
            ps, js = (pet_by_vehicle(out[:, 0], out[:, 1], out[:, 2], ep, r["sim_t_in"], r["sim_t_in"] + r["sim_cross_s"])
                      if done else (np.nan, None))
            ms = movement(RP.absolute(ep["vehs"][js]["a"], ep)) if js is not None else (None, None)
            rows.append({"episode_id": ep["episode_id"], "seed": s, "obs_label": r["obs_label"], "completed": bool(done),
                         "obs_pet": po, "obs_move": mo[1], "obs_appr": mo[0], "sim_pet": ps, "sim_move": ms[1], "sim_appr": ms[0]})
    return rows


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--params", nargs="+", required=True); ap.add_argument("--tag", required=True)
    ap.add_argument("--sample-from", required=True, help="a replay dir whose crossings define the sample")
    a = ap.parse_args()
    names = set(Z.Params.__dataclass_fields__); by_fold = {}
    for pf in a.params:
        for f, d in json.load(open(pf))["by_fold"].items():
            by_fold.setdefault(f, {}).update({k: v for k, v in d.items() if k in names})
    eids = sorted(set(pd.read_csv(os.path.join(a.sample_from, "runs.csv")).episode_id))
    byf = {}
    for e in eids:
        byf.setdefault(e[:13] + ".pkl", set()).add(e)
    out = os.path.join(HERE, "output", f"phase5_pet_{a.tag}_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(out, exist_ok=True)
    rows = []
    with Pool(20, initializer=_init, initargs=(Z.Params(), by_fold, FO.load()["fold_of_day"], RP.red_duration_median())) as pool:
        for r in pool.imap_unordered(_file, [(os.path.join(RP.CTX, f), e) for f, e in byf.items()]):
            rows += r
    D = pd.DataFrame(rows); D.to_csv(os.path.join(out, "pet_runs.csv"), index=False)
    o = D.drop_duplicates("episode_id"); c = D[D.completed]
    md = [f"# PET diagnostic, selected model ({a.tag}); not a calibration target (one-way replay)", "",
          f"{len(o)} crossings x 3 seeds; simulated runs without a far-curb crossing within 60 s: {int((~D.completed).sum())} "
          f"of {len(D)} (left out of the simulated rows). PET = minimum over vehicles, Phase 3 rule.", "",
          "| vehicle movement (of the minimum-PET vehicle) | recorded: crossings | PET < 1.5 s | PET < 3 s | simulated: runs | PET < 1.5 s | PET < 3 s |",
          "|---|---|---|---|---|---|---|"]
    for mv in ["through", "left", "right", "unknown"]:
        oo = o[o.obs_move == mv]; cc = c[c.sim_move == mv]
        md.append(f"| {mv} | {len(oo)} | {np.mean(oo.obs_pet < 1.5) * len(oo) / max(len(o), 1):.1%} of all | "
                  f"{np.mean(oo.obs_pet < 3) * len(oo) / max(len(o), 1):.1%} of all | {len(cc)} | "
                  f"{np.mean(cc.sim_pet < 1.5) * len(cc) / max(len(c), 1):.1%} of all | {np.mean(cc.sim_pet < 3) * len(cc) / max(len(c), 1):.1%} of all |")
    md.append(f"| any | {len(o)} | {np.mean(o.obs_pet < 1.5):.1%} | {np.mean(o.obs_pet < 3):.1%} | {len(c)} | "
              f"{np.mean(c.sim_pet < 1.5):.1%} | {np.mean(c.sim_pet < 3):.1%} |")
    md += ["", "By recorded entry stage (share with PET < 1.5 s):", "", "| entry stage | crossings | recorded | simulated (completed runs) |", "|---|---|---|---|"]
    for lb in ["P green", "after X, before P", "after P, before X", "X green"]:
        oo = o[o.obs_label == lb]; cc = c[c.obs_label == lb]
        md.append(f"| {lb} | {len(oo)} | {np.mean(oo.obs_pet < 1.5):.1%} | {np.mean(cc.sim_pet < 1.5):.1%} |")
    md += ["", "Simulated close passes are expected to exceed the recorded ones: a recorded driver who yielded to the real "
           "pedestrian cannot yield to a simulated one who is somewhere else, so the simulated PET mixes model error and "
           "the one-way replay. Read the movement mix, not the level."]
    NL = chr(10)
    open(os.path.join(out, "pet.md"), "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md)); print("->", out)


if __name__ == "__main__":
    main()
