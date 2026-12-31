"""C2 (Zeng 2014 eq. 18) checks: force size and direction, clearance-only arming, v_max switch, off by default."""
import os
import sys
from dataclasses import replace

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zeng2017 as Z  # noqa: E402
from test_zeng2017 import CW, PRM, env, ped  # noqa: E402

ON = replace(PRM, sig_on=True, sig_A=0.05, sig_B=0.08)


def _fs(p, prm, greens, v=(0.0, 1.2), vmax=2.33):
    q = ped(p=p, v=v, vmax=vmax); q.entered = True; q.go = True
    info = None
    for g in greens:
        q.p = np.array(p, float); q.v = np.array(v, float)          # same state each step: only the arming carries over
        info = Z.step(q, env(green=g, t_red=float("nan") if g else 1.0), CW, prm, np.random.default_rng(0), 0.0)
    return info["Fs"]


def test_force_after_p_green_ends():
    fs = _fs((0.0, 12.5), ON, [True, False])                          # 10 m on the roadway; far curb at s = 32.5
    assert fs is not None and abs(np.hypot(*fs) - (0.05 * 20.0 + 0.08)) < 1e-9 and fs[1] > 0 and abs(fs[0]) < 1e-9


def test_no_force_without_p_green_on_roadway():
    assert _fs((0.0, 12.5), ON, [False, False]) is None              # entered outside P green: clearance only


def test_no_force_during_green_or_at_vmax_or_off():
    assert _fs((0.0, 12.5), ON, [True, True]) is None
    assert _fs((0.0, 12.5), ON, [True, False], v=(0.0, 2.4), vmax=2.33) is None
    assert _fs((0.0, 12.5), PRM, [True, False]) is None


if __name__ == "__main__":
    test_force_after_p_green_ends(); test_no_force_without_p_green_on_roadway(); test_no_force_during_green_or_at_vmax_or_off()
    print("C2 checks pass")
