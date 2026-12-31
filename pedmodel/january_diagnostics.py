"""January diagnostics (PROTOCOL Phase 6 rules, "Diagnostics only"; kept apart from the locked J1-J3 scores).

  py -3.12 pedmodel/january_diagnostics.py [--run output/phase7_january_<time>] [--workers 8]

From the saved run (never changed): paired J1-J3 primary differences by time of day and by academic period (break =
Jan 1-20; term = from Jan 21, the first day of spring classes; weekdays and weekends apart); incomplete simulations per
arm and start. Close passes (PET) by vehicle movement: recorded from the contexts; simulated by replaying the same
crossing and seed (J2 setting: L_frozen and Z_published from the recorded curb entry), checked against the saved
runs' min PET. Main population = event-flagged hours out; flagged hours reported on their own.
Output: <run>/diagnostics/ diagnostics.md, pet_runs.csv
"""
import argparse
import glob
import json
import os
import pickle
import sys
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import january_audit as AU  # noqa: E402
import january_reader as JR  # noqa: E402
import pet_diag as PD  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402

FZ = json.load(open(os.path.join(HERE, "output", "frozen_model_2026-11-24_14-33", "frozen_model.json")))
KEY = ["episode_id", "seed"]; ARMS = AU.ARMS
BANDS = (("00-07", 0, 7), ("07-10", 7, 10), ("10-16", 10, 16), ("16-19", 16, 19), ("19-24", 19, 24))
_G = {}


def period(day):
    d = pd.Timestamp(day)
    if d < pd.Timestamp("2026-01-21"):
        return "break (Jan 1-20)"
    return "term weekend" if d.dayofweek >= 5 else "term weekday"


def load(run):
    I = pd.read_csv(os.path.join(run, "eligibility.csv"))[["episode_id", "event_hour", "hour_local", "day_local"]]
    W = {}
    for arm, st in ARMS:
        D = pd.read_csv(os.path.join(run, f"runs_{arm}_{st}.csv")).merge(I, on="episode_id", how="left")
        D["abs_in"] = D.sim_t_in_err.abs(); D["abs_far"] = D.sim_t_far_err.abs(); D["period"] = D.day_local.map(period)
        W[(arm, st)] = D
    return W


def paired_row(W, mask):
    cells = []
    for ia, ib, col in ((0, 1, "abs_in"), (2, 3, "abs_far"), (4, 2, "abs_far")):
        a, b = W[ARMS[ia]], W[ARMS[ib]]
        J = a[mask(a)].merge(b[mask(b)], on=KEY, suffixes=("_a", "_b"))
        r = AU.boot_mean(J, f"{col}_a", f"{col}_b")
        cells.append(f"{r['est']:+.2f} ({r['lo']:+.2f} to {r['hi']:+.2f}), {r['crossings']}" if r["runs"] else "-")
    return cells


def _init(R_):
    _G["R"] = R_; _G["arms"] = {k: Z.Params(**FZ["arms"][k]) for k in ("L_frozen", "Z_published")}


def _file(args):
    path, eids = args; rows = []
    for ep in pickle.load(open(path, "rb"))["episodes"]:
        if ep["episode_id"] not in eids:
            continue
        S = ep["subject"]; cw = Z.Crosswalk.from_json(R.CWS[R.SIDE], ep["direction"])
        obs = R.summarize_path(S[:, 0], S[:, 1], S[:, 2], np.hypot(S[:, 3], S[:, 4]), cw)
        po, jo = PD.pet_by_vehicle(S[:, 0], S[:, 1], S[:, 2], ep, obs["t_in"], obs["t_out"])
        mo = PD.movement(R.absolute(ep["vehs"][jo]["a"], ep))[1] if jo is not None else None
        for arm, prm in _G["arms"].items():
            for s in range(3):
                res = R.simulate(ep, prm, s, _G["R"], "entry", None, "entry", return_path=True)
                if res is None:
                    continue
                r, out = res; done = bool(np.isfinite(r["sim_cross_s"]))
                ps, js = (PD.pet_by_vehicle(out[:, 0], out[:, 1], out[:, 2], ep, r["sim_t_in"], r["sim_t_in"] + r["sim_cross_s"]) if done else (np.nan, None))
                ms = PD.movement(R.absolute(ep["vehs"][js]["a"], ep))[1] if js is not None else None
                rows.append({"episode_id": ep["episode_id"], "seed": s, "arm": arm, "completed": done, "obs_pet": po, "obs_move": mo,
                             "sim_pet": ps, "sim_move": ms, "sim_min_pet_replay": r["sim_min_pet"]})
    return rows


def share(x, thr):
    x = np.asarray(x, float)
    return f"{np.mean(x < thr):.1%}" if len(x) else "-"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run"); ap.add_argument("--workers", type=int, default=8); a = ap.parse_args()
    run = a.run or sorted(glob.glob(os.path.join(HERE, "output", "phase7_january_*")))[-1]
    od = os.path.join(run, "diagnostics"); os.makedirs(od, exist_ok=True)
    W = load(run); main_m = lambda D: ~D.event_hour.astype(bool)  # noqa: E731
    md = ["# January diagnostics (not part of the locked J1-J3 decisions)", "",
          "Paired primary differences, first arm minus second, mean over runs of |error| in s (95 % CI, crossings); negative = the first "
          "arm is closer to the recording. J1 = L_frozen - Z_published from the approach (curb entry); J2 = L_frozen - Z_published from "
          "the curb entry (far-lane entry); J3 = L_plus_C4_A3 - L_frozen from the curb entry (far-lane entry). Main population: hours "
          "flagged by the pre-specified volume rule left out.", "", "## By academic period", "",
          "Break = Jan 1-20 (winter break; winter session classes ran Jan 5-20). Term = from Wednesday, Jan 21, the first day of spring "
          "classes. The 21 flagged hours (Jan 21-23, daytime) are all term weekdays and are shown on their own line. Jan 16 ~16 h to "
          "Jan 21 ~11 h is mostly out under the signal rule.", "", "| period | J1 | J2 | J3 |", "|---|---|---|---|"]
    for p in ("break (Jan 1-20)", "term weekday", "term weekend"):
        md.append(f"| {p} | " + " | ".join(paired_row(W, lambda D, p=p: main_m(D) & (D.period == p))) + " |")
    md.append("| flagged hours (Jan 21-23) | " + " | ".join(paired_row(W, lambda D: D.event_hour.astype(bool))) + " |")
    md += ["", "## By local time of day (main population)", "", "| hours | J1 | J2 | J3 |", "|---|---|---|---|"]
    for nm, lo, hi in BANDS:
        md.append(f"| {nm} | " + " | ".join(paired_row(W, lambda D, lo=lo, hi=hi: main_m(D) & (D.hour_local >= lo) & (D.hour_local < hi))) + " |")
    md += ["", "## Incomplete simulations", "", "Runs per arm and start; an incomplete run is left out of the paired difference for that "
           "outcome (both arms) and counted here.", "",
           "| population | arm / start | runs | no simulated curb entry (J1) | no far-lane entry | no far-curb crossing |", "|---|---|---|---|---|---|"]
    for pop, m in (("main", main_m), ("flagged hours", lambda D: D.event_hour.astype(bool))):
        for k in ARMS:
            D = W[k][m(W[k])]
            ci = int(D.sim_t_in.isna().sum()) if k[1] == "approach" else "-"
            md.append(f"| {pop} | {k[0]} / {k[1]} | {len(D)} | {ci} | {int(D.sim_t_far.isna().sum())} | {int(D.sim_cross_s.isna().sum())} |")
    md += ["", "By period (main population, entry runs, no far-curb crossing): " + "; ".join(
        f"{p}: L_frozen {int(W[ARMS[2]][main_m(W[ARMS[2]]) & (W[ARMS[2]].period == p)].sim_cross_s.isna().sum())} of "
        f"{int((main_m(W[ARMS[2]]) & (W[ARMS[2]].period == p)).sum())}, Z_published "
        f"{int(W[ARMS[3]][main_m(W[ARMS[3]]) & (W[ARMS[3]].period == p)].sim_cross_s.isna().sum())}"
        for p in ("break (Jan 1-20)", "term weekday", "term weekend"))]
    # PET by vehicle movement
    eids = set(W[ARMS[2]].episode_id); byf = {}
    for e in eids:
        byf.setdefault(os.path.join(JR.CTX_DIR, e[:13] + ".pkl"), set()).add(e)
    rows = []
    with Pool(a.workers, initializer=_init, initargs=(float(FZ["R_red_median_s"]),)) as pool:
        for r in pool.imap_unordered(_file, list(byf.items())):
            rows += r
    P = pd.DataFrame(rows).merge(pd.read_csv(os.path.join(run, "eligibility.csv"))[["episode_id", "event_hour"]], on="episode_id")
    P.to_csv(os.path.join(od, "pet_runs.csv"), index=False)
    chk = []
    for arm, st in (("L_frozen", "entry"), ("Z_published", "entry")):
        J = P[P.arm == arm].merge(W[(arm, st)][KEY + ["sim_min_pet"]], on=KEY)
        x, y = J.sim_min_pet_replay.to_numpy(float), J.sim_min_pet.to_numpy(float)      # saved values went through CSV: compare to 1e-9
        same = bool((np.isclose(x, y, rtol=0, atol=1e-9) | (np.isnan(x) & np.isnan(y)) | ((x == y) & np.isinf(x))).all()) and len(J) == len(W[(arm, st)])
        chk.append(f"{arm}: {len(J)} runs, replayed min PET equals the saved run: {bool(same)}")
    M = P[~P.event_hour.astype(bool)]; o = M.drop_duplicates("episode_id")
    md += ["", "## Close passes (PET) by vehicle movement (main population; J2 setting, from the recorded curb entry)", "",
           "Replay check: " + "; ".join(chk) + ".", "",
           "PET = minimum post-encroachment time over vehicles (Phase 3 rule); movement of the vehicle that gives it, from its stored "
           "moving headings (context tracks are cut to the crossing window, so more vehicles are 'unknown' than in Phase 3). Simulated "
           "rows: runs with a far-curb crossing only.", "",
           "| movement of the minimum-PET vehicle | recorded: crossings | PET < 1.5 s (of all) | PET < 3 s (of all) | L_frozen: runs | < 1.5 s | < 3 s | Z_published: runs | < 1.5 s | < 3 s |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    L_ = M[(M.arm == "L_frozen") & M.completed]; Zp = M[(M.arm == "Z_published") & M.completed]
    for mv in ("through", "left", "right", "unknown"):
        oo, ll, zz = o[o.obs_move == mv], L_[L_.sim_move == mv], Zp[Zp.sim_move == mv]
        md.append(f"| {mv} | {len(oo)} | {np.sum(oo.obs_pet < 1.5) / len(o):.1%} | {np.sum(oo.obs_pet < 3) / len(o):.1%} | {len(ll)} | "
                  f"{np.sum(ll.sim_pet < 1.5) / len(L_):.1%} | {np.sum(ll.sim_pet < 3) / len(L_):.1%} | {len(zz)} | "
                  f"{np.sum(zz.sim_pet < 1.5) / len(Zp):.1%} | {np.sum(zz.sim_pet < 3) / len(Zp):.1%} |")
    md.append(f"| any | {len(o)} | {share(o.obs_pet, 1.5)} | {share(o.obs_pet, 3)} | {len(L_)} | {share(L_.sim_pet, 1.5)} | {share(L_.sim_pet, 3)} | "
              f"{len(Zp)} | {share(Zp.sim_pet, 1.5)} | {share(Zp.sim_pet, 3)} |")
    md += ["", "**Limit of this comparison.** The replay is one way: recorded drivers react to the real pedestrian and cannot react "
           "to the simulated one. A driver who slowed or yielded for the recorded person drives on as recorded when the simulated "
           "pedestrian is somewhere else, so simulated close passes mix model error with the missing driver response. The levels "
           "say nothing about how often real conflicts would occur and are not a safety measure; only the mix by movement is "
           "comparable, and only as a diagnostic (on development data the open-loop levels were about twice the recorded ones)."]
    NL = chr(10); open(os.path.join(od, "diagnostics.md"), "w", encoding="utf-8").write(NL.join(md) + NL); print(NL.join(md))


if __name__ == "__main__":
    main()
