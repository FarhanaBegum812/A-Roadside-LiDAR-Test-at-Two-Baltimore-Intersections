"""Far-lane gap for the median decision (PROTOCOL "Step 3b rules", written before any gap value was computed).

g = earliest time a moving vehicle (speed > V_MIN), projected at constant velocity from its centre, enters the far-lane
part of the crosswalk (far refuge edge to far curb; lateral within half-width + MARGIN); 0 if already inside; capped
at HORIZON (also HORIZON when none enters). Used by calibrate_median.py (fit) and zeng2017.step (simulation).
"""
import numpy as np

HORIZON = 10.0   # s
MARGIN = 1.0     # m, vehicle half-width added to the band
V_MIN = 1.5      # m/s, moving vehicle (speed only)


def far_lane_gap(veh_p, veh_v, cw, horizon=HORIZON, margin=MARGIN, v_min=V_MIN):
    if veh_p is None or not len(veh_p):
        return horizon
    a, b = cw.median
    fe = b if cw.sign > 0 else a                       # far refuge edge in the walking direction
    s_lo, s_hi = sorted((fe, cw.far)); l_lo, l_hi = -cw.half - margin, cw.half + margin
    P = np.asarray(veh_p, float); V = np.asarray(veh_v, float)
    ok = np.isfinite(P).all(1) & np.isfinite(V).all(1) & (np.hypot(V[:, 0], V[:, 1]) > v_min)
    if not ok.any():
        return horizon
    Q = P[ok] - cw.p0; W = V[ok]
    s, l = Q @ cw.d, Q @ cw.n; vs, vl = W @ cw.d, W @ cw.n
    t0 = np.zeros(len(s)); t1 = np.full(len(s), np.inf)
    for x, v, lo, hi in ((s, vs, s_lo, s_hi), (l, vl, l_lo, l_hi)):             # slab method, per axis
        with np.errstate(divide="ignore", invalid="ignore"):
            ta, tb = (lo - x) / v, (hi - x) / v
        enter, leave = np.minimum(ta, tb), np.maximum(ta, tb)
        still = np.abs(v) < 1e-9                       # no motion on this axis: inside for ever, or never
        inside = (x >= lo) & (x <= hi)
        enter = np.where(still, np.where(inside, -np.inf, np.inf), enter)
        leave = np.where(still, np.where(inside, np.inf, -np.inf), leave)
        t0 = np.maximum(t0, enter); t1 = np.minimum(t1, leave)
    hit = (t1 >= t0) & (t1 >= 0)
    if not hit.any():
        return horizon
    return float(min(max(t0[hit].min(), 0.0), horizon))
