"""Vehicle signal timing in the 2026 live recordings at Hillen (signal columns only; no pedestrian data), compared with
the 2025-26 archive timing. Same cycle definition as paper_posthoc.cycles_from (P = phases 4+8, X = 2+6).

  py -3.12 pedmodel/paper_signal2026.py   -> output/paper/posthoc/signal_2026.json
"""
import glob
import json
import os
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
REC = os.path.join(HERE, "..", "livetwin", "recordings")
OUT = os.path.join(HERE, "output", "paper", "posthoc")
P, X = frozenset("48"), frozenset("26")
NY = ZoneInfo("America/New_York")


def read_signal(f):
    parts = []
    for ch in pd.read_csv(f, usecols=["time", "green"], dtype=str, keep_default_na=False, chunksize=3_000_000):
        parts.append(ch.drop_duplicates("time"))
    d = pd.concat(parts).drop_duplicates("time")
    t = pd.to_datetime(d.time, utc=True, format="ISO8601")
    o = np.argsort(t.values)
    return t.values[o], [frozenset(x for x in g.split("-") if x and x != "none") for g in d.green.to_numpy()[o]]


def cycles(tt, G):
    t = (tt - tt[0]) / np.timedelta64(1, "s")
    dt = np.diff(t, append=t[-1]); p_on = np.array([P <= g for g in G]); x_on = np.array([bool(X & g) for g in G])
    one = np.array([len(P & g) == 1 for g in G]); s = np.where(~p_on[:-1] & p_on[1:])[0] + 1; out = []
    for a, b in zip(s[:-1], s[1:]):
        c = t[b] - t[a]
        if not 60 <= c <= 200 or np.max(dt[a:b]) > 5:
            continue
        k = np.arange(a, b); pe = k[~p_on[k]]
        if not len(pe):
            continue
        pe = pe[0]; xk = k[(k >= pe) & x_on[k]]
        if not len(xk):
            continue
        xs, xe = xk[0], xk[-1] + 1
        local_h = pd.Timestamp(tt[a]).tz_localize("UTC").tz_convert(NY).hour
        out.append({"start_local_hour": local_h, "date": str(pd.Timestamp(tt[a]).tz_localize("UTC").tz_convert(NY).date()), "cycle": c, "P": t[pe] - t[a],
                    "PX": t[xs] - t[pe], "X": t[xe] - t[xs], "XP": t[b] - t[xe], "XP_one": float(np.sum(dt[xe:b][one[xe:b]]))})
    return out


def main():
    rows = []
    for f in sorted(glob.glob(os.path.join(REC, "*.csv"))):
        if os.path.getsize(f) < 1000:
            continue
        try:
            t, G = read_signal(f)
        except Exception as e:
            print("skip", os.path.basename(f), e); continue
        c = cycles(t, G); rows += c
        print(os.path.basename(f), "cycles", len(c), flush=True)
    D = pd.DataFrame(rows); day = D[(D.start_local_hour >= 6) & (D.start_local_hour < 22)]
    med = lambda S: {k: round(float(S[k].median()), 1) for k in ("cycle", "P", "PX", "X", "XP")} | {"cycles": int(len(S)), "share_XP_one": round(float((S.XP_one > 0.5).mean()), 3)}  # noqa: E731
    res = {"all 2026 cycles 06-22": med(day), "by date (06-22)": {d: med(g) for d, g in day.groupby("date")}}
    ref = json.load(open(os.path.join(OUT, "posthoc_signal.json")))
    res["2025-26 archive (06-22)"] = {k: {x: v[x][0] for x in ("cycle", "P", "PX", "X", "XP")} | {"cycles": v["cycles"]} for k, v in ref.items() if "Hillen" in k}
    json.dump(res, open(os.path.join(OUT, "signal_2026.json"), "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
