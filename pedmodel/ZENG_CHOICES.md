# Zeng et al. (2017): implementation choices (Phase 4)

Code: `zeng2017.py` (model), `replay.py` (harness), `test_zeng2017.py` (behavior tests). Equation numbers are the
paper's. Defaults are the paper's published values: Table 2 (GA, equal weight of distance and angle error) and
Appendix A (desired speed, stop/go, acceleration, maximum speed). Everything below is a point the paper does not fix;
each is a named parameter so it can be varied or calibrated in Phase 5.

## Values taken from elsewhere

| Item | Value | Source / reason |
|---|---|---|
| Relaxation time tau (5) | per pedestrian, N(2.2, 0.5) s, floor 0.5 | 2017 cites Zeng et al. (2014a) for tau; 2014a Fig. 9(b): mean 2.2 s, sd 0.5 s |
| Anisotropy lambda (15) | 0.1 | not reported; common social force value (Johansson et al. 2007 range) |

## Choices

| # | Point left open | Choice | Note |
|---|---|---|---|
| 1 | Route plan (4.3): grid shortest path with density cost | Not used. Desired direction = straight to the destination | One crosswalk, one pedestrian; detours come from the forces. Revisit if replay shows systematic detours |
| 2 | Destination | Recorded position 2 s after the far-curb exit | Keeps the recorded exit side and lateral position |
| 3 | Start of the simulation | Later of: 30 s before curb entry, last time >= 5 m before the curb, track start; initial state = recorded position and velocity | Covers the approach and the wait |
| 4 | Delta t inside the ellipse b (13) | 0.04 s (the paper's simulation step, as written) | Makes the ellipse almost a circle; sensitivity: 0.5 s |
| 5 | Sign of cos(phi) (17) | Johansson convention: cos(phi) = -e . d/|d|, so a pedestrian in front gives q = 1 | As printed, (17) with d = P_alpha - P_beta would weight pedestrians behind |
| 6 | Conflict point when paths are parallel or the other stands | Head-on within 1 m laterally: T = 0. Same direction: no repulsion (the footprint force handles leaders). Standing pedestrian within 1 m of the path: conflict at its position | (9)-(11) have no intersection for parallel lines |
| 7 | Leaders for the footprint force (4.5) | Ahead, in view, moving > 0.3 m/s within 45 deg of the subject's direction | "pedestrians ahead with the same moving direction" |
| 8 | Footprint discretization (31), (32) | Past positions every 0.2 s over T = 2 s, weighted by 0.2 s | Delta t in (31) is the discretization interval |
| 9 | Vehicle force scope (41) | Every vehicle whose nearest rectangle point is in the visual range (35 m, 120 deg); moving or stopped | Stopped vehicles in the crosswalk act as obstacles |
| 10 | Boundary force (42) | Band edges at the crosswalk half-width (assumed 2.5 m), only while on the roadway (+-0.5 m); outside term as printed, exp(+B d), but only after the pedestrian has entered and with the outside distance capped at 2 m (max 0.63 m/s2) | The velocity condition in the text is not in (42). Uncapped, exp(+B d) diverged in replay (a pedestrian a few metres outside is thrown back and forth with growing force) |
| 11 | Fluctuation F_eps (1) | 0 | Phase 4 plan |
| 12 | Desired speed (7) | e drawn once per pedestrian; t_w = time spent below 0.3 m/s before entering; rho = pedestrians within 5 m / (pi 25 m2); clipped to [0.3 m/s, v_max] | Units of rho not stated (taken as ped/m2) |
| 13 | Pedestrian green / red | ASSUMED: green = both parallel through phases green (north: 4 and 8) | Walk timing unknown (PROTOCOL.md 2026-11-22) |
| 14 | R in (35) (red duration) | Median red length of the development timeline (north: computed by `replay.py`, cached in `_cache_archive/red_median_north.json`) | Beijing had fixed time; here no countdown during red, so the remaining red is not given to the pedestrian |
| 15 | t_R in (35) | Time since the parallel through green ended | |
| 16 | M_veh (34) | Nearest vehicle within 35 m: stopped if slower than 0.5 m/s | |
| 17 | Stop/go decision timing | Drawn when within 4 m of the curb (or standing within 4 m), redrawn every 1 s while waiting on red; a "go" is final | The paper does not say when the logit is applied. Per-second redraws make the cumulative go probability depend on waiting time |
| 18 | Executing a stop on red | Walk to 0.3 m short of the curb and stop with a 0.5 s time constant | With tau = 2.2 s the driving force cannot stop a walker at the curb (2014a's tau was estimated from speeding up) |
| 19 | Acceleration choice (36)-(38) | Drawn once per vehicle when it first has a conflict point ahead of both (straight-line projection, vehicle > 1 m/s, in view); kept until that vehicle no longer conflicts | |
| 20 | Deceleration branch | Driving force unchanged; the vehicle force (41) does the slowing | The paper only modifies the driving force for "accelerate" (39) |
| 21 | Speed cap | abs(v) <= v_max | Common in social force codes; not stated |
| 22 | Integration (3) | As printed: P += v(t_k) dt + F dt^2 / 2 with the updated v | |

## Properties found by the tests (published values)

- Pedestrian repulsion against an opposite pedestrian who does not react is weak and nearly radial: the subject slows
  (1.35 to about 1.0-1.1 m/s) but sidesteps less than 0.05 m (`test_head_on_pedestrian_slows_the_subject`). In
  replay the other pedestrian follows its recorded path, so this mainly matters in fully simulated crowds (Phase 8).
- With tau = 2.2 s the vehicle force at contact (0.86 m/s2) exceeds v_d / tau (0.61 m/s2): a pedestrian walking at a
  vehicle side stops before touching it. With tau = 0.5 s it would not.
- Zeng's Case 4 (turning vehicle crossing ahead): the pedestrian slows (1.35 to about 1.1 m/s) and keeps its distance.

## Phase 5 step 2 choices (2026-11-23; PROTOCOL.md "Step 2 rules" and amendment)

| # | Point | Choice | Reason |
|---|---|---|---|
| 23 | Start for walking calibration and scoring | The recorded curb entry: interpolated position, velocity = backward difference over 0.5 s, already entered and decided to go; scene from T_fp earlier so leaders' footprints exist; stop 1 m past the far curb or after 60 s | Walking is scored without the curb model |
| 24 | Step of the force objective (46)-(50) | h = 1.0 s (25 model steps) from the recorded position and velocity, start points every 1 s on the roadway | Zeng predicts one 0.04 s video step; at 10 Hz LiDAR a force of 1 m/s2 moves the pedestrian 1.5 cm in one 0.1 s step, below the position noise |
| 25 | Denominator of (46) | max(d_obs, 0.3 m) | Standing or yielding pedestrians (d_obs near 0) would dominate the relative error |
| 26 | Angle error (49) when the observed step is < 0.1 m | Left out of the mean (counted) | Direction undefined |
| 27 | Desired speed in the force objective | The person's own median speed on vehicle-free roadway samples (>= 2 s), else the local eq. 7 mean | One-step objectives need the person's desired speed; a drawn one adds noise unrelated to the forces |
| 28 | Random draws in the force objective | tau, v_max and the acceleration choice drawn with a seed fixed per start point, identical for every parameter set | Deterministic objective for NSGA-II (common random numbers) |
| 29 | tau distribution | Normal with the local mean and sd (floored at tau_min = 0.5 s), as in 2014a | The local fits are right-skewed (median below the mean); the form is kept, noted as a limitation |
| 30 | NSGA-II budget | Population 40, 30 generations, about 3,000 start points per fold (seeded sample of crossings), published Table 2 values in the first population | Zeng used 500 x 1000 on one site video; full budget is not affordable with the replay at this size |
| 31 | Short-horizon score at h not a multiple of 0.04 s | Simulated position interpolated between steps at exactly h (`score_walk.py`) | h = 0.5 s was rounded to 12 steps (0.48 s) |
| 32 | Information used in the held-out short-horizon score | Three conditions: fit conditions (own speed, averaged start, recorded destination); t0 (training-fold eq. 7 mean, start from samples whose smoothing window ends by t0); t0dest (t0 + destination straight across, 2 m past the far curb) | Separates the forces from the information given; surrounding traffic is replayed in all three, so none is a warning-system forecast |
| 33 | Start from information at t0 | Latest sample i with t[i+2] <= t0, extrapolated with the backward velocity | 35 % of track intervals are 0.2 s; a fixed lag let later samples in |
