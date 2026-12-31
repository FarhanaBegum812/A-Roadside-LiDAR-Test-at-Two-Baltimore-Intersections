"""Post-hoc round 9 (31 Dec 2026): data-quality counts for the paper's data-quality table. Descriptive only.

  py -3.12 tools/pedmodel/paper_posthoc9_dataquality.py

Read-only on the caches; no frozen file, test result or matching rule is touched. Three outputs:

1. Sampling interval, per dataset (development Nov-Dec 2025; January 2026; second site 8-30 Nov 2025):
   pedestrian positions between t_in and t_out of each crossing in the population below, steps between
   consecutive positions, shares at 0.1 s and 0.2 s (+-0.02 s), longer than 0.22 s, and anything else.
2. Fragment joins, same populations: crossings built from two or more sensor-id fragments, and the largest count.
   January and the second site: number of '+'-joined sensor ids in episode_id (the join of ped_crossings.join_peds).
   Development: the 'fragments' field of the track cache (checked against episode_id).
3. Median red at the second site, phases 4+8, test days 8-30 Nov 2025: same signal rule and red_lengths() as
   argonne_setup.py (pooled must reproduce 80.7 s, n 16,183), split by the local weekday of the start of red.

Populations: development = every complete crossing of the track cache (20,225); January = eligible crossings
outside flagged hours (762, phase7 eligibility.csv); second site = eligible crossings, all four crosswalks
(5,383; no hours were flagged).
"""
import glob
import json
import os
import pickle
import sys
from multiprocessing import Pool
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
OUT = os.path.join(HERE, "output", "posthoc9_dataquality_2026-12-31")
JAN = os.path.join(HERE, "output", "phase7_january_2026-11-24_22-04")
ARG = os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27")
TOL = 0.02
NY = ZoneInfo("America/New_York")


def steps(t, t_in, t_out):
    t = np.asarray(t, float); t = t[(t >= t_in) & (t <= t_out)]
    return np.diff(t)


def n_frag(eid):
    return eid.split("|")[2].count("+") + 1


def summarise(name, dts, frags):
    d = np.concatenate(dts) if dts else np.array([])
    a = np.abs(d - 0.1) <= TOL; b = np.abs(d - 0.2) <= TOL; c = d > 0.2 + TOL; o = ~(a | b | c)
    f = np.array(frags)
    return {"dataset": name, "crossings": int(len(f)), "steps": int(len(d)),
            "share_0.1s": round(float(a.mean()), 4), "share_0.2s": round(float(b.mean()), 4),
            "share_gt_0.2s": round(float(c.mean()), 4), "share_other": round(float(o.mean()), 4),
            "steps_le_0s": int((d <= 0).sum()), "max_step_s": round(float(d.max()), 2),
            "crossings_2plus_fragments": int((f >= 2).sum()), "max_fragments": int(f.max())}


def development():
    dts, frags, bad = [], [], 0
    for p in sorted(glob.glob(os.path.join(HERE, "_cache_archive", "trk", "*.pkl"))):
        for c in pickle.load(open(p, "rb")).get("cross") or []:
            dts.append(steps(c["traj"][:, 0], c["t_in"], c["t_out"])); frags.append(int(c["fragments"]))
            bad += int(c["fragments"]) != n_frag(c["episode_id"])
    r = summarise("development Nov-Dec 2025", dts, frags); r["fragment_field_vs_id_mismatch"] = bad
    return r


def from_ctx(name, elig, ctx_glob):
    keep = set(elig.episode_id); dts, frags, seen = [], [], set()
    for p in sorted(glob.glob(ctx_glob)):
        for e in pickle.load(open(p, "rb"))["episodes"]:
            if e["episode_id"] in keep and e["episode_id"] not in seen:
                seen.add(e["episode_id"]); dts.append(steps(e["subject"][:, 0], e["t_in"], e["t_out"]))
                frags.append(n_frag(e["episode_id"]))
    r = summarise(name, dts, frags); r["population"] = len(keep); r["missing_from_cache"] = len(keep - seen)
    return r


def january():
    E = pd.read_csv(os.path.join(JAN, "eligibility.csv"))
    E = E[(E.eligible.astype(str) == "True") & (E.event_hour.astype(str) == "False")]
    return from_ctx("January 2026 (main population)", E, os.path.join(HERE, "_jan2026", "_cache", "ctx", "*.pkl"))


def second_site():
    E = pd.concat([pd.read_csv(os.path.join(ARG, c, "eligibility.csv")) for c in ("roadA_pos", "roadA_neg", "roadB_pos", "roadB_neg")])
    E = E[E.eligible.astype(str) == "True"]
    return from_ctx("second site 8-30 Nov 2025", E, os.path.join(HERE, "_argonne", "_cache", "ctx", "*", "*.pkl"))


def red_split():
    import argonne_reader as AR
    import argonne_setup as AS
    with Pool(8) as pool:
        S = pd.concat(pool.map(AS.sig_points, AR.files("test"), chunksize=8), ignore_index=True)
    U, S, G = AS.signal_rule(S)
    t = S.t.to_numpy(); pair = AS.PAIRS["4-8"]
    pooled = AS.red_lengths(t, G, pair)
    # same arithmetic as red_lengths(), keeping the start time of each red
    on = np.array([pair <= g for g in G]); st = t[1:][~on[:-1] & on[1:]]; en = t[1:][on[:-1] & ~on[1:]]
    j = np.searchsorted(st, en); ok = j < len(st); d = st[j[ok]] - en[ok]; t0 = en[ok]; m = d < 300; d, t0 = d[m], t0[m]
    wk = np.array([pd.Timestamp(x, unit="s", tz="UTC").tz_convert(NY).dayofweek >= 5 for x in t0])
    row = lambda x: {"median_red_s": round(float(np.median(x)), 1), "cycles": int(len(x))}  # noqa: E731
    return {"rule": "argonne_setup.signal_rule + red_lengths, pair 4-8, test days 8-30 Nov 2025; day = local date of start of red",
            "pooled_from_red_lengths": {"median_red_s": round(pooled[0], 1), "cycles": pooled[1]},
            "pooled": row(d), "weekday": row(d[~wk]), "weekend": row(d[wk]),
            "previously_reported": {"weekday": 86.5, "weekend": 80.5, "pooled": 80.7}}


def main():
    os.makedirs(OUT, exist_ok=True)
    res = {"sampling_and_fragments": [development(), january(), second_site()], "median_red_second_site": red_split()}
    json.dump(res, open(os.path.join(OUT, "results.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
