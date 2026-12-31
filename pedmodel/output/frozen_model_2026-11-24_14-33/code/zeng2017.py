"""Zeng, Chen, Yu & Wang (2017), Transp. Res. Part C 80, 37-70: hybrid route + social force pedestrian model at a
signalized crosswalk, coded from the paper (Phase 4.1). One simulated pedestrian; everyone else comes from the
environment (replayed tracks, or a synthetic scene in the tests).

Equation numbers refer to the paper. Every point the paper leaves open is a named parameter or rule marked CHOICE and
listed in ZENG_CHOICES.md; defaults are the paper's published values (Table 2 equal-weight column, Appendix A).

  F = F_d + F_ped + F_trail + F_veh + F_boundary (+ F_eps = 0)             (1)
  v(t_k) = v(t_k-1) + F dt;  P(t_k) = P(t_k-1) + v(t_k) dt + 1/2 F dt^2     (2), (3)
"""
import math
from dataclasses import dataclass, field

import numpy as np


@dataclass
class Params:
    # Table 2 (GA, equal weight of distance and angle error)
    A_r: float = 1.28      # m/s2   pedestrian repulsion strength                     (12)
    B_r: float = 1.42      # 1/m    pedestrian repulsion range (ellipse semi-minor b) (12)
    B_rT: float = 0.51     # 1/s    relative time to the conflict point               (12)
    A_fp: float = 0.23     # m/s2   footprint attraction strength                     (32)
    B_fp: float = 0.55     # 1/m    footprint attraction range                        (32)
    A_v: float = 0.86      # m/s2   vehicle repulsion strength                        (41)
    B_v: float = 0.36      # 1/m    vehicle repulsion range                           (41)
    A_br: float = 0.35     # m/s2   crosswalk boundary repulsion (inside)             (42)
    B_br: float = 2.65     # 1/m
    A_ba: float = 0.25     # m/s2   crosswalk boundary attraction (outside)           (42)
    B_ba: float = 0.46     # 1/m
    # Appendix A
    a0: float = 0.0027     # desired speed: waiting time (s)                          (7)
    a1: float = -0.56      # desired speed: density (ped/m2)
    a2: float = 1.35       # desired speed: constant (m/s)
    sd_vd: float = 0.54    # desired speed: error sd                                  (8)
    d0: float = -0.91      # stop/go: t_s = min(t_R, R - t_R)                         (34), Table 7
    d1: float = 2.26       # stop/go: nearest vehicle stopped (1) / moving (0)
    d2: float = -0.12      # stop/go: crosswalk length (m)
    d3: float = -2.82      # stop/go: constant
    d4: float = 0.0        # EXTENSION (cue test, not Zeng): decision after the conflicting through green ended, before P green
    d5: float = 0.0        # EXTENSION (cue test, not Zeng): decision after P green ended, before the conflicting through green
    # EXTENSION (arrival decision test, PROTOCOL 2026-11-24), off by default: the first curb decision of a pedestrian who
    # starts outside the decision zone uses these coefficients (same inputs as d0, d1, d3, d4, d5; d2 shared)
    arr_on: bool = False
    # EXTENSION C2 (Zeng et al. 2014 eq. 18, PROTOCOL "C2 rules"), off by default: after the end of P green, a pedestrian
    # who was on the roadway during P green and still is gets F_S = (sig_A |P - P_exit| + sig_B) e while |v| < v_max
    sig_on: bool = False
    sig_A: float = 0.0     # s^-2 (Nagoya 0.05)
    sig_B: float = 0.0     # m/s2 (Nagoya 0.08)
    d0a: float = 0.0
    d1a: float = 0.0
    d3a: float = 0.0
    d4a: float = 0.0
    d5a: float = 0.0
    e0: float = 0.031      # acceleration choice: T_ttc = T_veh - T_ped               (37), Table 8
    e1: float = -0.46
    vmax_mu: float = 2.33  # maximum speed, mean and sd (m/s)                         Appendix A.4
    vmax_sd: float = 0.67
    # stated in the paper
    dt: float = 0.04       # s, simulation step
    T_fp: float = 2.0      # s, footprint lifetime                                    (19)
    view_r: float = 35.0   # m, visual range
    view_half_deg: float = 60.0  # visual angle 120 deg
    # CHOICES (ZENG_CHOICES.md)
    tau_mu: float = 2.2    # s, relaxation time: Zeng et al. (2014a) Fig. 9(b), mean 2.2 s, sd 0.5 s, drawn per pedestrian
    tau_sd: float = 0.5
    tau_min: float = 0.5
    lam: float = 0.1       # anisotropy lambda in (15), not reported
    ellipse_dt: float = 0.04   # the Delta t inside b (13): the paper's simulation step
    fp_step: float = 0.2   # s, footprint sampling interval in (31)/(32)
    leader_deg: float = 45.0   # a leader moves within this angle of the subject's direction
    decide_dt: float = 1.0     # s, stop/go redrawn this often while waiting on red
    decide_zone: float = 4.0   # m, stop/go decisions start this close to the curb (or when stopped within wait_zone)
    tau_stop: float = 0.5      # s, time constant for stopping at the curb on red (2014a's tau is for speeding up)
    wait_zone: float = 4.0     # m
    dens_r: float = 5.0        # m, radius for the local density in (7)
    vd_min: float = 0.3        # m/s, floor of the desired speed
    vmax_min: float = 1.0      # m/s, floor of the drawn maximum speed
    veh_moving: float = 0.5    # m/s, a vehicle below this counts as stopped (M_veh)
    use_vmax_cap: bool = True  # |v| <= v_max
    ba_cap: float = 2.0        # m, cap on the outside distance in the exp(+B d) pull-back of (42)
    # EXTENSION C4 (not Zeng; PROTOCOL "Step 3 rules"): median decision, off by default. One logit for proceeding:
    # m_const + m_arr*arrival + m_ts*t_s + m_veh*M_veh + m_green*P_green + m_c0*(after X, before P) + m_c1*(after P, before X)
    med_on: bool = False
    m_const: float = 0.0
    m_arr: float = 0.0
    m_ts: float = 0.0
    m_veh: float = 0.0
    m_green: float = 0.0
    m_c0: float = 0.0
    m_c1: float = 0.0
    m_gap: float = 0.0         # step 3b: far-lane gap (s, capped at 10)
    med_stop_pos: float = 2.0  # m before the far refuge edge where a stopping pedestrian stands, walking p0->p1 (s increasing)
    med_stop_neg: float = 2.0  # same, walking p1->p0


@dataclass
class Crosswalk:
    """band frame: s along the centreline from p0, lat to its left; near/far = curb s in walking order"""
    p0: np.ndarray
    d: np.ndarray
    n: np.ndarray
    near: float
    far: float
    half: float
    length: float
    median: tuple = None

    @classmethod
    def from_json(cls, cw, direction):
        p0, p1 = np.array(cw["centreline"][0], float), np.array(cw["centreline"][1], float)
        L = float(np.linalg.norm(p1 - p0)); d = (p1 - p0) / L; n = np.array([-d[1], d[0]])
        a, b = cw["roadway_s"]
        near, far = (a, b) if direction == "p0->p1" else (b, a)
        med = tuple(cw["medians_s"][0]) if cw["medians_s"] else None
        return cls(p0, d, n, near, far, cw["half_width_m"], b - a, med)

    def sl(self, p):
        q = np.asarray(p) - self.p0
        return float(q @ self.d), float(q @ self.n)

    @property
    def sign(self):
        return 1.0 if self.far > self.near else -1.0

    def progress(self, p):
        """metres past the near curb in the walking direction (< 0 = not yet on the roadway)"""
        return (self.sl(p)[0] - self.near) * self.sign


@dataclass
class Env:
    """everything except the subject at one time step (arrays may be empty)"""
    ped_p: np.ndarray            # (N, 2)
    ped_v: np.ndarray            # (N, 2)
    ped_hist: np.ndarray         # (K, N, 2): positions at t - k*fp_step, k = 1..K (NaN when unknown)
    veh_p: np.ndarray            # (M, 2) centre
    veh_v: np.ndarray            # (M, 2)
    veh_hd: np.ndarray           # (M,) radians
    veh_l: np.ndarray
    veh_w: np.ndarray
    veh_id: list
    green: bool                  # pedestrian may go (Zeng: pedestrian green)
    t_red: float                 # s since the pedestrian red began (nan if green)
    R: float                     # s, red duration used in (35)
    stage: str = None            # vehicle signal stage label (only used by the d4/d5 extension)


@dataclass
class Ped:
    p: np.ndarray
    v: np.ndarray
    dest: np.ndarray
    vd_err: float
    vmax: float
    tau: float = 2.2
    tw: float = 0.0
    go: bool = None              # red-light decision while waiting (None = not decided)
    next_decide: float = -1e9
    sig_armed: bool = False      # C2: was on the roadway during P green
    arr: str = None              # arrival test: None (not set) / "pending" (started outside the zone) / "none" / "used"
    acc: dict = field(default_factory=dict)   # vehicle id -> chose to accelerate
    entered: bool = False
    log: list = field(default_factory=list)
    med: str = None              # C4: None (not arrived) / "stop" (decelerating) / "wait" (stopped) / "done"
    med_pt: np.ndarray = None    # C4: standing point on the refuge
    med_next: float = 0.0        # C4: time of the next restart decision


def new_ped(p, v, dest, prm, rng):
    vmax = max(prm.vmax_min, rng.normal(prm.vmax_mu, prm.vmax_sd))
    tau = max(prm.tau_min, rng.normal(prm.tau_mu, prm.tau_sd))
    return Ped(np.array(p, float), np.array(v, float), np.array(dest, float), float(rng.normal(0.0, prm.sd_vd)), float(vmax),
               float(tau))


def _unit(v):
    n = float(np.hypot(v[0], v[1]))
    return (v / n, n) if n > 1e-9 else (np.zeros(2), 0.0)


def _in_view(e, rel, prm):
    dist = float(np.hypot(*rel))
    if dist > prm.view_r or dist < 1e-9:
        return dist <= prm.view_r
    return float(e @ rel) / dist >= math.cos(math.radians(prm.view_half_deg))


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


# ------------------------------------------------------------------ forces
def f_drive(ped, e, vdes, prm):                                   # (5), (39)
    return (vdes * e - ped.v) / ped.tau


def f_peds(ped, e, env, prm):
    """(9)-(17): elliptical repulsion from pedestrians in view that share a conflict point ahead of both"""
    F = np.zeros(2)
    va = ped.v if np.hypot(*ped.v) > 0.1 else e * 0.1
    for pb, vb in zip(env.ped_p, env.ped_v):
        rel = pb - ped.p
        if not np.isfinite(rel).all() or not _in_view(e, rel, prm):
            continue
        spb = float(np.hypot(*vb))
        den = _cross(va, vb)
        if spb < 0.1:                                             # CHOICE: standing beta = conflict at its position
            s = float(rel @ va) / float(va @ va); u = 0.0
            if s <= 0 or abs(_cross(va, rel)) / np.hypot(*va) > 1.0:
                continue
            T = s
        elif abs(den) < 1e-3 * np.hypot(*va) * spb:              # CHOICE: parallel paths
            if float(va @ vb) >= 0:
                continue                                          # same direction: no conflict (leaders: trail force)
            lat = abs(_cross(va, rel)) / np.hypot(*va)
            close = float(rel @ (va - vb)) / max(float((va - vb) @ (va - vb)), 1e-9)
            if lat > 1.0 or close <= 0:
                continue
            T = 0.0                                               # head-on: both reach the meeting point together
        else:
            s = _cross(rel, vb) / den; u = _cross(rel, va) / den  # TTCP_alpha, TTCP_beta  (9), (10)
            if s <= 0 or u <= 0:
                continue                                          # (11): +inf -> no force
            T = abs(s - u)
        dvec = ped.p - pb; y = vb * prm.ellipse_dt                # (13), (14)
        nd, ndy, ny = np.hypot(*dvec), np.hypot(*(dvec - y)), np.hypot(*y)
        if nd < 1e-6 or ndy < 1e-6:
            continue
        b = 0.5 * math.sqrt(max((nd + ndy) ** 2 - ny ** 2, 1e-12))
        g = (dvec / nd + (dvec - y) / ndy)                         # gradient direction of b w.r.t. d
        nvec, _ = _unit(g)
        cphi = -float(e @ dvec) / nd                               # CHOICE: Johansson sign, beta in front -> > 0
        q = 1.0 if cphi >= 0 else 0.0                              # (16)
        w = q * (prm.lam + (1 - prm.lam) * (1 + cphi) / 2)        # (15)
        F += prm.A_r * math.exp(-prm.B_r * b - prm.B_rT * T) * w * nvec
    return F


def f_trail(ped, e, env, prm):
    """(32): attraction to the recent footprints of leaders (pedestrians ahead walking the same way)"""
    F = np.zeros(2)
    if not len(env.ped_p):
        return F
    cl = math.cos(math.radians(prm.leader_deg))
    for j, (pb, vb) in enumerate(zip(env.ped_p, env.ped_v)):
        rel = pb - ped.p
        if not np.isfinite(rel).all() or not _in_view(e, rel, prm):
            continue
        ub, sb = _unit(vb)
        if sb < 0.3 or float(ub @ e) < cl or float(rel @ e) <= 0:
            continue
        for k in range(env.ped_hist.shape[0]):
            fp = env.ped_hist[k, j]
            if not np.isfinite(fp).all():
                continue
            r = fp - ped.p; dist = float(np.hypot(*r))
            if dist < 1e-6:
                continue
            F += prm.fp_step * prm.A_fp * math.exp(-prm.B_fp * dist - (k + 1) * prm.fp_step / prm.T_fp) * r / dist
    return F


def nearest_on_rect(p, c, hd, l, w):
    """nearest point of an oriented rectangle to p; inside -> nearest point on its boundary"""
    ch, sh = math.cos(hd), math.sin(hd)
    q = p - c; lx, ly = q[0] * ch + q[1] * sh, -q[0] * sh + q[1] * ch
    hx, hy = l / 2, w / 2
    nx, ny = min(max(lx, -hx), hx), min(max(ly, -hy), hy)
    inside = abs(lx) < hx and abs(ly) < hy
    if inside:
        if hx - abs(lx) < hy - abs(ly):
            nx = math.copysign(hx, lx)
        else:
            ny = math.copysign(hy, ly)
    return c + np.array([nx * ch - ny * sh, nx * sh + ny * ch]), inside


def f_veh(ped, e, env, prm):
    """(41): composite rectangle field; only when the pedestrian moves toward the vehicle"""
    F = np.zeros(2)
    for c, hd, l, w in zip(env.veh_p, env.veh_hd, env.veh_l, env.veh_w):
        if not np.isfinite(c).all():
            continue
        pv, inside = nearest_on_rect(ped.p, c, hd, l, w)
        rel = pv - ped.p
        if not _in_view(e, rel, prm) and not inside:
            continue
        nva, dist = _unit(ped.p - pv)
        if inside:
            nva = -nva; dist = 0.0
        if dist == 0.0 and not inside:
            continue
        if float(ped.v @ (-nva)) > 0:                              # v_alpha . n_alphaV > 0
            F += prm.A_v * math.exp(-prm.B_v * dist) * nva
    return F


def f_boundary(ped, cw, prm):
    """(42): repulsion from the band edges inside, attraction back from outside (as printed), on the roadway only"""
    s, lat = cw.sl(ped.p)
    lo, hi = min(cw.near, cw.far) - 0.5, max(cw.near, cw.far) + 0.5
    if not lo <= s <= hi:
        return np.zeros(2)
    if abs(lat) <= cw.half:
        dist = cw.half - abs(lat); nb = -math.copysign(1.0, lat) * cw.n
        return prm.A_br * math.exp(-prm.B_br * dist) * nb
    if not ped.entered:
        return np.zeros(2)                                        # CHOICE: pull-back only while crossing
    dist = min(abs(lat) - cw.half, prm.ba_cap); nb = -math.copysign(1.0, lat) * cw.n   # CHOICE: exp(+B d) capped
    return prm.A_ba * math.exp(prm.B_ba * dist) * nb


# ------------------------------------------------------------------ decisions
def _logistic(x):
    x = min(max(x, -700.0), 700.0)
    return 1.0 / (1.0 + math.exp(-x))


def p_go(env, prm, cw, m_veh, arrival=False):                      # (33)-(35)
    tR = env.t_red if np.isfinite(env.t_red) else 0.0
    ts = min(tR, max(env.R - tR, 0.0))
    if arrival:                                                    # arrival decision test extension (prm.arr_on)
        V = prm.d0a * ts + prm.d1a * m_veh + prm.d2 * cw.length + prm.d3a
        V += prm.d4a * (env.stage == "after X, before P") + prm.d5a * (env.stage == "after P, before X")
        return _logistic(V)
    V = prm.d0 * ts + prm.d1 * m_veh + prm.d2 * cw.length + prm.d3
    V += prm.d4 * (env.stage == "after X, before P") + prm.d5 * (env.stage == "after P, before X")   # 0 in Zeng's model
    return _logistic(V)


def p_med(env, prm, m_veh, arrival, cw=None):
    """C4 extension: probability of proceeding on the median (continue at arrival / restart while waiting).
    m_gap (step 3b): far-lane gap from median_gap.far_lane_gap, the same function as in the fit"""
    green = bool(env.green)
    tR = env.t_red if (np.isfinite(env.t_red) and not green) else 0.0
    ts = min(tR, max(env.R - tR, 0.0))
    V = (prm.m_const + prm.m_arr * arrival + prm.m_ts * ts + prm.m_veh * m_veh + prm.m_green * green
         + prm.m_c0 * (env.stage == "after X, before P") + prm.m_c1 * (env.stage == "after P, before X"))
    if prm.m_gap:
        from median_gap import far_lane_gap
        V += prm.m_gap * far_lane_gap(env.veh_p, env.veh_v, cw)
    return _logistic(V)


def median_edges(cw):
    """(near edge, far edge) of the refuge in s, in the walking direction"""
    a, b = cw.median
    return (a, b) if cw.sign > 0 else (b, a)


def p_acc(t_ttc, prm):                                             # (36)-(38)
    return _logistic(prm.e0 * t_ttc + prm.e1)


def nearest_vehicle_stopped(ped, env, prm):
    if not len(env.veh_p):
        return 0
    dd = np.hypot(*(env.veh_p - ped.p).T)
    ok = np.isfinite(dd) & (dd <= prm.view_r)
    if not ok.any():
        return 0
    j = int(np.nanargmin(np.where(ok, dd, np.nan)))
    return int(np.hypot(*env.veh_v[j]) < prm.veh_moving)


def vehicle_conflict(ped, e, env, prm):
    """first approaching vehicle in view with a conflict point ahead of both: (id, T_veh, T_ped)"""
    best = None; sp = max(float(np.hypot(*ped.v)), 0.5); va = e * sp
    for vid, c, vv in zip(env.veh_id, env.veh_p, env.veh_v):
        if not np.isfinite(c).all() or np.hypot(*vv) < 1.0 or not _in_view(e, c - ped.p, prm):
            continue
        den = _cross(va, vv)
        if abs(den) < 1e-6:
            continue
        rel = c - ped.p
        tp = _cross(rel, vv) / den; tv = _cross(rel, va) / den
        if tp > 0 and tv > 0 and (best is None or tv < best[1]):
            best = (vid, tv, tp)
    return best


# ------------------------------------------------------------------ one step
def step(ped, env, cw, prm, rng, t):
    """advance the subject by prm.dt; returns a dict of what drove the step"""
    to_dest = ped.dest - ped.p; e, dist = _unit(to_dest)
    prog = cw.progress(ped.p)
    if prog >= 0:
        ped.entered = True
    near_n = 0
    if len(env.ped_p):
        dd = np.hypot(*(env.ped_p - ped.p).T); near_n = int(np.sum(np.isfinite(dd) & (dd <= prm.dens_r)))
    rho = near_n / (math.pi * prm.dens_r ** 2)
    vd = min(max(prm.a0 * ped.tw + prm.a1 * rho + prm.a2 + ped.vd_err, prm.vd_min), ped.vmax)   # (7)
    state = "cross"
    if not ped.entered:
        sp = float(np.hypot(*ped.v))
        if sp < 0.3:
            ped.tw += prm.dt
        if ped.arr is None:                                        # arrival test: was the start outside the zone?
            ped.arr = "pending" if (prm.arr_on and prog <= -prm.decide_zone) else "none"
        if env.green:
            ped.go = True
        elif ped.go is not True and (prog > -prm.decide_zone or (sp < 0.3 and prog > -prm.wait_zone)):
            if t >= ped.next_decide:
                first = ped.arr == "pending"
                ped.go = bool(rng.random() < p_go(env, prm, cw, nearest_vehicle_stopped(ped, env, prm), first))
                ped.next_decide = t + prm.decide_dt
                if first:
                    ped.arr = "used"
        if ped.go is False:                                       # wait at the curb line
            state = "wait"
            wait_pt = ped.p + (-prog - 0.3) * cw.sign * cw.d       # 0.3 m short of the curb, same lateral
            e_w, dw = _unit(wait_pt - ped.p)
            vdes = 0.0 if dw < 0.3 else min(vd, dw / prm.tau_stop)
            Fd = ((e_w if dw >= 0.3 else e) * vdes - ped.v) / prm.tau_stop
        else:
            state = "approach"
    if prm.med_on and cw.median and ped.entered and ped.med != "done":     # C4 extension (off by default)
        ne, fe = median_edges(cw); s_now, l_now = cw.sl(ped.p)
        if ped.med is None and (s_now - ne) * cw.sign >= 0:                # arrival on the refuge: one continue/stop decision
            if (s_now - fe) * cw.sign >= 0 or rng.random() < p_med(env, prm, nearest_vehicle_stopped(ped, env, prm), 1, cw):
                ped.med = "done"
            else:
                sd = prm.med_stop_pos if cw.sign > 0 else prm.med_stop_neg
                s_stop = fe - sd * cw.sign
                if (s_stop - s_now) * cw.sign < 0:
                    s_stop = s_now
                ped.med_pt = cw.p0 + cw.d * s_stop + cw.n * float(np.clip(l_now, -cw.half, cw.half))
                ped.med = "stop"
        if ped.med == "stop" and float(np.hypot(*ped.v)) < 0.3:            # stopped: first restart decision 1 s later
            ped.med = "wait"; ped.med_next = t + prm.decide_dt
        if ped.med == "wait" and t >= ped.med_next - 1e-9:
            if rng.random() < p_med(env, prm, nearest_vehicle_stopped(ped, env, prm), 0, cw):
                ped.med = "done"
            else:
                ped.med_next += prm.decide_dt
        if ped.med in ("stop", "wait"):
            state = "wait"
            e_w, dw = _unit(ped.med_pt - ped.p)
            vdes = 0.0 if dw < 0.3 else min(vd, dw / prm.tau_stop)
            Fd = ((e_w if dw >= 0.3 else e) * vdes - ped.v) / prm.tau_stop
    conf = None
    if state != "wait":
        conf = vehicle_conflict(ped, e, env, prm)
        use_max = False
        if conf is not None:
            vid, tv, tp = conf
            if vid not in ped.acc:
                ped.acc[vid] = bool(rng.random() < p_acc(tv - tp, prm))
            use_max = ped.acc[vid]
        Fd = f_drive(ped, e, ped.vmax if use_max else vd, prm)
    Fp = f_peds(ped, e, env, prm); Ft = f_trail(ped, e, env, prm)
    Fv = f_veh(ped, e, env, prm); Fb = f_boundary(ped, cw, prm)
    F = Fd + Fp + Ft + Fv + Fb
    Fs = None
    if prm.sig_on and ped.entered:                                 # C2 extension (off by default)
        on_road = 0.0 <= cw.progress(ped.p) <= cw.length
        if on_road and env.green:
            ped.sig_armed = True
        if on_road and ped.sig_armed and not env.green and float(np.hypot(*ped.v)) < ped.vmax:
            p_exit = cw.p0 + cw.d * cw.far + cw.n * cw.sl(ped.dest)[1]
            e_x, dx = _unit(p_exit - ped.p)
            Fs = (prm.sig_A * dx + prm.sig_B) * e_x
            F = F + Fs
    v = ped.v + F * prm.dt                                         # (2)
    if prm.use_vmax_cap:
        u, s_ = _unit(v)
        if s_ > ped.vmax:
            v = u * ped.vmax
    ped.p = ped.p + v * prm.dt + 0.5 * F * prm.dt ** 2             # (3)
    ped.v = v
    return {"state": state, "vd": vd, "F": F, "Fd": Fd, "Fp": Fp, "Ft": Ft, "Fv": Fv, "Fb": Fb, "Fs": Fs, "conf": conf}
