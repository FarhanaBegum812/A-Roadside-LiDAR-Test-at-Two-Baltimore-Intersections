"""The single Argonne run, J1-J3 (PROTOCOL "Argonne: locked test between sites"). Hardened runner:
  - exclusive lock (created atomically; a second launch, or a scored earlier run, refuses);
  - frozen SHA-256 check; the test-day hours must equal the clock calendar Nov 8-30 (552 hours);
  - context index reads only the job list's hours; every arm file is written to a temporary name and renamed only
    when complete; resume accepts only complete files;
  - scoring is blocked on any signal conflict between contexts;
  - keys reconciled before any difference: every arm holds exactly one row per expected crossing and seed.

  py -3.12 pedmodel/argonne_run.py [--workers 8] [--resume output/phase7_argonne_<time>]
"""
import argparse
import glob
import json
import os
import pickle
import sys
import time
from datetime import datetime
from multiprocessing import Pool

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import argonne_reader as AR  # noqa: E402
import january_audit as AU  # noqa: E402
import january_reader as JR  # noqa: E402
import january_run as JRun  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402
from step2_compare import KEY, boot  # noqa: E402

ARMS = [("L_frozen", "approach"), ("Z_published", "approach"), ("L_frozen", "entry"), ("Z_published", "entry"), ("L_plus_C4_A3", "entry")]
CACHE = os.path.join(AR.BASE, "_cache"); LOCK = os.path.join(HERE, "output", "phase7_argonne.lock"); MIN_N = 100


def phase2(J, workers):
    rows = []
    with Pool(workers, initializer=AR.init_win, initargs=(PCA.code_key(), os.path.join(CACHE, "win"))) as pool:
        for n, r in enumerate(pool.imap_unordered(PCA.run_hour, J), 1):
            for x in r["rows"]:
                x["data_role"] = "Argonne locked test (Nov 8-30 2025)"
            rows += r["rows"]
            if n % 100 == 0 or n == len(J):
                print(f"  Phase 2: {n}/{len(J)} hours", flush=True)
    return rows


def contexts(J, side, workers):
    AR.set_side(side); key = R.code_key(); d = os.path.join(CACHE, "ctx", side)
    with Pool(workers, initializer=AR.init_ctx, initargs=(key, d, side)) as pool:
        for n, _ in enumerate(pool.imap_unordered(R.context_hour, J), 1):
            if n % 184 == 0 or n == len(J):
                print(f"  contexts {side}: {n}/{len(J)} hours", flush=True)
    return d, key


def index(J, d, key, U, flags):
    out = []
    for name in sorted(j[0] for j in J):                       # job-list hours only
        c = pickle.load(open(os.path.join(d, name + ".pkl"), "rb"))
        if c.get("key") != key:
            raise RuntimeError(f"stale context {name}")
        for e in c["episodes"]:
            lt = pd.Timestamp(e["t_in"], unit="s", tz="UTC").tz_convert("America/New_York")
            out.append({"file": os.path.join(d, name + ".pkl"), "episode_id": e["episode_id"], "t_in": e["t_in"], "t_out": e["t_out"],
                        "day_local": str(lt.date()), "hour_local": lt.hour, "eligible": JR.eligible(U, e["t_in"], e["t_out"]),
                        "event_hour": (str(lt.date()), lt.hour) in flags})
    return pd.DataFrame(out)


def conflicts(I):
    by_t = {}
    for f, g in I[I.eligible].groupby("file"):
        ids = set(g.episode_id)
        for e in pickle.load(open(f, "rb"))["episodes"]:
            if e["episode_id"] in ids:
                for s in e["signal"]:
                    by_t.setdefault(s[0], set()).add((AU.S(s[1]), AU.S(s[2])))
    return sum(len(v) > 1 for v in by_t.values()), len(by_t)


def expected(I, side):
    AR.set_side(side); exp = {"approach": set(), "entry": set()}; files = {}
    for f, g in I[I.eligible].groupby("file"):
        ids = set(g.episode_id)
        for e in pickle.load(open(f, "rb"))["episodes"]:
            if e["episode_id"] in ids:
                ok, side_e = AU.runnable(e)
                if ok:
                    exp["approach"] |= {(e["episode_id"], s) for s in range(3)}
                    if not side_e:
                        exp["entry"] |= {(e["episode_id"], s) for s in range(3)}
    return exp


def replays(I, side, arms_prm, Rr, workers, out):
    tasks = [(f, set(g.episode_id)) for f, g in I[I.eligible].groupby("file")]
    for arm, start in ARMS:
        path = os.path.join(out, f"runs_{arm}_{start}.csv")
        if os.path.exists(path):
            print(f"  {side} {arm}/{start}: complete file kept", flush=True); continue
        t0 = time.time(); rows = []
        with Pool(workers, initializer=AR.init_run, initargs=(side, arms_prm[arm], Rr, 3, start, "entry")) as pool:
            for r in pool.imap_unordered(R.run_file, tasks):
                rows += r
        D = pd.DataFrame(rows); D["crosswalk"] = side
        tmp = path + ".part"; D.to_csv(tmp, index=False); os.replace(tmp, path)
        print(f"  {side} {arm}/{start}: {len(rows)} runs, {(time.time() - t0) / 60:.1f} min", flush=True)


def paired(a, b, col, mask=None):
    J = a.merge(b, on=KEY, suffixes=("_a", "_b"), validate="one_to_one")
    if mask is not None:
        J = J[mask(J)]
    d = J[f"{col}_a"] - J[f"{col}_b"]; est, lo, hi = boot(d, J.episode_id)
    return {"est": est, "lo": lo, "hi": hi, "runs": int(d.notna().sum()), "left_out": int(d.isna().sum()),
            "crossings": int(J.episode_id[d.notna()].nunique()), "pass": bool(hi < 0)}


def score(W, med_sides):
    res = {}
    for part, keep in (("main (event hours out)", False), ("event hours", True)):
        S = {k: v[v.event_hour == keep] for k, v in W.items()}
        if not len(S[ARMS[2]]):
            res[part] = "no crossings"; continue
        L1, Z1, L2, Z2, A3 = (S[a] for a in ARMS)
        A3m, L2m = A3[A3.crosswalk.isin(med_sides)], L2[L2.crosswalk.isin(med_sides)]
        st = lambda J: J.obs_two_stage_a.astype(bool)  # noqa: E731
        r = {"J1": paired(L1, Z1, "abs_in"), "J1_side_entries_out": paired(L1, Z1, "abs_in", lambda J: ~J.side_entry_a.astype(bool)),
             "J2": paired(L2, Z2, "abs_far"), "J2_curb_to_curb": paired(L2, Z2, "abs_cross"), "J2_position_rmse": paired(L2, Z2, "pos_rmse_m")}
        if len(A3m):
            r.update({"J3": paired(A3m, L2m, "abs_far"), "J3_recorded_stoppers": paired(A3m, L2m, "abs_far", st),
                      "J3_recorded_walkthroughs": paired(A3m, L2m, "abs_far", lambda J: ~st(J))})
        for cw in sorted(L1.crosswalk.unique()):
            m = lambda D, cw=cw: D[D.crosswalk == cw]  # noqa: E731
            r[f"J1 {cw}"] = paired(m(L1), m(Z1), "abs_in"); r[f"J2 {cw}"] = paired(m(L2), m(Z2), "abs_far")
        res[part] = r
    return res


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=8); ap.add_argument("--resume"); a = ap.parse_args()
    if [d for d in glob.glob(os.path.join(HERE, "output", "phase7_argonne_*")) if os.path.exists(os.path.join(d, "scored"))]:
        raise SystemExit("Argonne has already been scored (PROTOCOL: run once)")
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
    except FileExistsError:
        raise SystemExit(f"another Argonne run holds {LOCK}")
    try:
        fz, bad = JRun.frozen_check()
        if bad:
            raise SystemExit(f"frozen files changed: {bad}")
        arms_prm = {k: Z.Params(**v) for k, v in fz["arms"].items()}
        J = AR.test_jobs(); cal = AU.calendar("2025-11-08", "2025-11-30")
        if {j[0] for j in J} != cal:
            raise SystemExit("test hours differ from the calendar")
        U = np.array(json.load(open(AR.UNKNOWN))["intervals_epoch_s"], float).reshape(-1, 2); cwj = AR.crosswalks()
        run = a.resume or os.path.join(HERE, "output", "phase7_argonne_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(run, exist_ok=True)
        print(f"{len(J)} test hours -> {run}", flush=True); log = {"started": datetime.now().isoformat(timespec="seconds"), "hours": len(J)}
        rows = phase2(J, a.workers)
        pd.DataFrame(rows)[["day_local", "hour_local", "crosswalk", "status", "direction", "t_in", "t_out"]].to_csv(os.path.join(run, "crossings_argonne.csv"), index=False)
        flags, table = JR.event_hours(rows); table.to_csv(os.path.join(run, "event_hour_table.csv"), index=False)
        print(f"  event hours: {sorted(flags)}", flush=True)
        W, included, counts = {k: [] for k in ARMS}, [], {}
        for side in cwj["crosswalks"]:
            d, key = contexts(J, side, a.workers); I = index(J, d, key, U, flags)
            ne = int(I.eligible.sum()); counts[side] = {"complete": len(I), "eligible": ne}
            if ne < MIN_N:
                print(f"  {side}: {ne} eligible crossings < {MIN_N}: not tested", flush=True); continue
            nconf, npts = conflicts(I); counts[side]["signal_conflicts"] = nconf
            if nconf:
                raise SystemExit(f"{side}: {nconf} conflicting signal times; scoring blocked")
            out = os.path.join(run, side); os.makedirs(out, exist_ok=True); I.drop(columns="file").to_csv(os.path.join(out, "eligibility.csv"), index=False)
            replays(I, side, arms_prm, cwj["mapping"][side]["R"], a.workers, out)
            exp = expected(I, side); ev = dict(zip(I.episode_id, I.event_hour))
            for arm, st in ARMS:
                D = pd.read_csv(os.path.join(out, f"runs_{arm}_{st}.csv")); k = list(zip(D.episode_id, D.seed))
                if len(k) != len(set(k)) or set(k) != exp[st]:
                    raise SystemExit(f"{side} {arm}/{st}: keys do not reconcile ({len(k)} rows, {len(set(k))} unique, {len(exp[st])} expected)")
                D["event_hour"] = D.episode_id.map(ev); D["abs_in"] = D.sim_t_in_err.abs(); D["abs_far"] = D.sim_t_far_err.abs(); D["abs_cross"] = D.cross_err.abs()
                W[(arm, st)].append(D)
            included.append(side); counts[side]["keys"] = "reconciled"
        W = {k: pd.concat(v, ignore_index=True) for k, v in W.items()}
        med = [s for s in included if cwj["crosswalks"][s]["medians_s"]]
        res = score(W, med)
        log.update({"included": included, "median_crosswalks": med, "counts": counts, "event_hours": sorted(flags),
                    "R": {s: cwj["mapping"][s]["R"] for s in included}, "unknown_hours": float(sum(b - a for a, b in U) / 3600)})
        json.dump(log, open(os.path.join(run, "run_log.json"), "w"), indent=1, default=str)
        json.dump(res, open(os.path.join(run, "results.json"), "w"), indent=1, default=float)
        f = lambda r: f"{r['est']:+.2f} (95% CI {r['lo']:+.2f} to {r['hi']:+.2f}); {r['crossings']} crossings, {r['runs']} runs, {r['left_out']} left out -> {'PASS' if r['pass'] else 'not passed'}"  # noqa: E731
        md = ["# Argonne locked test between sites (Nov 8-30 2025)", "", f"Crosswalks tested: {included}; J3 on {med}. Counts: {counts}. Event hours: {sorted(flags)}.", ""]
        for part, r in res.items():
            md += [f"## {part}", ""] + ([f"- {k}: {f(v)}" for k, v in r.items()] if isinstance(r, dict) else [r]) + [""]
        open(os.path.join(run, "report.md"), "w", encoding="utf-8").write("\n".join(md) + "\n"); print("\n".join(md))
        open(os.path.join(run, "scored"), "w").write(datetime.now().isoformat(timespec="seconds") + "\n")
    finally:
        os.remove(LOCK)


if __name__ == "__main__":
    main()
