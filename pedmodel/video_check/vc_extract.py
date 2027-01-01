"""Video check, step 1 (PROTOCOL 2026-12-31): crossings and curb-entry times from the live pilot session of 5 Nov 2026,
and the logged signal changes for the clock check. Read-only; companion script, nothing earlier changed.

  py -3.12 tools/pedmodel/video_check/vc_extract.py

The 1.5 GB LiDAR file is read in parts (pandas chunks). Pass 1 finds every sensor id that is ever a person class; pass 2
keeps all rows of those ids, so build_tracks() gives each id the same majority class as on the whole file. Tracks are
built per id, so no track changes. Person joining, crossing rule and curb_time() are the unchanged functions.

Output (video_check/out/): crossings_live.csv, crossings_live.pkl (with trajectories), signal_changes.csv
"""
import json
import os
import pickle
import sys
from collections import OrderedDict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
PM = os.path.dirname(HERE)
sys.path.insert(0, PM); sys.path.insert(0, os.path.join(PM, ".."))
import ped_crossings as PC  # noqa: E402
from ped_tracks_archive import curb_time  # noqa: E402
from livetwin.conflicts import PERSON, build_tracks  # noqa: E402
from livetwin.sites import get_site  # noqa: E402
from livetwin.sources import Frame, Obj, parse_time  # noqa: E402

SESSION = os.path.join(PM, "..", "livetwin", "dataset", "2026-11-05_10-51")
OUT = os.path.join(HERE, "out")
CHUNK = 1_000_000
COLS = ["time", "id", "centerx", "centery", "width", "length", "rotation", "classtype", "green", "yellow", "red"]


def chunks(cols):
    return pd.read_csv(os.path.join(SESSION, "lidar.csv"), usecols=cols, chunksize=CHUNK, dtype=str, keep_default_na=False)


def main():
    os.makedirs(OUT, exist_ok=True)
    # pass 1: person ids, and the signal state per frame (change points only)
    pids, sig, last = set(), [], None
    for c in chunks(["time", "id", "classtype", "green", "yellow", "red"]):
        pids.update(c.id[c.classtype.str.strip().isin(PERSON)])
        f = c.drop_duplicates("time")[["time", "green", "yellow", "red"]]
        for r in f.itertuples(index=False):
            st = (r.green, r.yellow, r.red)
            if st != last:
                sig.append((r.time,) + st); last = st
    pd.DataFrame(sig, columns=["time_utc", "green", "yellow", "red"]).to_csv(os.path.join(OUT, "signal_changes.csv"), index=False)
    print(f"pass 1: {len(pids):,} person ids, {len(sig):,} signal states", flush=True)
    # pass 2: all rows of those ids -> frames
    frames = OrderedDict()
    for c in chunks(COLS):
        c = c[c.id.isin(pids)]
        for r in c.itertuples(index=False):
            fr = frames.get(r.time)
            if fr is None:
                fr = frames[r.time] = Frame(parse_time(r.time), [], None, r.time)
            fr.objs.append(Obj(r.id, r.classtype.strip(), float(r.centerx), float(r.centery), float(r.rotation),
                               float(r.width), float(r.length)))
    frames = sorted(frames.values(), key=lambda fr: fr.t)
    print(f"pass 2: {len(frames):,} frames with person ids", flush=True)
    site = get_site("hillen-coldspring")
    cws = json.load(open(os.path.join(PM, "crosswalks.json")))["crosswalks"]
    tracks = build_tracks(frames, site); del frames
    persons, n_amb = PC.join_peds(tracks)
    rows, eps = [], []
    for pe in persons:
        for cname, cw in cws.items():
            p0, p1 = np.array(cw["centreline"][0]), np.array(cw["centreline"][1])
            d = (p1 - p0) / np.linalg.norm(p1 - p0); n = np.array([-d[1], d[0]])
            Q = np.c_[pe.x, pe.y] - p0; s_all, lat_all = Q @ d, Q @ n
            a, b = cw["roadway_s"]
            for c in PC.crossings_of(pe, cw, cname):
                if c["status"] != "complete":
                    continue
                k = c["idx"]; fwd = c["direction"] == "p0->p1"; near = a if fwd else b
                t_ci = curb_time(pe.t, s_all, k[0], near, -1, (lambda v: v <= near) if fwd else (lambda v: v >= near))
                eid = f"{cname}|{'+'.join(map(str, pe.ids))}|{int(k[0])}"
                w = (pe.t >= c["t_in"] - 15) & (pe.t <= c["t_out"] + 5)
                row = {"episode_id": eid, "crosswalk": cname, "direction": c["direction"], "t_in": c["t_in"], "t_out": c["t_out"],
                       "t_curb_in": t_ci, "fragments": len(pe.parts), "ambiguous_join": pe.ambiguous}
                rows.append(row)
                eps.append(dict(row, traj=np.c_[pe.t[w], pe.x[w], pe.y[w], s_all[w], lat_all[w]]))
    D = pd.DataFrame(rows).sort_values("t_in")
    D.to_csv(os.path.join(OUT, "crossings_live.csv"), index=False)
    pickle.dump({"crosswalks": cws, "episodes": eps}, open(os.path.join(OUT, "crossings_live.pkl"), "wb"))
    print(f"{len(D)} complete crossings; valid curb entry {D.t_curb_in.notna().sum()}; by crosswalk "
          f"{D.crosswalk.value_counts().to_dict()}; ambiguous fragments {n_amb}")


if __name__ == "__main__":
    main()
