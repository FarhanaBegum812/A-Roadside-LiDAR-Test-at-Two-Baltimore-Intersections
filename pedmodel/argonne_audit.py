"""Post-run audit of the Argonne run (PROTOCOL Argonne rules; January audit checks adapted: no controller log, so the
stored signal states are checked against the archive's own signal columns at the same frames).

  py -3.12 pedmodel/argonne_audit.py [--run output/phase7_argonne_<time>]

1 population (calendar Nov 8-30 = 552 h; caches; Phase 2 vs contexts per hour; eligibility and event hours recomputed)
2 keys per tested crosswalk and start (one row per expected crossing and seed; pairs share keys)
3 signal inputs (every stored state, no deduplication: conflicts, empty histories, state vs the signal columns at the
  frame, eligible windows vs the unknown list)
5 estimates reproduced independently (pooled and per crosswalk; event hours apart)
Exit 0 = CLEAN, 2 = NOT CLEAN. Output: <run>/audit/audit.md, audit.json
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
import argonne_reader as AR  # noqa: E402
import argonne_setup as AS  # noqa: E402
import january_audit as AU  # noqa: E402
import replay as R  # noqa: E402

ARMS = AU.ARMS; KEY = ["episode_id", "seed"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run"); a = ap.parse_args()
    run = a.run or sorted(glob.glob(os.path.join(HERE, "output", "phase7_argonne_*")))[-1]
    if not os.path.exists(os.path.join(run, "scored")):
        raise SystemExit("not scored")
    log = json.load(open(os.path.join(run, "run_log.json"))); res = json.load(open(os.path.join(run, "results.json")))
    U = np.array(json.load(open(AR.UNKNOWN))["intervals_epoch_s"], float).reshape(-1, 2); cwj = AR.crosswalks()
    cal = AU.calendar("2025-11-08", "2025-11-30"); J = AR.test_jobs(); P = {"calendar_hours": len(cal), "jobs_match_calendar": {j[0] for j in J} == cal}
    wdir = os.path.join(AR.BASE, "_cache", "win"); wf = {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(wdir, "*.json"))}
    P["win_hours_match_calendar"] = wf == cal
    rows_h = {h: json.load(open(os.path.join(wdir, h + ".json")))["rows"] for h in sorted(cal)}
    rows = [r for h in sorted(cal) for r in rows_h[h]]
    d = pd.DataFrame([r for r in rows if r["status"] == "complete"])
    n = d.groupby(["day_local", "hour_local"]).size().rename("n").reset_index(); n["wd"] = pd.to_datetime(n.day_local).dt.dayofweek
    med = n.groupby(["wd", "hour_local"]).n.transform("median"); flags = {(x, int(y)) for x, y, f in zip(n.day_local, n.hour_local, (n.n > 3 * med) & (n.n >= 30)) if f}
    P["event_hours_match_run"] = sorted(map(list, flags)) == sorted(map(list, log["event_hours"]))
    K, Sg, W, eps_all, el_all = {}, {"conflicting_times": 0, "empty_histories": 0, "state_vs_columns_mismatch": 0, "eligible_window_overlaps_unknown": 0}, {k: [] for k in ARMS}, [], {}
    for side in log["included"]:
        AR.set_side(side); key = R.code_key(); cdir = os.path.join(AR.BASE, "_cache", "ctx", side)
        cf = {os.path.basename(f)[:-4] for f in glob.glob(os.path.join(cdir, "*.pkl"))}; P[f"{side}: ctx hours match calendar"] = cf == cal
        hd, eps = 0, []
        for h in sorted(cal):
            c = pickle.load(open(os.path.join(cdir, h + ".pkl"), "rb"))
            if c.get("key") != key:
                P[f"{side}: stale key"] = h
            p2 = sorted((round(r["t_in"], 3), r["direction"]) for r in rows_h[h] if r["status"] == "complete" and r["crosswalk"] == side)
            cx = sorted((round(e["t_in"], 3), e["direction"]) for e in c["episodes"]); hd += p2 != cx; eps += c["episodes"]
        P[f"{side}: hours where Phase 2 and contexts differ"] = hd
        el = {e["episode_id"]: not bool(((U[:, 0] <= e["t_out"] + R.POST_S) & (U[:, 1] > e["t_in"] - R.PRE_S - R.SIG_PRE)).any()) for e in eps}
        E = pd.read_csv(os.path.join(run, side, "eligibility.csv")); P[f"{side}: eligibility differs"] = int(sum(el.get(i) != bool(v) for i, v in zip(E.episode_id, E.eligible)))
        exp = {"approach": set(), "entry": set()}
        for e in eps:
            if el[e["episode_id"]]:
                ok, se = AU.runnable(e)
                if ok:
                    exp["approach"] |= {(e["episode_id"], s) for s in range(3)}
                    if not se:
                        exp["entry"] |= {(e["episode_id"], s) for s in range(3)}
        for arm, st in ARMS:
            D = pd.read_csv(os.path.join(run, side, f"runs_{arm}_{st}.csv")); k = list(zip(D.episode_id, D.seed))
            K[f"{side} {arm}/{st}"] = {"rows": len(D), "duplicates": len(k) - len(set(k)), "missing": len(exp[st] - set(k)), "unexpected": len(set(k) - exp[st])}
            ev = {e["episode_id"]: (pd.Timestamp(e["t_in"], unit="s", tz="UTC").tz_convert("America/New_York").strftime("%Y-%m-%d"),
                                    pd.Timestamp(e["t_in"], unit="s", tz="UTC").tz_convert("America/New_York").hour) in flags for e in eps}
            D["event_hour"] = D.episode_id.map(ev); W[(arm, st)].append(D)
        eps_all += [e for e in eps if el[e["episode_id"]]]
    # signal: every stored entry
    by_t = {}
    for e in eps_all:
        if not e["signal"]:
            Sg["empty_histories"] += 1
        for s in e["signal"]:
            by_t.setdefault(round(s[0], 2), set()).add((AU.S(s[1]), AU.S(s[2])))
    Sg["conflicting_times"] = sum(len(v) > 1 for v in by_t.values()); Sg["stored_times"] = len(by_t)
    with Pool(8) as pool:
        Sdf = pd.concat(pool.map(AS.sig_points, AR.files("geometry")[-1:] + AR.files("test"), chunksize=8), ignore_index=True)
    Sdf["t"] = np.round(AR.A.epoch(Sdf.time), 2); col = {t: (AU.S(g), AU.S(y)) for t, g, y in zip(Sdf.t, Sdf.green, Sdf.yellow)}
    Sg["state_vs_columns_mismatch"] = sum(1 for t, v in by_t.items() for st in v if col.get(t) != st)
    Sg["eligible_window_overlaps_unknown"] = sum(bool(((U[:, 0] <= e["t_out"] + R.POST_S) & (U[:, 1] > e["t_in"] - R.PRE_S - R.SIG_PRE)).any()) for e in eps_all)
    W = {k: pd.concat(v, ignore_index=True) for k, v in W.items()}
    for D in W.values():
        D["abs_in"] = D.sim_t_in_err.abs(); D["abs_far"] = D.sim_t_far_err.abs(); D["abs_cross"] = D.cross_err.abs()
    Es, ok_est = {}, True
    med = log["median_crosswalks"]
    for part, keep in (("main (event hours out)", False), ("event hours", True)):
        if not isinstance(res.get(part), dict):
            ok_est &= not len(W[ARMS[2]][W[ARMS[2]].event_hour == keep]); continue
        V = {k: v[v.event_hour == keep] for k, v in W.items()}
        spec = {"J1": (0, 1, "abs_in", None), "J1_side_entries_out": (0, 1, "abs_in", "ns"), "J2": (2, 3, "abs_far", None), "J2_curb_to_curb": (2, 3, "abs_cross", None),
                "J2_position_rmse": (2, 3, "pos_rmse_m", None)}
        if med:
            spec.update({"J3": (4, 2, "abs_far", "med"), "J3_recorded_stoppers": (4, 2, "abs_far", "stop"), "J3_recorded_walkthroughs": (4, 2, "abs_far", "walk")})
        for cw in log["included"]:
            spec[f"J1 {cw}"] = (0, 1, "abs_in", "cw:" + cw); spec[f"J2 {cw}"] = (2, 3, "abs_far", "cw:" + cw)
        Es[part] = {}
        for nm, (ia, ib, c, m) in spec.items():
            Jn = V[ARMS[ia]].merge(V[ARMS[ib]], on=KEY, how="outer", suffixes=("_a", "_b"), indicator=True)
            if m == "ns":
                Jn = Jn[~Jn.side_entry_a.fillna(False).astype(bool)]
            elif m and m.startswith("cw:"):
                Jn = Jn[Jn.crosswalk_a == m[3:]]
            elif m in ("med", "stop", "walk"):
                Jn = Jn[Jn.crosswalk_a.isin(med)]
                if m != "med":
                    s = Jn.obs_two_stage_a.fillna(False).astype(bool); Jn = Jn[s if m == "stop" else ~s]
            both = Jn._merge == "both"; r = AU.boot_mean(Jn[both], f"{c}_a", f"{c}_b"); o = res[part].get(nm)
            same = o is not None and all(abs(r[k] - o[k]) < 1e-9 or (np.isnan(r[k]) and np.isnan(o[k])) for k in ("est", "lo", "hi")) and r["crossings"] == o["crossings"] and int((~both).sum()) == 0
            r["reproduces_report"] = bool(same); ok_est &= same; Es[part][nm] = r
    kok = all(v["duplicates"] == v["missing"] == v["unexpected"] == 0 for v in K.values())
    pok = P["jobs_match_calendar"] and P["win_hours_match_calendar"] and P["event_hours_match_run"] and all(v is True or v == 0 for k, v in P.items() if k.startswith(tuple(log["included"])))
    sok = Sg["conflicting_times"] == Sg["empty_histories"] == Sg["state_vs_columns_mismatch"] == Sg["eligible_window_overlaps_unknown"] == 0
    clean = pok and kok and sok and ok_est
    od = os.path.join(run, "audit"); os.makedirs(od, exist_ok=True)
    md = ["# Argonne run audit", "", f"**Verdict: {'CLEAN' if clean else 'NOT CLEAN'}** (population {pok}, keys {kok}, signal {sok}, estimates reproduced {ok_est})", "",
          "## Population", ""] + [f"- {k}: {v}" for k, v in P.items()] + ["", "## Keys", ""] + [f"- {k}: {v}" for k, v in K.items()] + \
         ["", "## Signal inputs", ""] + [f"- {k}: {v}" for k, v in Sg.items()] + ["", "## Estimates", ""] + \
         [f"- {p} / {k}: {v['est']:+.6f} [{v['lo']:+.6f}, {v['hi']:+.6f}], {v['crossings']} crossings, reproduces {v['reproduces_report']}" for p, e in Es.items() for k, v in e.items()]
    open(os.path.join(od, "audit.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    json.dump({"clean": clean, "population": P, "keys": K, "signal": Sg, "estimates": Es}, open(os.path.join(od, "audit.json"), "w"), indent=1, default=str)
    print("\n".join(md[:3])); sys.exit(0 if clean else 2)


if __name__ == "__main__":
    main()
