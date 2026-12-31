"""Verification of the Phase 7 January reader on DEVELOPMENT and synthetic data (no January pedestrian is read).

  py -3.12 pedmodel/test_january_reader.py <scratch dir>

1. File list: January list = all converted files, refuses a non-January name; jobs_from(dev files) == the frozen
   ped_crossings_archive.jobs() for both development months.
2. Frozen workers through the January initializers, pointed at development files and a scratch cache: the replay
   context and the Phase 2 rows of two development hours equal the existing development caches.
3. Event hours: event_hours() on the development Phase 2 rows gives the development flags.
4. Eligibility, synthetic interval [1000, 1200): before / touching / spanning / starting just after recovery / clear.
5. Outage test on a real development hour (2025-11-12 12 h): the hour's files copied with green/yellow/red blanked over
   a synthetic 10-min outage (as the January archive is), context rebuilt by the frozen worker, every north episode
   replayed (L_frozen and Z_published from the approach, L_frozen from the entry; seed 0) with the real and the blanked
   context. Required: every eligible episode gives identical rows; the ineligible ones are listed with what differs,
   including episodes that start after the outage ends but whose last end of P green lies inside it.
"""
import json
import os
import pickle
import shutil
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import january_reader as JR  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402

FROZEN = json.load(open(os.path.join(HERE, "output", "frozen_model_2026-11-24_14-33", "frozen_model.json")))
OK = []


def check(name, cond, detail=""):
    OK.append(bool(cond)); print(("PASS " if cond else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)


def same_ctx(a, b):
    if [e["episode_id"] for e in a["episodes"]] != [e["episode_id"] for e in b["episodes"]]:
        return False
    for x, y in zip(a["episodes"], b["episodes"]):
        if x["signal"] != y["signal"] or not np.array_equal(x["subject"], y["subject"]) or len(x["vehs"]) != len(y["vehs"]):
            return False
        if any(not np.array_equal(u["a"], v["a"]) for u, v in zip(x["vehs"], y["vehs"])) or len(x["peds"]) != len(y["peds"]):
            return False
        if any(not np.array_equal(u, v) for u, v in zip(x["peds"], y["peds"])):          # neighbour trajectories (review 2026-11-24)
            return False
        if any(u[k] != v[k] for u, v in zip(x["vehs"], y["vehs"]) for k in ("id", "cls", "l", "w")):
            return False
        if any(x[k] != y[k] for k in ("direction", "t_in", "t_out", "t_ref")):
            return False
    return True


def main():
    scratch = sys.argv[1]; os.makedirs(scratch, exist_ok=True)
    # 1
    jf = JR.jan_files(); check("January list: all converted files", len(jf) == len(os.listdir(JR.JAN)), f"{len(jf)} files")
    bad = os.path.join(scratch, "badlist"); os.makedirs(bad, exist_ok=True)
    open(os.path.join(bad, "2026-02-01 00-00 - SENSOR_A_ID.csv"), "w").write("x\n")
    try:
        JR.jan_files(bad); check("January list refuses a Feb 1 file", False)
    except ValueError:
        check("January list refuses a Feb 1 file", True)
    dev = A.dev_files(); check("jobs_from(dev files) == frozen jobs()", JR.jobs_from(dev) == PCA.jobs(list(A.DEV_MONTHS)))
    try:
        A.dev_files("2026-01"); check("development list still refuses January", False)
    except ValueError:
        check("development list still refuses January", True)
    # 2
    J = {j[0]: j for j in PCA.jobs(list(A.DEV_MONTHS))}
    for hour in ("2025-11-12_12", "2025-12-03_08"):
        JR.init_ctx(R.code_key(), os.path.join(scratch, "ctx")); R.context_hour(J[hour])
        a = pickle.load(open(os.path.join(scratch, "ctx", hour + ".pkl"), "rb"))
        b = pickle.load(open(os.path.join(HERE, "_cache_archive", "ctx", hour + ".pkl"), "rb"))
        check(f"context {hour} equals the development cache", a["key"] == b["key"] and same_ctx(a, b), f"{len(a['episodes'])} north episodes")
        JR.init_win(PCA.code_key(), os.path.join(scratch, "win")); r = PCA.run_hour(J[hour])
        w = json.load(open(os.path.join(HERE, "_cache_archive", "win", hour + ".json")))
        strip = lambda rows: [{k: v for k, v in x.items() if k not in ("seconds",)} for x in rows]  # noqa: E731
        check(f"Phase 2 rows {hour} equal the development cache", json.loads(json.dumps(strip(r["rows"]), default=str)) == strip(w["rows"]),
              f"{len(r['rows'])} rows")
    # 3
    rows = pd.read_csv(os.path.join(HERE, "output", "archive_202511_202512_2026-11-21_18-00", "crossings.csv"),
                       usecols=["status", "day_local", "hour_local"]).to_dict("records")
    flags, _ = JR.event_hours(rows)
    want = {("2025-11-01", h) for h in range(11, 16)} | {("2025-11-07", 22), ("2025-11-22", 14), ("2025-11-04", 21), ("2025-11-14", 21),
                                                         ("2025-11-16", 20), ("2025-12-19", 8)}
    check("event_hours() reproduces the development flags", flags == want, str(sorted(flags)))
    # 4
    U = np.array([[1000.0, 1200.0]]); pre, post = R.PRE_S + R.SIG_PRE, R.POST_S
    cases = [("window ends before the interval", 700 + pre, 900 - post, True),
             ("window ends exactly at its start (start is unknown)", 800 + pre, 1000 - post, False),
             ("window spans the interval", 950 + pre, 1300 - post, False),
             ("entry 10 s after recovery (look-back reaches into the outage)", 1210, 1240, False),
             ("entry 154 s after recovery", 1354, 1380, False),
             ("window starts exactly at recovery", 1200 + pre, 1230 + pre, True),
             ("window starts after recovery", 1300 + pre, 1330 + pre, True)]
    for nm, ti, to, want_ok in cases:
        check(f"eligibility: {nm}", JR.eligible(U, ti, to) == want_ok)
    # 5
    outage_test(scratch, J["2025-11-12_12"])
    print(f"\n{sum(OK)} of {len(OK)} checks passed"); sys.exit(0 if all(OK) else 1)


def outage_test(scratch, job):
    name, files, core = job
    eps = pickle.load(open(os.path.join(HERE, "_cache_archive", "ctx", name + ".pkl"), "rb"))["episodes"]
    h0 = A.file_start_local(core[0]).replace(tzinfo=R.TZ).timestamp()
    print("  scenario A: a 10-min outage at hh:25-hh:35")
    run_outage(scratch, job, eps, h0 + 1500.0, h0 + 2100.0, "A", None)
    # scenario B (the recovery case): an episode entering 45-100 s after an end of P green; the outage ends 5 s after
    # that end, so the approach starts after recovery while the transition itself is inside the outage
    Rr = FROZEN["R_red_median_s"]
    for e in eps:
        sw = R.SigWin(e["signal"], Rr); p = sw.p_end[sw.p_end < e["t_in"]]
        if len(p) and 45.0 <= e["t_in"] - p[-1] <= 100.0 and h0 + 400 < p[-1] < h0 + 3300:
            print(f"  scenario B: outage ends 5 s after the end of P green {e['t_in'] - p[-1]:.1f} s before the entry of {e['episode_id']}")
            run_outage(scratch, job, eps, float(p[-1]) - 300.0, float(p[-1]) + 5.0, "B", e["episode_id"]); return
    check("scenario B: a suitable episode exists", False)


def run_outage(scratch, job, eps, o0, o1, tag, target):
    name, files, core = job
    U = np.array([[o0, o1]])
    blank_dir = os.path.join(scratch, "blanked_" + tag); os.makedirs(blank_dir, exist_ok=True)
    new_files = []
    for f in files:
        d = pd.read_csv(f, dtype=str, keep_default_na=False)
        t = A.epoch(d["time"]); m = (t >= o0) & (t < o1)
        d.loc[m, ["green", "yellow", "red"]] = ""
        p = os.path.join(blank_dir, os.path.basename(f)); d.to_csv(p, index=False); new_files.append(p)
    job2 = (name, new_files, [os.path.join(blank_dir, os.path.basename(f)) for f in core])
    JR.init_ctx(R.code_key(), os.path.join(scratch, "ctx_blank_" + tag)); R.context_hour(job2)
    blk = {e["episode_id"]: e for e in pickle.load(open(os.path.join(scratch, "ctx_blank_" + tag, name + ".pkl"), "rb"))["episodes"]}
    check(f"scenario {tag}: same north episodes with the blanked signal", set(blk) == {e["episode_id"] for e in eps}, f"{len(eps)} episodes")
    arms = {k: Z.Params(**FROZEN["arms"][k]) for k in ("L_frozen", "Z_published")}
    Rr = FROZEN["R_red_median_s"]; cols = None; n_el = n_same_el = 0; inel = []
    for e in eps:
        b = blk[e["episode_id"]]; el = JR.eligible(U, e["t_in"], e["t_out"])
        diff = []
        for arm, start, seed in [(a_, s_, k_) for a_, s_ in (("L_frozen", "approach"), ("Z_published", "approach"), ("L_frozen", "entry")) for k_ in range(3)]:
            ra = R.simulate(e, arms[arm], seed, Rr, start, None, "entry"); rb = R.simulate(b, arms[arm], seed, Rr, start, None, "entry")
            if (ra is None) != (rb is None):
                diff.append(f"{arm}/{start}/seed {seed}: run vs none"); continue
            if ra is None:
                continue
            def eq(u, v):
                return u == v or (isinstance(u, float) and isinstance(v, float) and np.isnan(u) and np.isnan(v))
            dk = [k for k in sorted(set(ra) | set(rb)) if k not in ra or k not in rb or not eq(ra[k], rb[k])]
            if dk:
                diff.append(f"{arm}/{start}/seed {seed}: " + ", ".join(dk[:3]) + ("..." if len(dk) > 3 else ""))
        if el:
            n_el += 1; n_same_el += not diff
        else:
            sw_a, sw_b = R.SigWin(e["signal"], Rr), R.SigWin(b["signal"], Rr)
            p_a = sw_a.p_end[sw_a.p_end < e["t_in"]]; last_p = float(p_a[-1]) if len(p_a) else np.nan
            after = e["t_in"] - 30 >= o1
            inel.append((e["episode_id"] == target, round(e["t_in"] - o0), round(e["t_out"] - o0), after, o0 <= last_p < o1 if np.isfinite(last_p) else False,
                         sw_a.at(e["t_in"])[1], sw_b.at(e["t_in"])[1], f"{len(diff)} of 9 runs differ" + (f" ({diff[0]})" if diff else ""),
                         sw_a.stage(e["t_in"]), sw_b.stage(e["t_in"])))
    check(f"scenario {tag}: every eligible episode replays identically", n_el > 0 and n_same_el == n_el, f"{n_same_el} of {n_el}")
    print(f"  ineligible episodes (times relative to the outage start; outage = 0..{o1 - o0:.0f} s):")
    print("  target | t_in | t_out | approach starts after recovery | last P-green end inside the outage | t_red at entry real / blanked | stage at entry real / blanked | replay (3 arms x 3 seeds)")
    for r in inel:
        print(f"  {r[0]} | {r[1]:5d} | {r[2]:5d} | {r[3]} | {r[4]} | {r[5]:.1f} / {r[6]:.1f} | {r[8]} / {r[9]} | {r[7]}")
    if target:
        hz = [r for r in inel if r[0]]
        wrong = bool(hz) and (not (hz[0][5] == hz[0][6] or (np.isnan(hz[0][5]) and np.isnan(hz[0][6]))) or hz[0][8] != hz[0][9])
        check("scenario B: the recovery-case episode is excluded; it starts after recovery, its last P-green end lies inside "
              "the outage, and the replay would get a wrong red time or stage", len(hz) == 1 and hz[0][3] and hz[0][4] and wrong,
              f"{hz[0][7]}" if hz else "not excluded")
    shutil.rmtree(blank_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
