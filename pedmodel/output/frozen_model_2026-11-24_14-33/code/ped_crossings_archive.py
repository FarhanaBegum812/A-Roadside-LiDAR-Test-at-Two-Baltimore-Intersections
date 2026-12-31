"""Pedestrian crossing episodes from the Nov-Dec 2025 CAV archive (DEVELOPMENT data, PROTOCOL.md): Phase 2.

  py -3.12 tools/pedmodel/ped_crossings_archive.py                       both development months
  py -3.12 tools/pedmodel/ped_crossings_archive.py --month 2025-11 --days 2 --workers 8      quick test

Same extraction as ped_crossings.py (its functions are imported unchanged), with the archive's own calibration
(archive.ARCHIVE_CAL) and crosswalk bands (crosswalks_archive.json). Work unit = one local clock hour, read with one
5-min file of padding on each side so tracks crossing the hour boundary stay whole; an episode belongs to the hour
in which it enters the roadway, so nothing is counted twice. Each hour is cached (_cache_archive/win/) under a key
of the code and inputs, so an interrupted run resumes.

Per hour, data quality: frames, median frame interval, share of 0.1 s ticks observed, share of frames with signal
data. Hours with < 50 frames or a median interval > 0.5 s are skipped and listed.
Output: tools/pedmodel/output/archive_<run>/ crossings.csv, outside_roadway.csv, hours.csv, summary.md, summary.json
"""
import argparse
import csv
import hashlib
import json
import os
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archive as A  # noqa: E402
import ped_crossings as PC  # noqa: E402
from livetwin.conflicts import Road, build_tracks, phases_at  # noqa: E402

WIN = os.path.join(HERE, "_cache_archive", "win"); os.makedirs(WIN, exist_ok=True)
CW_FILE = os.path.join(HERE, "crosswalks_archive.json")


def code_key():
    h = hashlib.sha1()
    for f in ("ped_crossings.py", "archive.py", "ped_crossings_archive.py", "crosswalks_archive.json"):
        h.update(open(os.path.join(HERE, f), "rb").read())
    h.update(open(os.path.join(HERE, "..", "livetwin", "conflicts.py"), "rb").read())
    return h.hexdigest()[:12]


def jobs(months, ndays=None):
    files = []
    for m in months:
        files += A.dev_files(m)
    starts = [A.file_start_local(f) for f in files]
    days = sorted({s.date() for s in starts})
    if ndays:
        days = days[:: max(1, len(days) // ndays)][:ndays]
    out = []
    for d in days:
        for h in range(24):
            h0 = datetime(d.year, d.month, d.day, h); h1 = h0 + timedelta(hours=1)
            core = [i for i, s in enumerate(starts) if h0 <= s < h1]
            if not core:
                continue
            lo, hi = max(0, core[0] - 1), min(len(files), core[-1] + 2)
            out.append((h0.strftime("%Y-%m-%d_%H"), [files[i] for i in range(lo, hi)],
                        [files[i] for i in core]))
    return out


_G = {}


def _init(key):
    _G["key"] = key; _G["site"] = A.archive_site(); _G["road"] = Road()
    _G["cws"] = json.load(open(CW_FILE))["crosswalks"]
    _G["par"] = {k: PC.parallel_phases(c) for k, c in _G["cws"].items()}


def run_hour(job):
    name, files, core = job
    path = os.path.join(WIN, name + ".json")
    if os.path.exists(path):
        try:
            r = json.load(open(path))
            if r.get("key") == _G["key"]:
                return r
        except ValueError:
            pass
    t_start = time.time()
    site, road, cws, par = _G["site"], _G["road"], _G["cws"], _G["par"]
    frames = A.load_frames(files)
    # core hour bounds in epoch seconds (local file names -> first/last frame of the core files)
    c0 = A.file_start_local(core[0]); c1 = A.file_start_local(core[-1]) + timedelta(minutes=5)
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("America/New_York")
    e0, e1 = c0.replace(tzinfo=tz).timestamp(), c1.replace(tzinfo=tz).timestamp()
    ft = np.array([fr.t for fr in frames]) if frames else np.zeros(0)
    inc = (ft >= e0) & (ft < e1)
    q = {"hour": name, "files": len(core), "frames": int(inc.sum()),
         "median_dt_s": round(float(np.median(np.diff(ft[inc]))), 3) if inc.sum() > 2 else None,
         "ticks_observed": round(len(np.unique(np.round(ft[inc] * 10))) / max((e1 - e0) * 10, 1), 3),
         "frames_with_signal": round(float(np.mean([frames[i].phases is not None for i in np.where(inc)[0]])), 3) if inc.any() else 0.0}
    res = {"key": _G["key"], "quality": q, "rows": [], "outside": [], "stats": {}, "skipped": None}
    if inc.sum() < 50 or (q["median_dt_s"] or 9) > 0.5:
        res["skipped"] = "too few frames or median frame interval > 0.5 s"
    else:
        tracks = build_tracks(frames, site)
        vehs = [t for t in tracks if t.kind == "veh"]
        persons, n_amb = PC.join_peds(tracks)
        st = Counter(ped_fragments=sum(1 for t in tracks if t.kind == "ped"), persons=len(persons), ambiguous_fragments=n_amb,
                     joined_persons=sum(1 for p in persons if len(p.parts) > 1))
        for pe in persons:
            for cname, cw in cws.items():
                for c in PC.crossings_of(pe, cw, cname):
                    if not e0 <= c["t_in"] < e1:
                        continue
                    c.update(PC.vehicle_interaction(c, pe, vehs))
                    ph_in, = phases_at(frames, [c["t_in"]])
                    c["signal_at_entry"] = PC.ped_state(ph_in, par[cname])
                    states = [PC.ped_state(p, par[cname]) for p in phases_at(frames, pe.t[c["idx"]][::5])]
                    c["caught_after_green"] = c["signal_at_entry"] == "parallel green" and any(s != "parallel green" for s in states)
                    left = None                       # look-ahead in the record: analysis only, never a model input
                    if c["signal_at_entry"] == "parallel green":
                        j = int(np.searchsorted(ft, c["t_in"]))
                        for qq in range(j, min(len(frames), j + 2000)):
                            if PC.ped_state(frames[qq].phases, par[cname]) != "parallel green":
                                left = round(frames[qq].t - c["t_in"], 1); break
                    c["green_left_at_entry_s"] = left
                    c["parallel_phases"] = "-".join(par[cname])
                    c["green_at_entry"] = "-".join(sorted((k for k, v in (ph_in or {}).items() if v == "G"), key=int)) or "none"
                    c["fragments"] = len(pe.parts); c["ambiguous_join"] = pe.ambiguous
                    lt = PC.local(c["t_in"]); c["day_local"] = str(lt.date()); c["time_local"] = lt.strftime("%H:%M:%S")
                    c["hour_local"] = lt.hour; c["weekday"] = lt.strftime("%a")
                    c["source"] = os.path.basename(core[0]); c["data_role"] = "development"
                    c.pop("idx"); res["rows"].append(c)
            for e in PC.outside_episodes(pe, cws, road):
                if e0 <= e["t_in"] < e1:
                    lt = PC.local(e["t_in"])
                    e.update({"day_local": str(lt.date()), "time_local": lt.strftime("%H:%M:%S"), "fragments": len(pe.parts),
                              "source": os.path.basename(core[0])}); res["outside"].append(e)
        res["stats"] = dict(st)
    q["crossings_complete"] = sum(r["status"] == "complete" for r in res["rows"])
    q["seconds"] = round(time.time() - t_start, 1)
    json.dump(res, open(path, "w"), default=lambda o: o.item() if hasattr(o, "item") else str(o))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", choices=A.DEV_MONTHS); ap.add_argument("--days", type=int)
    ap.add_argument("--workers", type=int, default=18)
    a = ap.parse_args()
    months = [a.month] if a.month else list(A.DEV_MONTHS)
    J = jobs(months, a.days); key = code_key()
    tag = "archive_" + ("_".join(m.replace("-", "") for m in months)) + (f"_test{a.days}d" if a.days else "")
    run = os.path.join(HERE, "output", tag + datetime.now().strftime("_%Y-%m-%d_%H-%M")); os.makedirs(run, exist_ok=True)
    print(f"{len(J)} hours, key {key}, {a.workers} workers -> {run}", flush=True)
    rows, outside, hours, stats = [], [], [], Counter(); t0 = time.time()
    with Pool(a.workers, initializer=_init, initargs=(key,)) as pool:
        for n, r in enumerate(pool.imap_unordered(run_hour, J), 1):
            rows += r["rows"]; outside += r["outside"]; stats.update(r["stats"])
            q = dict(r["quality"]); q["skipped"] = r["skipped"] or ""; hours.append(q)
            if n % 50 == 0 or n == len(J):
                el = time.time() - t0
                print(f"  {n}/{len(J)} hours, {sum(x['status'] == 'complete' for x in rows)} complete crossings, "
                      f"{el / 60:.1f} min, ~{el / n * (len(J) - n) / 60:.0f} min left", flush=True)
    rows.sort(key=lambda r: r["t_in"]); outside.sort(key=lambda r: r["t_in"]); hours.sort(key=lambda h: h["hour"])
    cols = ["day_local", "weekday", "hour_local", "time_local", "crosswalk", "status", "direction", "duration_s", "speed_median_ms",
            "speed_p90_ms", "wait_s", "observed_before_entry_s", "median_stop_s", "signal_at_entry", "green_left_at_entry_s",
            "caught_after_green", "parallel_phases", "green_at_entry", "min_pet_s", "vehicles_passing_10s", "occlusion_candidate_s",
            "occlusion_pairs", "fragments", "ambiguous_join", "t_in", "t_out", "source", "data_role"]
    with open(os.path.join(run, "crossings.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    with open(os.path.join(run, "outside_roadway.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, ["day_local", "time_local", "duration_s", "x", "y", "fragments", "t_in", "source"], extrasaction="ignore")
        w.writeheader(); w.writerows(outside)
    with open(os.path.join(run, "hours.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, list(hours[0])); w.writeheader(); w.writerows(hours)
    summary(rows, outside, hours, stats, run, months, key)


def summary(rows, outside, hours, stats, run, months, key):
    ok = [h for h in hours if not h["skipped"]]
    per_file = [{"hours": 1.0} for h in ok]             # one entry per analysed clock hour
    skipped = [h["hour"] for h in hours if h["skipped"]]
    PC.summary(rows, outside, per_file, [], stats, run)                      # standard table (same as the pilot)
    md = open(os.path.join(run, "summary.md")).read().splitlines()
    md[0] = f"# Pedestrian crossings: Nov-Dec 2025 archive ({', '.join(months)}), DEVELOPMENT data"
    md[2] = (f"{len(ok)} analysed clock hours of {len(hours)} ({len(skipped)} skipped: too few frames or median interval > 0.5 s). "
             f"Archive calibration {A.ARCHIVE_CAL}; crosswalks_archive.json. Code key {key}.")
    C = [r for r in rows if r["status"] == "complete"]
    qa = ["", "## Data quality (analysed hours)", "",
          f"Median frame interval {np.median([h['median_dt_s'] for h in ok]):.3f} s; 0.1 s ticks observed: median "
          f"{np.median([h['ticks_observed'] for h in ok]):.2f} (p10 {np.percentile([h['ticks_observed'] for h in ok], 10):.2f}); "
          f"frames with signal data: median {np.median([h['frames_with_signal'] for h in ok]):.2f} "
          f"(hours below 0.9: {sum(h['frames_with_signal'] < 0.9 for h in ok)})."]
    ph = ["", "## Vehicle phases green at entry (complete crossings; does each crosswalk follow its assumed parallel phases?)", "",
          "| crosswalk | parallel (assumed) | " + " | ".join(["2-6 incl.", "4-8 incl.", "1-5", "3-7", "other"]) + " | n |", "|---|---|---|---|---|---|---|---|"]
    for cw in sorted({r["crosswalk"] for r in C}):
        R = [r for r in C if r["crosswalk"] == cw]; g = [set(r["green_at_entry"].split("-")) for r in R]
        b26 = sum({"2", "6"} & s != set() for s in g); b48 = sum({"4", "8"} & s != set() for s in g)
        b15 = sum(s == {"1", "5"} for s in g); b37 = sum(s == {"3", "7"} for s in g)
        oth = len(R) - sum(bool({"2", "6", "4", "8"} & s) or s in ({"1", "5"}, {"3", "7"}) for s in g)
        ph.append(f"| {cw} | {R[0]['parallel_phases']} | {b26} | {b48} | {b15} | {b37} | {oth} | {len(R)} |")
    ph += ["", "(\"2-6 incl.\" = phase 2 or 6 green at entry, alone or with others; columns overlap when 2/6 and 4/8 overlap.)"]
    hr = Counter(r["hour_local"] for r in C); wd = Counter(r["weekday"] for r in C)
    tod = ["", "## When", "", "Complete crossings by local hour: " + ", ".join(f"{h}h {hr[h]}" for h in range(24)), "",
           "By weekday: " + ", ".join(f"{d} {wd[d]}" for d in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"))]
    if C:
        sp = np.array([r["speed_median_ms"] for r in C]); wt = np.array([r["wait_s"] for r in C if r["wait_s"] is not None])
        tod += ["", f"Speed on the roadway (median per crossing): median {np.median(sp):.2f} m/s, p15 {np.percentile(sp, 15):.2f}, "
                f"p85 {np.percentile(sp, 85):.2f}. Wait before entry: {np.mean(wt > 2):.0%} waited > 2 s, median of those "
                f"{np.median(wt[wt > 2]) if (wt > 2).any() else 0:.1f} s."]
    open(os.path.join(run, "summary.md"), "w").write("\n".join(md + qa + ph + tod) + "\n")
    print("\n".join(qa + ph + tod))
    S = json.load(open(os.path.join(run, "summary.json")))
    S.update({"months": months, "code_key": key, "calibration": A.ARCHIVE_CAL, "hours_total": len(hours),
              "hours_analysed": len(ok), "hours_skipped": skipped})
    json.dump(S, open(os.path.join(run, "summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
