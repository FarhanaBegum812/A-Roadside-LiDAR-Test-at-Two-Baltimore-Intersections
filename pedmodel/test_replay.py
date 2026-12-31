"""Checks of the replay harness (Phase 4.2).   py -3.12 -m pytest tools/pedmodel/test_replay.py -q -s

1. Round trip: build the context of one recorded hour (2025-11-05 12:00, development data) into a temporary folder,
   reload it and check that every stored vehicle and pedestrian sample has the time and position of the original
   track (v1 stored epoch seconds in float32: 128 s steps), and that a vehicle crossing the crosswalk reaches it at
   the same time as in the original track.
2. Entry on the first step: a pedestrian starting one simulation step behind the curb is counted as entering.
"""
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import archive as A  # noqa: E402
import ped_crossings as PC  # noqa: E402
import ped_crossings_archive as PCA  # noqa: E402
import replay as RP  # noqa: E402
import zeng2017 as Z  # noqa: E402
from livetwin.conflicts import build_tracks  # noqa: E402

HOUR = "2025-11-05_12"


def test_context_round_trip_keeps_times(tmp_path):
    job = [j for j in PCA.jobs(["2025-11"]) if j[0] == HOUR][0]
    RP.CTX = str(tmp_path); RP._init(RP.code_key())
    name, n = RP.context_hour(job)
    ctx = pickle.load(open(os.path.join(tmp_path, HOUR + ".pkl"), "rb"))
    assert n > 0 and len(ctx["episodes"]) == n
    tracks = build_tracks(A.load_frames(job[1]), A.archive_site())
    vt = {str(t.id): t for t in tracks if t.kind == "veh"}
    persons, _ = PC.join_peds(tracks)
    cw = RP.CWS[RP.SIDE]; p0 = np.array(cw["centreline"][0]); d = np.array(cw["centreline"][1]) - p0; d /= np.linalg.norm(d)
    nn = np.array([-d[1], d[0]])
    n_veh = n_cross = 0
    for ep in ctx["episodes"]:
        for v in ep["vehs"]:
            a = RP.absolute(v["a"], ep); o = vt[v["id"]]
            i = np.searchsorted(o.t, a[:, 0] - 1e-4)
            assert np.allclose(o.t[i], a[:, 0], atol=1e-3)                 # same time stamps (0.1 s spacing kept)
            assert np.allclose(o.x[i], a[:, 1], atol=1e-3) and np.allclose(o.y[i], a[:, 2], atol=1e-3)
            assert len(np.unique(np.round(a[:, 0], 2))) == len(a)
            lat = (np.c_[a[:, 1], a[:, 2]] - p0) @ nn; lat_o = (np.c_[o.x, o.y] - p0) @ nn
            if (np.sign(lat[:-1]) != np.sign(lat[1:])).any():               # crosses the crosswalk centreline
                k = int(np.argmax(np.sign(lat[:-1]) != np.sign(lat[1:]))); ko = int(np.searchsorted(o.t, a[k, 0] - 1e-4))
                assert abs(o.t[ko] - a[k, 0]) < 1e-3 and np.sign(lat_o[ko]) != np.sign(lat_o[ko + 1])
                n_cross += 1
            n_veh += 1
        for p in ep["peds"]:                     # joined persons may repeat a time where two fragments overlap
            a = RP.absolute(p, ep)
            def same(q):
                i = np.clip(np.searchsorted(q.t, a[:, 0] - 1e-3), 0, len(q.t) - 2)
                ok = np.zeros(len(a), bool)
                for k in (i, i + 1):                                         # either sample of a repeated time
                    ok |= (np.abs(q.t[k] - a[:, 0]) < 1e-3) & (np.hypot(q.x[k] - a[:, 1], q.y[k] - a[:, 2]) < 1e-3)
                return ok.all()
            o = [q for q in persons if q.t[0] <= a[0, 0] + 1e-3 and q.t[-1] >= a[-1, 0] - 1e-3 and same(q)]
            assert o, "stored pedestrian samples are not samples of any original track (time + position)"
            assert np.min(np.diff(a[:, 0])) >= 0
    assert n_veh > 0 and n_cross > 0
    print(f"{HOUR}: {len(ctx['episodes'])} north episodes, {n_veh} stored vehicle tracks match the originals, "
          f"{n_cross} of them cross the crosswalk at the original time")


def _episode(start_prog):
    """a recorded pedestrian walking straight across the north crosswalk at 1.4 m/s, all green, nobody else"""
    cw = Z.Crosswalk.from_json(RP.CWS[RP.SIDE], "p0->p1")
    t0 = 1.7623e9; t = t0 + np.arange(0, 40, 0.1)
    s = cw.near + start_prog + 1.4 * (t - t0)
    xy = cw.p0[None, :] + s[:, None] * cw.d[None, :]
    subj = np.c_[t, xy, np.tile(cw.d * 1.4, (len(t), 1))]
    t_in = t0 - start_prog / 1.4; t_out = t_in + (cw.far - cw.near) / 1.4
    return {"episode_id": "synthetic", "direction": "p0->p1", "t_in": t_in, "t_out": t_out, "t_ref": t0, "subject": subj,
            "peds": [], "vehs": [], "signal": [(t0 - 200, "4-8", "none")]}


def test_entry_on_the_first_step_is_counted():
    prm = Z.Params()
    step = 1.4 * prm.dt
    ep = _episode(-0.5 * step)                 # half a step behind the curb: crosses it during the first step
    r = RP.simulate(ep, prm, 0, 60.0)          # recorded track: sample 0 behind the curb, sample 1 past it
    assert r is not None and -step < r["start_prog_m"] < 0                # the simulation starts within one step of the curb
    assert r["sim_label"] != "did not enter" and np.isfinite(r["sim_t_in"])
    assert abs(r["sim_t_in"] - r["t_start"]) <= prm.dt + 1e-9             # and enters during the first step
