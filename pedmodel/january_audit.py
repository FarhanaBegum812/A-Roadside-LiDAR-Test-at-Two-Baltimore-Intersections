"""Post-run audit of the January J1-J3 run (PROTOCOL "Post-run audit", written before any report existed).
No new simulation, no refit; the run output is read, never changed. Results go to <run>/audit/.

  py -3.12 pedmodel/january_audit.py [--run output/phase7_january_<time>]
  py -3.12 pedmodel/january_audit.py --selftest <scratch dir>     development dry run + synthetic faults (no January pedestrian)

1 population, 2 keys, 3 signal inputs, 4 diagnostics (impact unmeasured), 5 estimates. Verdict: CLEAN, or the
failing checks and the claims held. Independent of january_run.py (nothing is imported from it).
"""
import argparse
import glob
import json
import os
import pickle
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import january_reader as JR  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as R  # noqa: E402
import zeng2017 as Z  # noqa: E402

TZ = "America/New_York"; KEY = ["episode_id", "seed"]; SEEDS = (0, 1, 2)
P_PH, X_PH = {"4", "8"}, {"2", "6"}
ARMS = [("L_frozen", "approach"), ("Z_published", "approach"), ("L_frozen", "entry"), ("Z_published", "entry"), ("L_plus_C4_A3", "entry")]
GAP26 = (pd.Timestamp("2026-01-26 03:50", tz=TZ).timestamp(), pd.Timestamp("2026-01-26 03:55", tz=TZ).timestamp())
T_FEB = pd.Timestamp("2026-02-01 00:00", tz=TZ).timestamp()
TOL = 1.0


def S(x):
    return frozenset(p for p in str(x).split("-") if p and p != "none")


# ------------------------------------------------------------------ 1 population
def calendar(first, last):
    """hour names built from the clock, independent of the files present"""
    return {h.strftime("%Y-%m-%d_%H") for h in pd.date_range(f"{first} 00:00", f"{last} 23:00", freq="h")}


def population(jobs, ctx_dir, win_dir, run, U, cal):
    out = {}; names = {j[0] for j in jobs}
    out["calendar_hours"] = len(cal); out["jobs_match_calendar"] = names == cal; names = cal
    cf = {os.path.basename(f)[:-4]: f for f in glob.glob(os.path.join(ctx_dir, "*.pkl"))}
    wf = {os.path.basename(f)[:-5]: f for f in glob.glob(os.path.join(win_dir, "*.json"))}
    out["ctx_hours_match_calendar"] = set(cf) == names; out["win_hours_match_calendar"] = set(wf) == names
    out["ctx_extra"] = sorted(set(cf) - names)[:10]; out["ctx_missing"] = sorted(names - set(cf))[:10]
    out["win_extra"] = sorted(set(wf) - names)[:10]; out["win_missing"] = sorted(names - set(wf))[:10]
    ck, wk = R.code_key(), PCA.code_key()
    eps, rows, bad_key, hour_diff, unmatched = [], [], [], [], 0
    for h in sorted(names & set(cf) & set(wf)):
        c = pickle.load(open(cf[h], "rb")); w = json.load(open(wf[h]))
        if c.get("key") != ck or w.get("key") != wk:
            bad_key.append(h)
        e_h = c["episodes"]; eps += [(h, e) for e in e_h]; rows += w["rows"]
        p2 = sorted((round(r["t_in"], 3), r["direction"]) for r in w["rows"] if r["status"] == "complete" and r["crosswalk"] == "north")
        cx = sorted((round(e["t_in"], 3), e["direction"]) for e in e_h)
        if p2 != cx:
            hour_diff.append(h); unmatched += len(set(p2) ^ set(cx)) + abs(len(p2) - len(cx))
    out["bad_keys"] = bad_key; out["hours_phase2_vs_context_differ"] = hour_diff[:20]; out["n_hours_differ"] = len(hour_diff)
    out["unmatched_crossings"] = unmatched; out["north_episodes"] = len(eps)
    ids = [e["episode_id"] for _, e in eps]; out["duplicate_episode_ids"] = len(ids) - len(set(ids))
    # eligibility, independently: closed window [a, b] against [start, end)
    el = {}
    for _, e in eps:
        a, b = e["t_in"] - R.PRE_S - R.SIG_PRE, e["t_out"] + R.POST_S
        el[e["episode_id"]] = not bool(((U[:, 0] <= b) & (U[:, 1] > a)).any()) if len(U) else True
    E = pd.read_csv(os.path.join(run, "eligibility.csv"))
    out["eligibility_rows_match"] = set(E.episode_id) == set(el)
    out["eligibility_differs"] = int(sum(el.get(i, None) != bool(v) for i, v in zip(E.episode_id, E.eligible)))
    # event hours, independently
    d = pd.DataFrame([r for r in rows if r["status"] == "complete"])
    flags = set()
    if len(d):
        n = d.groupby(["day_local", "hour_local"]).size().rename("n").reset_index()
        n["wd"] = pd.to_datetime(n.day_local).dt.dayofweek
        med = n.groupby(["wd", "hour_local"]).n.transform("median")
        flags = {(a, int(b)) for a, b, f in zip(n.day_local, n.hour_local, (n.n > 3 * med) & (n.n >= 30)) if f}
    log = json.load(open(os.path.join(run, "run_log.json")))
    out["event_hours"] = sorted(flags); out["event_hours_match_run"] = sorted(map(list, flags)) == sorted(map(list, log["event_hours"]))
    out["ok"] = (out["jobs_match_calendar"] and out["ctx_hours_match_calendar"] and out["win_hours_match_calendar"] and not bad_key and not hour_diff and
                 out["duplicate_episode_ids"] == 0 and out["eligibility_rows_match"] and out["eligibility_differs"] == 0 and out["event_hours_match_run"])
    return out, eps, el, flags


# ------------------------------------------------------------------ 2 keys
def runnable(e):
    """(has both recorded curb crossings, side entry) by simulate()'s own preamble"""
    cw = Z.Crosswalk.from_json(R.CWS[R.SIDE], e["direction"]); Sb = e["subject"]; t, x, y = Sb[:, 0], Sb[:, 1], Sb[:, 2]
    obs = R.summarize_path(t, x, y, np.hypot(Sb[:, 3], Sb[:, 4]), cw)
    if not (np.isfinite(obs["t_in"]) and np.isfinite(obs["t_out"])):
        return False, None
    prog = ((np.c_[x, y] - cw.p0) @ cw.d - cw.near) * cw.sign
    k_in = int(np.searchsorted(t, obs["t_in"])); past = np.where(prog[:k_in] > 0)[0]
    p_in = (float(np.interp(obs["t_in"], t, x)), float(np.interp(obs["t_in"], t, y)))
    return True, bool(len(past)) or abs(cw.sl(p_in)[1]) > cw.half + 3.0


def keys(eps, el, run, flags):
    out = {"per_crossing": {}}; exp = {"approach": set(), "entry": set()}; cls = {}
    for _, e in eps:
        if not el[e["episode_id"]]:
            continue
        ok, side = runnable(e); i = e["episode_id"]
        cls[i] = "no recorded curb crossing" if not ok else ("side entry" if side else "runnable")
        if ok:
            exp["approach"] |= {(i, s) for s in SEEDS}
            if not side:
                exp["entry"] |= {(i, s) for s in SEEDS}
    c = pd.Series(cls).value_counts().to_dict(); out["eligible_crossings_by_class"] = c
    W, ok_all = {}, True
    for arm, st in ARMS:
        D = pd.read_csv(os.path.join(run, f"runs_{arm}_{st}.csv")); k = list(zip(D.episode_id, D.seed))
        dup = len(k) - len(set(k)); ks = set(k)
        r = {"rows": len(D), "expected": len(exp[st]), "duplicates": dup, "missing_rows": len(exp[st] - ks), "unexpected_rows": len(ks - exp[st])}
        if st == "approach":
            r["simulated_failure_no_curb_entry"] = int(D.sim_t_in.isna().sum())
        else:
            r["simulated_failure_no_far_lane_entry"] = int(D.sim_t_far.isna().sum()); r["simulated_failure_no_far_curb"] = int(D.sim_cross_s.isna().sum())
        out[f"{arm}/{st}"] = r; ok_all &= dup == 0 and r["missing_rows"] == 0 and r["unexpected_rows"] == 0
        lt = pd.to_datetime(D.episode_id.str[:13], format="%Y-%m-%d_%H")
        D["event_hour"] = [(a.strftime("%Y-%m-%d"), a.hour) in flags for a in lt]   # episode id hour = the entry hour
        W[(arm, st)] = D
    for a_, b_ in ((ARMS[0], ARMS[1]), (ARMS[2], ARMS[3]), (ARMS[4], ARMS[2])):
        same = set(zip(W[a_].episode_id, W[a_].seed)) == set(zip(W[b_].episode_id, W[b_].seed))
        out[f"pair {a_[0]}/{a_[1]} vs {b_[0]}/{b_[1]}: same keys"] = same; ok_all &= same
    out["ok"] = bool(ok_all)
    return out, W



# ------------------------------------------------------------------ 3 signal inputs
TYPES = ("p_end", "p_start", "x_end", "x_start")       # what SigWin uses: P green on/off, X green on/off


def controller(E):
    """controller state after all events at each event time; (green, yellow) change times and the replay's transitions"""
    E = E.sort_values("t"); cur = {}; tt, gs, ys = [], [], []
    for t, g in E.groupby("t", sort=True):
        for ph, st in zip(g.phase, g.state):
            cur[int(ph)] = int(st)
        tt.append(float(t)); gs.append(frozenset(str(k) for k, v in cur.items() if v == 1)); ys.append(frozenset(str(k) for k, v in cur.items() if v == 2))
    tt = np.array(tt); pa = np.array([P_PH <= g for g in gs]); xa = np.array([bool(g & X_PH) for g in gs])
    ch = np.r_[True, np.array([(gs[i], ys[i]) != (gs[i - 1], ys[i - 1]) for i in range(1, len(gs))], bool)]
    tr = {"p_end": tt[1:][pa[:-1] & ~pa[1:]], "p_start": tt[1:][~pa[:-1] & pa[1:]], "x_end": tt[1:][xa[:-1] & ~xa[1:]], "x_start": tt[1:][~xa[:-1] & xa[1:]]}
    return {"tr": tr, "changes": tt[ch]}


def stored_transitions(sig):
    t = np.array([s[0] for s in sig]); g = [S(s[1]) for s in sig]
    pa = np.array([P_PH <= x for x in g]); xa = np.array([bool(x & X_PH) for x in g])
    if len(t) < 2:
        return {k: np.zeros(0) for k in TYPES}
    return {"p_end": t[1:][pa[:-1] & ~pa[1:]], "p_start": t[1:][~pa[:-1] & pa[1:]], "x_end": t[1:][xa[:-1] & ~xa[1:]], "x_start": t[1:][~xa[:-1] & xa[1:]]}


def compare_window(sig, ctl, a, w1):
    """the stored history against the controller over the registered window [a, w1] (a = t_in - 155 s, w1 = t_out + 90 s).
    The frozen context stores every frame-level change in [a, w1]; its first entry has no predecessor, so a transition
    exactly at the first entry is not usable by the frozen reader (as in development) and is counted, not flagged."""
    r = {"empty": not sig, "late_start": False, "missing": 0, "spurious": 0, "at_first_entry": 0, "dmax": 0.0}
    if not sig:
        return r
    f = sig[0][0]; ch = ctl["changes"]; c1 = ch[(ch >= a) & (ch <= w1)]
    r["late_start"] = bool(len(c1) and f > c1[0] + TOL)               # history begins later than the controller's first change
    st = stored_transitions(sig)
    for k in TYPES:
        c = ctl["tr"][k]; c = c[(c >= a) & (c <= w1 - TOL)]; s = st[k]
        for x in c:
            d = s[(s >= x - 0.006) & (s <= x + TOL)]
            if len(d):
                r["dmax"] = max(r["dmax"], float(d[0] - x))
            elif f - TOL <= x <= f + 0.006:
                r["at_first_entry"] += 1
            else:
                r["missing"] += 1
        for x in s:
            if not ((ctl["tr"][k] >= x - TOL) & (ctl["tr"][k] <= x + 0.006)).any():
                r["spurious"] += 1
    return r


def frame_times(t):
    """exact frame times near a stored (rounded) time t, from the archive file that holds it (time column only)"""
    lt = pd.Timestamp(t, unit="s", tz="UTC").tz_convert(TZ).floor("5min")
    f = os.path.join(JR.JAN, lt.strftime("%Y-%m-%d %H-%M") + " - SENSOR_A_ID.csv")
    if not os.path.exists(f):
        return np.zeros(0)
    ft = np.unique(A.epoch(pd.read_csv(f, usecols=["time"]).time))
    return ft[np.abs(np.round(ft, 2) - t) < 0.0051]


def controller_states(E, times):
    """controller (green, yellow) at each time, keyed by time (columns_at sorts its input, so match by value)"""
    import january_finalize as F
    tu = np.unique(np.asarray(times, float)); C = F.columns_at(E, tu + 0.006)
    assert np.allclose(C.t.to_numpy(), tu + 0.006)
    return {t: (S(g), S(y)) for t, g, y in zip(tu, C.green, C.yellow)}


def signal(eps, el, E, ctl):
    import january_finalize as F
    out = {}; aff = {"conflict": set(), "state": set(), "empty": set(), "late_start": set(), "missing": set(), "spurious": set()}
    by_t = {}
    for _, e in eps:
        if not el[e["episode_id"]]:
            continue
        if not e["signal"]:
            aff["empty"].add(e["episode_id"])
        for s in e["signal"]:                               # every stored entry, before any deduplication
            by_t.setdefault(s[0], {}).setdefault((S(s[1]), S(s[2])), set()).add(e["episode_id"])
    out["stored_entries"] = int(sum(len(v) for d in by_t.values() for v in d.values())); out["distinct_times"] = len(by_t)
    conf = [t for t, d in by_t.items() if len(d) > 1]
    for t in conf:
        for ids in by_t[t].values():
            aff["conflict"] |= ids
    out["conflicting_times"] = len(conf); out["empty_histories"] = len(aff["empty"])
    if E is None:
        out["controller"] = "not available (development data): conflicts and empty histories only"
    else:
        cs = controller_states(E, list(by_t)); mm = unresolved = 0
        for t, d in by_t.items():
            for stt, ids in d.items():
                if stt == cs[t]:
                    continue
                mm += 1; ok = False
                for x in frame_times(t):
                    c = F.columns_at(E, np.array([x])); ok |= stt == (S(c.green.iloc[0]), S(c.yellow.iloc[0]))
                if not ok:
                    unresolved += 1; aff["state"] |= ids
        out["state_mismatch_at_offset"] = mm; out["state_mismatch_unresolved_at_frame_time"] = unresolved
        tot = {"missing": 0, "spurious": 0, "at_first_entry": 0}; dm = []
        for _, e in eps:
            i = e["episode_id"]
            if not el[i] or not e["signal"]:
                continue
            r = compare_window(e["signal"], ctl, e["t_in"] - R.PRE_S - R.SIG_PRE, e["t_out"] + R.POST_S)
            for k in tot:
                tot[k] += r[k]
            dm.append(r["dmax"])
            for k in ("late_start", "missing", "spurious"):
                if r[k]:
                    aff[k].add(i)
        out["missing_transitions"] = tot["missing"]; out["spurious_transitions"] = tot["spurious"]
        out["histories_starting_late"] = len(aff["late_start"])
        out["transitions_at_first_entry (frozen reader, as in development; counted, not flagged)"] = tot["at_first_entry"]
        out["transition_delay_max_s"] = float(max(dm)) if dm else 0.0
    out["affected_crossings_by_check"] = {k: len(v) for k, v in aff.items()}
    union = set().union(*aff.values()); out["affected_crossings_union"] = len(union)
    out["ok"] = not union
    return out, union


# ------------------------------------------------------------------ 4 diagnostics
def diagnostics(eps, el):
    n_feb = n_sig26 = n_mov26 = n_vgap = 0; vmax = 0.0
    for _, e in eps:
        if not el[e["episode_id"]]:
            continue
        a, b = e["t_in"] - R.PRE_S - R.SIG_PRE, e["t_out"] + R.POST_S
        n_feb += b > T_FEB; n_sig26 += a < GAP26[1] and b >= GAP26[0]
        n_mov26 += (e["t_in"] - 30.0) < GAP26[1] and (e["t_out"] + R.POST_S - 1) >= GAP26[0]
        g = max([float(np.max(np.diff(v["a"][:, 0]))) for v in e["vehs"] if len(v["a"]) > 1] or [0.0])
        n_vgap += g > 0.5; vmax = max(vmax, g)
    return {"eligible_windows_past_feb1": int(n_feb), "jan26_gap_signal_history_window": int(n_sig26), "jan26_gap_movement_span": int(n_mov26),
            "crossings_with_vehicle_sample_gap_over_0.5s": int(n_vgap), "longest_vehicle_sample_gap_s": round(vmax, 1)}


# ------------------------------------------------------------------ 5 estimates
def boot_mean(J, ca, cb, B=2000, seed=2026):
    d = (J[ca] - J[cb]).to_numpy(float); e = J.episode_id.to_numpy(); v = ~np.isnan(d)
    d, e = d[v], e[v]
    if not len(d):
        return dict(est=np.nan, lo=np.nan, hi=np.nan, runs=0, crossings=0)
    u, inv = np.unique(e, return_inverse=True)                     # sorted crossing ids, as groupby
    sums = np.bincount(inv, weights=d); cnt = np.bincount(inv)
    rng = np.random.default_rng(seed); bs = np.empty(B)
    for b in range(B):
        i = rng.integers(0, len(u), len(u)); bs[b] = sums[i].sum() / cnt[i].sum()
    return dict(est=float(d.mean()), lo=float(np.quantile(bs, .025)), hi=float(np.quantile(bs, .975)), runs=int(v.sum()), crossings=int(len(u)))


SPEC = {"J1": (0, 1, "abs_in", None), "J1_side_entries_out": (0, 1, "abs_in", "no_side"), "J2": (2, 3, "abs_far", None),
        "J2_curb_to_curb": (2, 3, "abs_cross", None), "J2_position_rmse": (2, 3, "pos_rmse_m", None), "J3": (4, 2, "abs_far", None),
        "J3_recorded_stoppers": (4, 2, "abs_far", "stop"), "J3_recorded_walkthroughs": (4, 2, "abs_far", "walk")}


def _eq(x, y):
    return (x == y) or (isinstance(x, float) and isinstance(y, float) and np.isnan(x) and np.isnan(y))


def estimates(W, run, drop=frozenset(), affected=frozenset()):
    """every applicable comparison is required; a part is required when the runner's rule computes it (L_frozen entry
    runs exist in it); an empty group is reported as such. Returns (per-part results, reproduced?, table)."""
    res = json.load(open(os.path.join(run, "results.json"))); out = {}; ok = True; table = []
    for part, keep in (("main (event hours out)", False), ("event hours", True)):
        V = {k: v[(v.event_hour == keep) & ~v.episode_id.isin(drop)].copy() for k, v in W.items()}
        required = len(V[ARMS[2]]) > 0
        if not drop:
            if required != (part in res):
                ok = False; out[part] = {"error": f"required={required} but in results.json={part in res}"}; continue
            if not required:
                out[part] = {"empty": "no crossings in this group (runner reports 'no crossings')"}; continue
        elif not required:
            continue
        for D in V.values():
            D["abs_in"] = D.sim_t_in_err.abs(); D["abs_far"] = D.sim_t_far_err.abs(); D["abs_cross"] = D.cross_err.abs()
        out[part] = {}
        for nm, (ia, ib, col, m) in SPEC.items():
            J = V[ARMS[ia]].merge(V[ARMS[ib]], on=KEY, how="outer", suffixes=("_a", "_b"), indicator=True)
            if m == "no_side":
                J = J[~J.side_entry_a.fillna(False).astype(bool)]
            elif m in ("stop", "walk"):
                st = J.obs_two_stage_a.fillna(False).astype(bool); J = J[st if m == "stop" else ~st]
            both = J._merge == "both"; Jb = J[both]; na_a, na_b = Jb[f"{col}_a"].isna(), Jb[f"{col}_b"].isna()
            r = boot_mean(Jb, f"{col}_a", f"{col}_b")
            used = Jb.episode_id[(~na_a & ~na_b)]
            r.update({"pass": bool(r["hi"] < 0), "rows_one_arm_only": int((~both).sum()), "outcome_missing_first_arm_only": int((na_a & ~na_b).sum()),
                      "outcome_missing_second_arm_only": int((~na_a & na_b).sum()), "outcome_missing_both": int((na_a & na_b).sum()),
                      "affected_crossings_included": int(len(set(used) & set(affected)))})
            if not drop:
                o = res[part].get(nm)
                if o is None:
                    r["reproduces_report"] = False; ok = False
                else:
                    lo = r["outcome_missing_first_arm_only"] + r["outcome_missing_second_arm_only"] + r["outcome_missing_both"]
                    same = (_eq(round(r["est"], 9), round(o["est"], 9)) and _eq(round(r["lo"], 9), round(o["lo"], 9)) and _eq(round(r["hi"], 9), round(o["hi"], 9))
                            and r["runs"] == o["runs"] and r["crossings"] == o["crossings"] and r["pass"] == o["pass"] and lo == o["left_out"]
                            and r["rows_one_arm_only"] == 0)
                    r["reproduces_report"] = bool(same); ok &= same
            out[part][nm] = r; table.append((part, nm, r))
    return out, ok, table


# ------------------------------------------------------------------ report
def write(run, P, K, Sg, Dg, Es, ok_est, table, sens):
    od = os.path.join(run, "audit"); os.makedirs(od, exist_ok=True)
    est_state = "unverified (keys failed)" if Es is None else ("reproduced" if ok_est else "NOT reproduced")
    clean = P["ok"] and K["ok"] and Sg["ok"] and Es is not None and ok_est
    held = []
    if not P["ok"]:
        held.append("all J (population does not reconcile)")
    if not K["ok"]:
        held.append("all J (keys: estimates unverified)")
    elif not ok_est:
        held.append("all J (estimates not reproduced)")
    if not Sg["ok"]:
        held.append(f"every J including any of the {Sg['affected_crossings_union']} crossings with a signal discrepancy (sensitivity below)")
    md = ["# January run audit (PROTOCOL Post-run audit)", "", f"**Verdict: {'CLEAN' if clean else 'NOT CLEAN'}**" + ("" if clean else f" - held: {'; '.join(held)}"),
          "", f"Estimates: {est_state}.", "", "## 1 Population", ""] + [f"- {k}: {v}" for k, v in P.items()] + ["", "## 2 Keys", ""] + \
        [f"- {k}: {v}" for k, v in K.items() if k != "per_crossing"] + ["", "## 3 Signal inputs", ""] + [f"- {k}: {v}" for k, v in Sg.items()] + \
        ["", "## 4 Diagnostics (impact unmeasured)", ""] + [f"- {k}: {v}" for k, v in Dg.items()] + ["", "## 5 Estimates (independent implementation; full exclusion table)", ""]
    if Es is None:
        md.append("Not computed: the keys did not reconcile (PROTOCOL: keys first). See section 2 for the missing / duplicated / unexpected rows.")
    else:
        md += [f"- {p}: {v}" for p, v in Es.items() if isinstance(v, dict) and ("empty" in v or "error" in v)]
        md += ["", "| part | comparison | mean diff | 95 % CI | crossings | paired runs | rows in one arm only | outcome missing: first / second / both | "
               "signal-affected crossings included | pass | reproduces report |", "|---|---|---|---|---|---|---|---|---|---|---|"]
        for part, nm, r in table:
            md.append(f"| {part} | {nm} | {r['est']:+.6f} | {r['lo']:+.6f} to {r['hi']:+.6f} | {r['crossings']} | {r['runs']} | {r['rows_one_arm_only']} | "
                      f"{r['outcome_missing_first_arm_only']} / {r['outcome_missing_second_arm_only']} / {r['outcome_missing_both']} | "
                      f"{r['affected_crossings_included']} | {r['pass']} | {r.get('reproduces_report')} |")
    if sens:
        md += ["", f"Sensitivity (beside the registered result, never in place of it): without the {sens[0]} crossings with any signal discrepancy.", "",
               "| part | comparison | mean diff | 95 % CI | crossings | pass |", "|---|---|---|---|---|---|"]
        md += [f"| {p} | {n} | {r['est']:+.3f} | {r['lo']:+.3f} to {r['hi']:+.3f} | {r['crossings']} | {r['pass']} |" for p, n, r in sens[1]]
    NL = chr(10); open(os.path.join(od, "audit.md"), "w", encoding="utf-8").write(NL.join(md) + NL)
    json.dump({"clean": clean, "estimates_state": est_state, "population": P, "keys": {k: v for k, v in K.items() if k != "per_crossing"},
               "signal": Sg, "diagnostics": Dg, "estimates": Es}, open(os.path.join(od, "audit.json"), "w"), indent=1, default=str)
    print(NL.join(md[:6])); return clean


def audit(run, jobs, ctx_dir, win_dir, U, E, cal, ctl=None):
    P, eps, el, flags = population(jobs, ctx_dir, win_dir, run, U, cal); print("1 population", P["ok"], flush=True)
    K, W = keys(eps, el, run, flags); print("2 keys", K["ok"], flush=True)
    if E is not None and ctl is None:
        ctl = controller(E)
    Sg, aff = signal(eps, el, E, ctl); print("3 signal", Sg["ok"], flush=True)
    Dg = diagnostics(eps, el)
    Es, ok_est, table, sens = None, False, [], None
    if K["ok"]:
        Es, ok_est, table = estimates(W, run, affected=frozenset(aff)); print("5 estimates reproduce", ok_est, flush=True)
        if aff:
            _, _, t2 = estimates(W, run, drop=frozenset(aff)); sens = (len(aff), t2)
    else:
        print("5 estimates: unverified (keys failed)", flush=True)
    return write(run, P, K, Sg, Dg, Es, ok_est, table, sens)


# ------------------------------------------------------------------ self-test
def _jan_signal_frames(hour):
    """signal-only frames of a January hour (time and signal columns; no object row is read)"""
    job = {j[0]: j for j in JR.jan_jobs()}[hour]
    d = pd.concat([pd.read_csv(f, usecols=["time", "green", "yellow", "red"], dtype=str, keep_default_na=False) for f in job[1]])
    d["t"] = A.epoch(d.time); d = d.sort_values("t", kind="stable").drop_duplicates("t")
    return [SimpleNamespace(t=float(t), phases=A._phases(g, y, r)) for t, g, y, r in zip(d.t, d.green, d.yellow, d.red)]


def _ep(eid, fr, t_in, t_out, drop=None):
    import ped_tracks_archive as T
    a, w1 = t_in - R.PRE_S - R.SIG_PRE, t_out + R.POST_S
    keep = [x for x in fr if not (drop and drop[0] <= x.t < drop[1])]
    sig = [s for s in T.signal_changes(keep, keep[0].t, keep[-1].t + 1) if a <= s[0] <= w1]
    return ("x", {"episode_id": eid, "t_in": t_in, "t_out": t_out, "signal": sig, "vehs": []})


def selftest(scratch):
    import shutil
    import january_finalize as F
    ok = []

    def chk(nm, c):
        ok.append(bool(c)); print(("PASS " if c else "FAIL ") + nm, flush=True)
    dry = os.path.join(scratch, "dryrun"); run = os.path.join(dry, "out")
    jobs = PCA.jobs(["2025-11"], 1); cal = calendar("2025-11-01", "2025-11-01"); U, _, _ = JR.load_unknown()
    cx, wx = os.path.join(dry, "ctx"), os.path.join(dry, "win")
    chk("A development dry run is CLEAN", audit(run, jobs, cx, wx, U, None, cal))
    bad = os.path.join(scratch, "audit_bad"); shutil.rmtree(bad, ignore_errors=True); shutil.copytree(run, bad)
    D = pd.read_csv(os.path.join(bad, "runs_Z_published_approach.csv")); pd.concat([D.iloc[1:], D.iloc[[5]]]).to_csv(os.path.join(bad, "runs_Z_published_approach.csv"), index=False)
    chk("B dropped + duplicated row -> NOT CLEAN, estimates unverified", not audit(bad, jobs, cx, wx, U, None, cal)
        and json.load(open(os.path.join(bad, "audit", "audit.json")))["estimates_state"].startswith("unverified"))
    emp = os.path.join(scratch, "audit_empty"); shutil.rmtree(emp, ignore_errors=True); shutil.copytree(run, emp)
    json.dump({}, open(os.path.join(emp, "results.json"), "w"))
    chk("C results.json = {} -> NOT CLEAN (absent results never count as reproduced)", not audit(emp, jobs, cx, wx, U, None, cal))
    chk("D calendar: a missing hour is detected", not population(jobs[1:], cx, wx, run, U, cal)[0]["ok"])
    # signal checks with the January controller and January signal-only frames
    E = F.pooled_events()[0]; ctl = controller(E); fr = _jan_signal_frames("2026-01-08_12")
    h0 = pd.Timestamp("2026-01-08 12:00", tz=TZ).timestamp()
    base = [_ep("e1200", fr, h0 + 1200, h0 + 1220), _ep("e600", fr, h0 + 600, h0 + 620), _ep("e900", fr, h0 + 900, h0 + 925)]
    el = {e["episode_id"]: True for _, e in base}
    s0, a0 = signal(base, el, E, ctl); chk(f"E intact January windows (out of time order): no discrepancy ({s0['stored_entries']} entries)", s0["ok"])
    sw = dict(base[1][1]); sg = list(sw["signal"]); ys = [i for i in range(len(sg)) if S(sg[i][2])]; js = [i for i in range(len(sg)) if not S(sg[i][2])]
    i, j = ys[0], js[-1]; sg[i], sg[j] = (sg[i][0], sg[i][1], sg[j][2]), (sg[j][0], sg[j][1], sg[i][2]); sw["signal"] = sg; sw["episode_id"] = "swap"
    s1, a1 = signal([("x", sw)], {"swap": True}, E, ctl)
    chk(f"F swapped yellow states detected ({s1.get('state_mismatch_unresolved_at_frame_time')} unresolved)", s1["state_mismatch_unresolved_at_frame_time"] >= 2 and "swap" in a1)
    em = ("x", {"episode_id": "empty", "t_in": h0 + 700, "t_out": h0 + 720, "signal": [], "vehs": []})
    s2, a2 = signal([em], {"empty": True}, E, ctl); chk("G empty history flagged", not s2["ok"] and "empty" in a2)
    t_in = h0 + 1000; beg = _ep("beg", fr, t_in, t_in + 20, (t_in - 155 - 1, t_in - 155 + 90))
    s3, a3 = signal([beg], {"beg": True}, E, ctl)
    chk(f"H outage at the beginning of the window flagged (late start {s3['histories_starting_late']}, missing {s3['missing_transitions']})", "beg" in a3)
    mid = _ep("mid", fr, t_in, t_in + 20, (t_in - 60, t_in + 30))
    s4, a4 = signal([mid], {"mid": True}, E, ctl); chk(f"I outage in the middle flagged (missing {s4['missing_transitions']}, spurious {s4['spurious_transitions']})", "mid" in a4)
    c2 = dict(base[2][1]); sg2 = list(c2["signal"]); t0_ = sg2[3][0]; c2["signal"] = sg2; c2["episode_id"] = "conf"
    other = dict(base[2][1]); other["episode_id"] = "conf2"; other["signal"] = [s if s[0] != t0_ else (s[0], "2-6" if not (S(s[1]) & X_PH) else "4-8", s[2]) for s in sg2]
    s5, a5 = signal([("x", c2), ("x", other)], {"conf": True, "conf2": True}, E, ctl)
    chk("J conflicting states at one time: both crossings in the sensitivity union", s5["conflicting_times"] >= 1 and {"conf", "conf2"} <= a5)
    print(f"{sum(ok)} of {len(ok)} self-test checks passed")
    return all(ok)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run"); ap.add_argument("--selftest"); a = ap.parse_args()
    if a.selftest:
        sys.exit(0 if selftest(a.selftest) else 1)
    import january_finalize as F
    run = a.run or sorted(glob.glob(os.path.join(HERE, "output", "phase7_january_*")))[-1]
    if not os.path.exists(os.path.join(run, "scored")):
        raise SystemExit(f"{run}: not scored yet")
    U, _, _ = JR.load_unknown(); E = F.pooled_events()[0]
    clean = audit(run, JR.jan_jobs(), JR.CTX_DIR, JR.WIN_DIR, U, E, calendar("2026-01-01", "2026-01-31"))
    sys.exit(0 if clean else 2)


if __name__ == "__main__":
    main()
