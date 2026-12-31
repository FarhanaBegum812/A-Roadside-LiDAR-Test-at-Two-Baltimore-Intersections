"""Phase 7: the single January 2026 run, J1-J3 (PROTOCOL "Phase 6 rules" and "Phase 7 implementation rules").

  py -3.12 pedmodel/january_run.py [--workers 20] [--resume output/phase7_january_<time>]

Steps (each frozen worker runs unchanged through january_reader):
 0. Guards: every frozen SHA-256 matches; no earlier run has scored; R = 86.0 s; the v2 interval list is read and hashed.
 1. Phase 2 extraction on January (all crosswalks) -> event hours (D2).
 2. Replay contexts (north) -> eligibility from signal_unknown_v2.json; signal check against the pooled phase events.
 3. Replays, eligible crossings, 3 seeds: L_frozen and Z_published from the approach (J1) and from the entry (J2);
    L_plus_C4_A3 from the entry (J3, against L_frozen from the entry).
 4. Scoring: main result without event hours; event hours separately; then the `scored` flag.
Output: output/phase7_january_<time>/ (crossings_jan.csv, hours.csv, eligibility.csv, runs_<arm>_<start>.csv, report.md,
results.json, run_log.json, scored)
"""
import argparse
import csv
import glob
import hashlib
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
import january_finalize as F  # noqa: E402
import january_reader as JR  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402
from step2_compare import KEY, boot  # noqa: E402

FZ = os.path.join(HERE, "output", "frozen_model_2026-11-24_14-33")
ARMS = [("L_frozen", "approach"), ("Z_published", "approach"), ("L_frozen", "entry"), ("Z_published", "entry"), ("L_plus_C4_A3", "entry")]
LABELS = ["P green", "after X, before P", "after P, before X", "X green"]


def frozen_check():
    fz = json.load(open(os.path.join(FZ, "frozen_model.json"))); bad = []
    for k, v in fz["sha256"].items():
        p = os.path.join(HERE, k) if os.path.exists(os.path.join(HERE, k)) else os.path.join(HERE, "output", k)
        if hashlib.sha256(open(p, "rb").read()).hexdigest() != v:
            bad.append(k)
    for f in os.listdir(os.path.join(FZ, "code")):
        if open(os.path.join(FZ, "code", f), "rb").read() != open(os.path.join(HERE, f), "rb").read():
            bad.append("code/" + f)
    return fz, bad


def phase2(J, workers):
    rows, hours = [], []
    with Pool(workers, initializer=JR.init_win, initargs=(PCA.code_key(),)) as pool:
        for n, r in enumerate(pool.imap_unordered(PCA.run_hour, J), 1):
            for x in r["rows"]:
                x["data_role"] = "locked test 1 (January 2026)"
            rows += r["rows"]; q = dict(r["quality"]); q["skipped"] = r["skipped"] or ""; hours.append(q)
            if n % 100 == 0 or n == len(J):
                print(f"  Phase 2: {n}/{len(J)} hours", flush=True)
    rows.sort(key=lambda r: r["t_in"]); hours.sort(key=lambda h: h["hour"])
    return rows, hours


def contexts(J, workers):
    with Pool(workers, initializer=JR.init_ctx, initargs=(R.code_key(),)) as pool:
        for n, _ in enumerate(pool.imap_unordered(R.context_hour, J), 1):
            if n % 100 == 0 or n == len(J):
                print(f"  contexts: {n}/{len(J)} hours", flush=True)


def index(U, flags):
    key = R.code_key(); out = []
    for f in sorted(glob.glob(os.path.join(JR.CTX_DIR, "*.pkl"))):
        c = pickle.load(open(f, "rb"))
        if c.get("key") != key:
            raise RuntimeError(f"stale January context {f}")
        for e in c["episodes"]:
            lt = pd.Timestamp(e["t_in"], unit="s", tz="UTC").tz_convert("America/New_York")
            out.append({"file": f, "episode_id": e["episode_id"], "t_in": e["t_in"], "t_out": e["t_out"],
                        "day_local": str(lt.date()), "hour_local": lt.hour, "eligible": JR.eligible(U, e["t_in"], e["t_out"]),
                        "event_hour": (str(lt.date()), lt.hour) in flags})
    return pd.DataFrame(out)


def signal_check(I):
    E, _, _ = F.pooled_events(); ents = {}
    for f, g in I[I.eligible].groupby("file"):
        ids = set(g.episode_id)
        for e in pickle.load(open(f, "rb"))["episodes"]:
            if e["episode_id"] in ids:
                for t, gr, ye in e["signal"]:
                    ents[t] = (gr, ye)
    t = np.array(sorted(ents)); S = F.columns_at(E, t + 0.006)       # stored times are frame times rounded to 0.01 s
    S["t"] = t
    norm = lambda s: frozenset(x for x in str(s).split("-") if x and x != "none")  # noqa: E731
    bad = sum(norm(ents[tt][0]) != norm(gg) or norm(ents[tt][1]) != norm(yy) for tt, gg, yy in zip(S.t, S.green, S.yellow))
    return int(bad), len(t)


def replays(I, arms_prm, Rr, workers, run):
    use = I[I.eligible]; tasks = [(f, set(g.episode_id)) for f, g in use.groupby("file")]
    for arm, start in ARMS:
        path = os.path.join(run, f"runs_{arm}_{start}.csv")
        if os.path.exists(path):
            print(f"  {arm} / {start}: kept from the resumed run", flush=True); continue
        t0 = time.time(); rows = []
        with Pool(workers, initializer=R._init_run, initargs=(arms_prm[arm], Rr, 3, None, None, start, None, "entry")) as pool:
            for r in pool.imap_unordered(R.run_file, tasks):
                rows += r
        pd.DataFrame(rows).to_csv(path, index=False)
        print(f"  {arm} / {start}: {len(rows)} runs, {(time.time() - t0) / 60:.1f} min", flush=True)


def load_runs(run, arm, start, I):
    D = pd.read_csv(os.path.join(run, f"runs_{arm}_{start}.csv"))
    D = D.merge(I[["episode_id", "event_hour", "hour_local"]], on="episode_id", how="left")
    D["abs_in"] = D.sim_t_in_err.abs(); D["abs_far"] = D.sim_t_far_err.abs(); D["abs_cross"] = D.cross_err.abs()
    return D


def paired(A_, B_, col, mask=None):
    """mean over runs of |error| in A_ minus in B_ (paired by crossing and seed); CI by resampling crossings"""
    J = A_.merge(B_, on=KEY, suffixes=("_a", "_b"))
    if mask is not None:
        J = J[mask(J)]
    d = J[f"{col}_a"] - J[f"{col}_b"]; est, lo, hi = boot(d, J.episode_id)
    return {"est": est, "lo": lo, "hi": hi, "runs": int(d.notna().sum()), "left_out": int(d.isna().sum()),
            "crossings": int(J.episode_id[d.notna()].nunique()), "pass": bool(hi < 0)}


def fmt(r, u="s"):
    return f"{r['est']:+.2f} {u} (95 % CI {r['lo']:+.2f} to {r['hi']:+.2f}); {r['crossings']} crossings, {r['runs']} paired runs, {r['left_out']} left out"


def score(run, I, meta):
    W = {(a, s): load_runs(run, a, s, I) for a, s in ARMS}
    res = {"meta": meta}; md = ["# Phase 7: January 2026 locked test 1 (J1-J3)", ""]
    md += [f"North crossings (complete, crossing rule) in January: {meta['north_crossings']:,}; signal window overlaps an unknown interval "
           f"(left out): {meta['signal_excluded']:,} ({meta['signal_excluded'] / max(meta['north_crossings'], 1):.1%}); eligible: "
           f"{meta['eligible']:,}, of which in event hours: {meta['eligible_event']:,} (reported separately). Event hours: "
           f"{meta['event_hours'] or 'none'}. Signal check: {meta['signal_mismatch']} mismatches at {meta['signal_points']:,} stored "
           f"signal changes. R = {meta['R']} s; 3 seeds; frozen code unchanged.", ""]
    for part, keep in (("main (event hours out)", False), ("event hours", True)):
        S = {k: v[v.event_hour == keep] for k, v in W.items()}
        if not len(S[("L_frozen", "entry")]):
            md += [f"## {part}: no crossings", ""]; continue
        L1, Z1, L2, Z2, A3 = S[ARMS[0]], S[ARMS[1]], S[ARMS[2]], S[ARMS[3]], S[ARMS[4]]
        j1 = paired(L1, Z1, "abs_in"); j1s = paired(L1, Z1, "abs_in", lambda J: ~J.side_entry_a.astype(bool))
        j2 = paired(L2, Z2, "abs_far"); j2c = paired(L2, Z2, "abs_cross"); j2p = paired(L2, Z2, "pos_rmse_m")
        st = lambda J: J.obs_two_stage_a.astype(bool)  # noqa: E731
        j3 = paired(A3, L2, "abs_far"); j3s = paired(A3, L2, "abs_far", st); j3w = paired(A3, L2, "abs_far", lambda J: ~st(J))
        res[part] = {"J1": j1, "J1_side_entries_out": j1s, "J2": j2, "J2_curb_to_curb": j2c, "J2_position_rmse": j2p,
                     "J3": j3, "J3_recorded_stoppers": j3s, "J3_recorded_walkthroughs": j3w}
        md += [f"## {part}", "", "Paired differences: mean over runs of |error| (or RMSE) in the first arm minus the second; negative = "
               "the first arm is closer to the recording. Pass (D4) = 95 % CI below 0.", "",
               f"- **J1 curb (L_frozen - Z_published, from the approach), |curb-entry time error|**: {fmt(j1)} -> "
               f"**{'PASS' if j1['pass'] else 'not passed'}**. Side entries out: {fmt(j1s)}.",
               f"- **J2 walking (L_frozen - Z_published, from the entry), |far-lane entry time error|**: {fmt(j2)} -> "
               f"**{'PASS' if j2['pass'] else 'not passed'}**. Curb-to-curb: {fmt(j2c)}. Position RMSE: {fmt(j2p, 'm')}.",
               f"- **J3 C4 (L_plus_C4_A3 - L_frozen, from the entry), |far-lane entry time error|**: {fmt(j3)} -> "
               f"**{'supports C4' if j3['pass'] else 'does not support C4'}**. Recorded stoppers: {fmt(j3s)}. Recorded walk-throughs: {fmt(j3w)}.", ""]
        o = L1.drop_duplicates("episode_id")
        md += ["Entry stage at the curb (J1 runs; recorded = per crossing):", "", "| | " + " | ".join(LABELS) + " | did not enter | within 2 s | median error s |",
               "|---|" + "---|" * (len(LABELS) + 3)]
        md.append("| recorded | " + " | ".join(f"{np.mean(o.obs_label == x):.1%}" for x in LABELS) + " | | | |")
        for nm, D in (("L_frozen", L1), ("Z_published", Z1)):
            v = D.sim_t_in_err.dropna()
            md.append(f"| {nm} | " + " | ".join(f"{np.mean(D.sim_label == x):.1%}" for x in LABELS) +
                      f" | {np.mean(D.sim_label == 'did not enter'):.1%} | {np.mean(v.abs() <= 2):.1%} | {v.median():.1f} |")
        md += ["", "Walking (entry runs): | arm | runs | no far-lane entry | no far-curb | far-lane err median (abs median) s | curb-to-curb err median s | position RMSE median m | two-stage runs (recorded crossings) |",
               "|---|---|---|---|---|---|---|---|"]
        for nm, D in (("L_frozen", L2), ("Z_published", Z2), ("L_plus_C4_A3", A3)):
            md.append(f"| {nm} | {len(D)} | {int(D.sim_t_far.isna().sum())} | {int(D.sim_cross_s.isna().sum())} | {D.sim_t_far_err.median():.2f} "
                      f"({D.abs_far.median():.2f}) | {D.cross_err.median():.2f} | {D.pos_rmse_m.median():.2f} | {D.sim_two_stage.mean():.1%} "
                      f"({D.drop_duplicates('episode_id').obs_two_stage.mean():.1%}) |")
        md += ["", "Diagnostics by local hour band (paired primary differences):", "", "| hours | J1 | J2 | J3 |", "|---|---|---|---|"]
        for nm, lo, hi in (("00-07", 0, 7), ("07-10", 7, 10), ("10-16", 10, 16), ("16-19", 16, 19), ("19-24", 19, 24)):
            m = lambda J: (J.hour_local_a >= lo) & (J.hour_local_a < hi)  # noqa: E731
            cells = []
            for a_, b_, c_ in ((L1, Z1, "abs_in"), (L2, Z2, "abs_far"), (A3, L2, "abs_far")):
                r = paired(a_, b_, c_, m)
                cells.append(f"{r['est']:+.2f} ({r['lo']:+.2f} to {r['hi']:+.2f}), {r['crossings']}" if r["runs"] else "-")
            md.append(f"| {nm} | " + " | ".join(cells) + " |")
        md.append("")
    md += ["Limits stated with every result (PROTOCOL D1): C2 is a correction, not a clearance behavior; far-lane exposure after P green "
           "is understated (4.7 vs 5.3 s on development data); close-pass levels from the open-loop replay are about twice the recorded ones. "
           "PET by vehicle movement and term / break are diagnostics still to be added."]
    NL = chr(10); open(os.path.join(run, "report.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    json.dump(res, open(os.path.join(run, "results.json"), "w"), indent=1, default=float)
    print(NL.join(md))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--workers", type=int, default=20); ap.add_argument("--resume"); a = ap.parse_args()
    done = [d for d in glob.glob(os.path.join(HERE, "output", "phase7_january_*")) if os.path.exists(os.path.join(d, "scored"))]
    if done:
        raise SystemExit(f"January has already been scored: {done} (PROTOCOL: run once)")
    fz, bad = frozen_check()
    if bad:
        raise SystemExit(f"frozen files changed: {bad}")
    Rr = float(fz["R_red_median_s"])
    if R.red_duration_median() != Rr:
        raise SystemExit("R differs from the frozen value")
    arms_prm = {k: Z.Params(**v) for k, v in fz["arms"].items()}
    U, ver, sha = JR.load_unknown()
    run = a.resume or os.path.join(HERE, "output", "phase7_january_" + datetime.now().strftime("%Y-%m-%d_%H-%M")); os.makedirs(run, exist_ok=True)
    log = {"started": datetime.now().isoformat(timespec="seconds"), "frozen_model": FZ, "frozen_files_unchanged": True,
           "unknown_list_version": ver, "unknown_list_sha256": sha, "R": Rr, "workers": a.workers}
    J = JR.jan_jobs(); print(f"{len(J)} January hours -> {run}", flush=True)
    t0 = time.time(); rows, hours = phase2(J, a.workers)
    cols = ["day_local", "weekday", "hour_local", "time_local", "crosswalk", "status", "direction", "duration_s", "t_in", "t_out", "source", "data_role"]
    with open(os.path.join(run, "crossings_jan.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    pd.DataFrame(hours).to_csv(os.path.join(run, "hours.csv"), index=False)
    flags, table = JR.event_hours(rows); table.to_csv(os.path.join(run, "event_hour_table.csv"), index=False)
    log["phase2_min"] = round((time.time() - t0) / 60, 1); print(f"  event hours: {sorted(flags)}", flush=True)
    t0 = time.time(); contexts(J, a.workers); log["contexts_min"] = round((time.time() - t0) / 60, 1)
    I = index(U, flags); I.drop(columns="file").to_csv(os.path.join(run, "eligibility.csv"), index=False)
    mism, npts = signal_check(I); print(f"  signal check: {mism} mismatches at {npts} stored changes", flush=True)
    t0 = time.time(); replays(I, arms_prm, Rr, a.workers, run); log["replays_min"] = round((time.time() - t0) / 60, 1)
    meta = {"north_crossings": int(len(I)), "signal_excluded": int((~I.eligible).sum()), "eligible": int(I.eligible.sum()),
            "eligible_event": int((I.eligible & I.event_hour).sum()), "event_hours": sorted(flags), "signal_mismatch": mism,
            "signal_points": npts, "R": Rr, "hours": len(J), "hours_skipped_phase2": int(sum(bool(h["skipped"]) for h in hours)),
            "unknown_list_sha256": sha}
    log.update(meta); json.dump(log, open(os.path.join(run, "run_log.json"), "w"), indent=1, default=str)
    score(run, I, meta)
    open(os.path.join(run, "scored"), "w").write(datetime.now().isoformat(timespec="seconds") + "\n")
    print("scored ->", run)


if __name__ == "__main__":
    main()
