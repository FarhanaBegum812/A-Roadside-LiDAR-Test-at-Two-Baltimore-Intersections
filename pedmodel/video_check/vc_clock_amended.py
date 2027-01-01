"""Video check, amended clock rule (PROTOCOL 2026-12-31, "reopened under an amended clock rule").

  py -3.12 tools/pedmodel/video_check/vc_clock_amended.py

All stable changes of head h2 (phase 6) in pieces 000-060, found exactly as D2 of vc_clock_diag.py (time base A,
nearest logged change of the same kind, events with no partner within 5 s set apart).
Accept if (a) |median(030-060) - median(000-029)| <= 0.10 s and (b) the middle half of all offsets spans <= 0.20 s.
Output: video_check/out/amended/events_all.csv, clock_amended.json
"""
import json
import os

import numpy as np
import pandas as pd

import vc_clock as VC
from vc_clock_diag import changes, utc

HERE = os.path.dirname(os.path.abspath(__file__))
SESSION = VC.SESSION
OUT = os.path.join(HERE, "out", "amended")
LATE = -0.2


def main():
    os.makedirs(OUT, exist_ok=True)
    seg = pd.read_csv(os.path.join(SESSION, "segments.csv"))
    t0 = utc(seg[seg.camera == "cam2"].recording_started_utc).min()
    pieces = pd.read_csv(os.path.join(SESSION, "cam2", "_pieces_105145.csv"), header=None, names=["file", "start", "end"])
    pieces["idx"] = pieces.file.str.extract(r"_(\d{3})\.mp4", expand=False).astype(int)
    sig = pd.read_csv(os.path.join(HERE, "out", "signal_changes.csv"))
    sig["t"] = utc(sig.time_utc)
    tc, gc = VC.logged_green(sig, "6")
    ev = []
    for _, p in pieces.iterrows():
        pts, sc = VC.piece_frames(os.path.join(SESSION, "cam2", p.file))
        tv = t0 + p.start + pts
        on = sc["h2"] > VC.GREEN_T
        for i in changes(tv, on):
            kind = bool(on[i]); cand = tc[gc == kind]
            j = np.argmin(np.abs(cand - tv[i]))
            ev.append({"piece": p.file, "idx": int(p.idx), "frame": int(i), "pos_in_piece_s": round(float(pts[i]), 2),
                       "change": "to green" if kind else "from green",
                       "logged_utc": pd.Timestamp(cand[j], unit="s", tz="UTC").isoformat(),
                       "offset_s": round(float(tv[i] - cand[j]), 3)})
        print(p.file, len(ev), flush=True)
    E = pd.DataFrame(ev)
    apart = E[np.abs(E.offset_s) >= 5]
    E = E[np.abs(E.offset_s) < 5].copy()
    E["half"] = np.where(E.idx <= 29, "000-029", "030-060")
    E.to_csv(os.path.join(OUT, "events_all.csv"), index=False)
    m = {h: float(g.offset_s.median()) for h, g in E.groupby("half")}
    q1, q3 = E.offset_s.quantile([.25, .75])
    a = abs(m["030-060"] - m["000-029"]) <= 0.10
    b = (q3 - q1) <= 0.20
    res = {"events": int(len(E)), "set_apart_no_partner_5s": int(len(apart)),
           "median_all_s": round(float(E.offset_s.median()), 3),
           "median_by_half_s": {k: round(v, 3) for k, v in m.items()},
           "n_by_half": E.half.value_counts().to_dict(),
           "late_share_by_half": {h: round(float((g.offset_s > LATE).mean()), 3) for h, g in E.groupby("half")},
           "middle_half_span_s": round(float(q3 - q1), 3), "q1_s": round(float(q1), 3), "q3_s": round(float(q3), 3),
           "rule_a_halves_within_0.10": bool(a), "rule_b_middle_half_le_0.20": bool(b), "accepted": bool(a and b)}
    json.dump(res, open(os.path.join(OUT, "clock_amended.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
