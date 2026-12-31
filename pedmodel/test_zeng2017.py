"""Behavior tests for zeng2017.py on synthetic scenes (Phase 4.3).   py -3.12 -m pytest tools/pedmodel/test_zeng2017.py -q

Scene: a 35 m x 5.5 m crosswalk along +y (Zeng's Beijing site size), roadway s = 2.5..32.5, no median.
"""
import math
import os
import sys
from dataclasses import replace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zeng2017 as Z  # noqa: E402

CW = Z.Crosswalk(np.array([0.0, 0.0]), np.array([0.0, 1.0]), np.array([-1.0, 0.0]), 2.5, 32.5, 2.75, 30.0, None)
PRM = Z.Params()
E0 = np.zeros((0, 2))


def env(green=True, t_red=float("nan"), peds=(), vehs=(), hist=None):
    pp = np.array([p for p, v in peds], float).reshape(-1, 2); pv = np.array([v for p, v in peds], float).reshape(-1, 2)
    K = int(PRM.T_fp / PRM.fp_step)
    if hist is None:
        hist = np.full((K, len(pp), 2), np.nan)
    vp = np.array([v[0] for v in vehs], float).reshape(-1, 2); vv = np.array([v[1] for v in vehs], float).reshape(-1, 2)
    return Z.Env(pp, pv, hist, vp, vv, np.array([v[2] for v in vehs], float), np.array([4.6] * len(vehs)),
                 np.array([1.8] * len(vehs)), [f"v{i}" for i in range(len(vehs))], green, t_red, 60.0)


def ped(p=(0.0, 0.0), v=(0.0, 0.0), dest=(0.0, 36.0), vd_err=0.0, vmax=2.33, tau=2.2):
    return Z.Ped(np.array(p, float), np.array(v, float), np.array(dest, float), vd_err, vmax, tau)


def run(pd, env_fn, prm=PRM, T=40.0, seed=0, stop_s=None):
    rng = np.random.default_rng(seed); out = []
    for k in range(int(T / prm.dt)):
        t = k * prm.dt
        info = Z.step(pd, env_fn(t, pd), CW, prm, rng, t)
        out.append((t, pd.p[0], pd.p[1], float(np.hypot(*pd.v)), info["state"]))
        if stop_s is not None and pd.p[1] > stop_s:
            break
    return np.array([o[:4] for o in out]), [o[4] for o in out]


def test_free_walk_reaches_desired_speed_straight():
    tr, _ = run(ped(), lambda t, p: env(), stop_s=35)
    k = int(3 * 2.2 / PRM.dt)                                          # after 3 tau, e^-3 = 5 % of the gap is left
    assert abs(tr[k, 3] - PRM.a2 * (1 - math.exp(-3))) < 0.03
    assert np.max(np.abs(tr[:, 1])) < 1e-6                            # straight line on the centreline
    assert tr[-1, 2] > 35


def test_red_light_stop_then_go_on_green():
    prm = replace(PRM, d3=-50.0)                                       # P(go) = 0 on red
    tr, st = run(ped(p=(0.0, -3.0)), lambda t, p: env(green=t >= 15, t_red=t), prm=prm, T=60, stop_s=35)
    before = tr[tr[:, 0] < 15]
    assert before[:, 2].max() < CW.near                                # never steps onto the roadway on red
    assert before[-1, 3] < 0.05                                        # standing at the curb when green comes
    assert tr[-1, 2] > 35 and "wait" in st


def test_red_light_go_when_logit_says_go():
    prm = replace(PRM, d3=50.0)
    tr, st = run(ped(p=(0.0, -3.0)), lambda t, p: env(green=False, t_red=t), prm=prm, T=40, stop_s=35)
    assert tr[-1, 2] > 35 and "wait" not in st


def test_stop_go_probability_matches_table7():
    e = env(green=False, t_red=0.0)
    cw35 = replace(CW, length=35.0)
    assert abs(Z.p_go(e, PRM, cw35, 1) - 1 / (1 + math.exp(-(2.26 - 0.12 * 35 - 2.82)))) < 1e-12
    e.t_red = 30.0                                                     # mid red of a 60 s red: t_s = 30
    assert Z.p_go(e, PRM, cw35, 1) < 1e-12 + 1 / (1 + math.exp(-(-0.91 * 30 + 2.26 - 4.2 - 2.82)))


def test_head_on_pedestrian_slows_the_subject():
    """documents a property of the published values: against an opposite pedestrian who does not react (as in the
    replay), the force is nearly radial (ellipse Delta t = 0.04 s) and short-ranged (B = 1.42 /m), so the subject
    slows but hardly sidesteps (< 0.05 m); avoidance relies on the replayed pedestrian's own recorded path"""
    other = {"p": np.array([0.0, 30.0]), "v": np.array([0.0, -1.35])}

    def fn(t, p):
        pos = other["p"] + other["v"] * t
        return env(peds=[(pos, other["v"])])
    tr, _ = run(ped(v=(0.0, 1.35)), fn, stop_s=35)
    opp = other["p"][None, :] + other["v"][None, :] * tr[:, :1]
    gap = np.hypot(tr[:, 1] - opp[:, 0], tr[:, 2] - opp[:, 1]); k = int(np.argmin(gap))
    near = (tr[:, 0] > tr[k, 0] - 3) & (tr[:, 0] <= tr[k, 0])
    assert tr[near, 3].min() < 1.25                                    # slows down before the encounter
    assert np.max(np.abs(tr[:, 1])) < 0.05                             # but hardly sidesteps
    print(f"head-on: min speed {tr[near, 3].min():.2f} m/s, sidestep {np.max(np.abs(tr[:, 1])):.3f} m, min gap {gap[k]:.2f} m")


def test_leader_footprints_pull_the_follower():
    lead_v = np.array([0.0, 1.35]); lead0 = np.array([0.6, 3.0])
    K = int(PRM.T_fp / PRM.fp_step)

    def fn(t, p):
        pos = lead0 + lead_v * t
        hist = np.array([[pos - lead_v * (k + 1) * PRM.fp_step] for k in range(K)])
        return env(peds=[(pos, lead_v)], hist=hist)
    tr, _ = run(ped(), fn, T=12)
    assert tr[-1, 1] > 0.02                                            # drifts toward the leader's line (+x)


def test_case4_turning_vehicle_slows_or_deflects_the_pedestrian():
    """Zeng Case 4 (qualitative): a vehicle turns across the crosswalk ahead; the pedestrian keeps away from it"""
    prm = replace(PRM, e1=-50.0)                                       # always decelerate branch
    c0, vv = np.array([30.0, 12.0]), np.array([-4.0, 0.0])             # crosses x = 0 at y = 12 at t = 7.5 s, ~2.5 m ahead

    def fn(t, p):
        return env(vehs=[(c0 + vv * t, vv, math.pi)])
    tr, _ = run(ped(), fn, prm=prm, T=20, stop_s=35)
    free, _ = run(ped(), lambda t, p: env(), prm=prm, T=20, stop_s=35)
    vpos = c0[None, :] + vv[None, :] * tr[:, :1]
    gap = np.hypot(tr[:, 1] - vpos[:, 0], tr[:, 2] - vpos[:, 1])
    k = int(np.argmin(gap))
    assert tr[k, 3] < free[k, 3] - 0.02 or abs(tr[k, 1]) > 0.05       # slower than walking freely, or deflected
    print(f"case 4: closest approach to the vehicle centre {gap[k]:.2f} m at t = {tr[k, 0]:.1f} s, speed {tr[k, 3]:.2f} m/s")


def test_standing_pedestrian_gets_no_vehicle_force():
    """(41) acts only when the pedestrian moves toward the vehicle: a standing pedestrian is not pushed"""
    p = ped(p=(0.0, 2.0))
    e = env(vehs=[(np.array([0.0, 4.0]), np.array([-5.0, 0.0]), math.pi)])
    assert np.allclose(Z.f_veh(p, np.array([0.0, 1.0]), e, PRM), 0.0)


def test_vehicle_force_can_stop_a_blocked_pedestrian():
    """with tau = 2.2 s (Zeng 2014a) the vehicle force at contact (A_v = 0.86 m/s2) exceeds the driving force
    v_d / tau = 0.61 m/s2, so a pedestrian walking straight at a vehicle side is brought to a stop before it
    (with tau = 0.5 s it would not be: v_eq = v_d - tau * A_v = 0.92 m/s)"""
    assert PRM.a2 / PRM.tau_mu < PRM.A_v
    p = ped(p=(0.0, 0.0), v=(0.0, 1.35))
    tr, _ = run(p, lambda t, q: env(vehs=[(np.array([0.0, 8.0]), np.array([0.0, 0.0]), 0.0)]), T=30)
    assert tr[:, 2].max() < 8.0 - 0.9                                  # never touches the parked car's side (w/2 = 0.9)
