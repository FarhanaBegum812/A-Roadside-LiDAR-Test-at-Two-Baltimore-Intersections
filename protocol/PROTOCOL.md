# Pedestrian behavior model: protocol decisions

Site: Hillen Rd & Cold Spring Ln (LiDAR SENSOR_LIVE_ID). Base model: Zeng et al. (2017), Transp. Res. Part C 80, 37-70.
Comparisons C1 (parameter transfer), C2 (+ Zeng 2014 clearance signal force), C3 (conditional: geometric occlusion).

## Data roles (decided 2026-11-06, before any crossing analysis)

| Data | Role |
|---|---|
| All LiDAR recorded up to and including 2026-11-05 (6.75 h: Oct 14, Oct 16, Nov 5) | Development / pilot only |
| Final locked test | Recording days or archive months chosen **by date** and written here **before** they are opened |

Rules:
- No final-test result may come from data listed as development.
- Locked test periods are added to this file before anyone looks at them; once listed they are not used for fitting,
  model selection or tuning.
- Development decisions use grouped cross-validation by day; each fold is fitted separately.

### Data roles, updated 2026-11-21 (CAV archive delivered; before any pedestrian analysis of the archive)

| Data | Role | Status |
|---|---|---|
| 2026 live recordings up to and including 2026-11-05 (6.75 h) | Pilot (method development: crosswalk geometry, extraction rules) | Used 2026-11-06..09 |
| Nov + Dec 2025 archive, sensor SENSOR_A_ID (the archive folder, 61 days) | **Development**: descriptive analysis, model fitting, model selection, grouped CV by day | Opened from 2026-11-21 |
| January 2026 vendor export (Desktop/"Lidar Data_Processed", all days delivered) | **Locked test 1** | Not opened for pedestrians |
| June 1-10, 2026 (CAV team's first subset; not delivered yet) | **Locked test 2** (different season) | Not delivered |
| 2026 live recordings after 2026-11-05 (`2026-11-06 12-44.csv`, `12-50.csv`, `2026-11-06 15-46.csv`) | **Reserve test** (same sensor as the twin, SENSOR_LIVE_ID) | Not opened for pedestrians |
| Rest of the CAV offer (Feb 1-23, 2026 etc.) | No role yet: decide here before opening | - |

Locked test periods: **January 2026 (all days), June 1-10 2026, 2026 live recordings after 2026-11-05.**

Already done with January before this decision (for the Sensors/TRB paper, vehicles only; no pedestrian crossing
analysis): format and lat/lon check, sensor pose and clock check on Jan 15 (`paper/january_pilot.py`), monthly vehicle
traffic profile and a 10:00-14:00 vehicle drift conversion (`paper/january_convert.py`). Nothing from these touches
crossing, waiting, speed or PET of pedestrians. From now on January is opened for the pedestrian model only to run the
frozen model once (Phase 7), apart from format-only conversion checks that print no pedestrian statistics.

The archive is a different sensor (SENSOR_A_ID) and pose from the live twin (SENSOR_LIVE_ID): it gets its own lane-based
calibration (median of the daily fits in `livetwin/paper/results/drift_archive.md`: rot 0.0 deg, dx -2.75 m,
dy 3.25 m) and its own crosswalk refit (`crosswalks_archive.py`), from development data only.

## Crosswalk geometry (2026-11-06)

The road map (xodr) has no crosswalk objects. The crosswalks painted on the twin's road mesh are offset from where
LiDAR pedestrians actually cross (north-east 4.3 m, east 5.7 m, south 2.8-9 m; found 2026-11-06 in the camera/twin
mismatch check), so the mesh cannot define them. Working definition (`crosswalks.py`, Nov 5 session):

- Centreline: main axis of **walking** pedestrians (0.5-3 m/s) inside each crosswalk's box from
  `livetwin/_check/crosswalk_lines.py`. Standing pedestrians are left out: they cluster at the corners and had tilted
  the west line by 17 deg (north, south, east moved < 1 deg).
- Curbs: where **moving** vehicles (> 2 m/s) are detected within 1 m of the centreline (>= 20 per 0.5 m bin). The road
  map can't be used: its lanes leave out parts of these crossings and sit ~1 m off the LiDAR. Vehicle-free stretches
  >= 3 m between the curbs are recorded as medians (refuges); north, south and west have one.
- Band: centreline +-2.5 m, ends 2.5 m beyond each curb. Width is an assumption (sensitivity: +-1.5 / +-3.5 m).
- Crossings outside all bands are kept and listed (`outside_roadway.csv`), never dropped.

### Archive crosswalks (2026-11-21, `crosswalks_archive.py`, development data only)

Same method on a sample of the Nov-Dec 2025 archive (every 3rd day, 07:00-19:00) in the archive calibration, with
one change: a 0.5 m bin counts as roadway when it holds >= 1 % of the busy-bin level (95th percentile of non-empty
bins) instead of >= 20 vehicles. The fixed count was set on 6.75 h; on weeks of data the thin tail of stray
detections past the curb (< 0.5 % of the busy level) passed it and pushed the south and east curbs 12-20 m out.
Medians = interior runs >= 3 m below the same threshold. Result (`crosswalks_archive.md`): lengths north 32.0,
south 31.0, west 28.0, east 27.5 m (live-sensor fit 31.5 / 31.0 / 26.5 / 26.0); Nov and Dec fitted separately agree
within 0.2 deg and 0.2 m. Medians on north, south, west; the east median (9.5-12.5 m) is found in December only and
is treated as uncertain.

### Event days

Hughes Stadium (Morgan State) is on Hillen Rd. Crowd crossings on game or event days are not everyday behavior.
Days with outlying pedestrian volume are flagged from the data (rule written before looking at behavior: complete
crossings > 3 x the median of the same weekday) and checked against the public event schedule. Flagged days are
analysed separately and left out of the main calibration; they are not deleted.

Amendment 2026-11-21 (development data, after the extraction run, before any model fitting): the day rule flagged
no day (Nov 1 = 2.8 x). Event crowds last a few hours, so the flag is per **hour**: complete crossings > 3 x the
median of the same weekday and hour and >= 30. It flags Nov 1 11-15 h (cause unknown; no home game), Nov 7 22 h
(after the 19:00 home game), Nov 22 14 h (home game), Nov 4 21 h, Nov 14 21 h, Nov 16 20 h, Dec 19 8 h. Dec 19
(fall commencement, Hill Field House, 10:00) is flagged as a whole day from the public schedule. These hours are
excluded from the main calibration and kept as a separate subset.

Academic calendar: Thanksgiving break (Nov 26-30) and winter break (from about Dec 20) carry 5-15 x fewer crossings
than term weekdays. "term / break" is recorded as a covariate; grouped CV folds are stratified so every fold holds
term and break days.

## Phase 3 revision (2026-11-22, development data only)

An external review of Phase 3 v1 found, and checks confirmed: (1) "before parallel green" mixed two parts of the cycle
(after the conflicting through green vs after the parallel green); (2) 86 pairs of companions share a crosswalk and
entry time, so a timestamp key gave both the same trajectory, and a rounding mismatch dropped 2 crossings; (3) the entry
/ exit times of the crossing rule are about 1.9 m onto the roadway / before the far curb (about 1.2 s late / early);
(4) "on the roadway when the green ended" included people on the median; (5) median stops were summed, not continuous,
and the restart was read about 1.8 s late; (6) one denominator was wrong in the write-up. Phase 3 v2 fixes all six
(`ped_tracks_archive.py`, `phase3_behavior.py` v2): episode ids, physical curb times, cycle-position labels, position
at signal changes, continuous median stops, vehicle movement per pass. `ped_crossings.py` is unchanged; the curb
times are computed from the person tracks in the companion script.

### Pre-specified question for the locked test (written 2026-11-22, before January is opened for pedestrians)

C4 (median / two-stage) is kept in the comparisons. Question: does modelling the departure from the curb and the
departure from the median as two separate decisions predict, better than one crossing decision, **when the pedestrian
enters each conflict area** (the near lanes and the far lanes of the north crosswalk) relative to the vehicle signal,
and the **vehicle movement** (through / left / right) in that area at that time? Primary crosswalk: north. The exact
error measure and the acceptance limit are written here before Phase 6 testing; January is run once (Phase 7).

## Phase 5 calibration plan (written 2026-11-23, before any fitting)

Development data only (Nov-Dec 2025), north crosswalk, event hours and Dec 19 excluded. Folds: 5 groups of whole days,
stratified by period (`folds.py`, `_cache_archive/folds.json`, seed 2026); every comparison uses the same episodes,
folds and seeds. Fitted to pedestrian timing, path and speed only; PET (simulated close passes) is a diagnostic after
the parameters are frozen, never a calibration target (the replay is one way: recorded drivers cannot react to a
simulated pedestrian). Order:

1. Curb decision: Zeng's stop/go logit (34)-(35) refitted by maximum likelihood on the decisions the simulator makes
   (every 1 s from 4 m before the curb while the parallel green is off, using the signal and the traffic visible
   then; people still waiting at the green are kept, censored at green). C1 = same rule and inputs, Beijing vs
   local parameters. Extra signal-stage or traffic cues are a separate, later change.
2. Walking and vehicle response: simulations start at the recorded curb entry (time, position, velocity). Desired
   speed and relaxation from unobstructed crossings, then the interaction forces (NSGA-II on Zeng's distance and
   angle errors) on crossings with vehicle encounters.
3. C4: the locally calibrated model vs the same model plus a median departure decision, scored separately on recorded
   two-stage and one-stage crossers (far-lane entry time after curb entry).

After model selection: PET by vehicle movement, with incomplete simulations reported separately.

### Step 2 rules (written 2026-11-23, after step 1, before any walking or interaction fit)

Crossings: north, development, event hours out, both physical curb crossings seen, side entries out (counted).
**One-stage** crossings (longest continuous median stop < 1 s) are the fitting set; two-stage crossings have no median
decision in the base model and are scored separately (step 3).
- **Encounter**: while the pedestrian is on the roadway (curb entry to far-curb exit), some vehicle footprint comes
  within 5 m of the pedestrian, or a moving vehicle within 10 m (moving = the Phase 3 rule: speed and net movement
  > 1.5 m/s; distances to the footprint). **Unobstructed** = no encounter.
- **Desired speed** (eq. 7, refitted by least squares, folds as above): observed desired speed = median speed from
  2 m past the near curb to 2 m before the far curb, unobstructed one-stage crossings; t_w = time below 0.3 m/s within
  4 m of the curb before entry; rho = mean number of other pedestrians within 5 m on the roadway / (pi 25 m2);
  sd of the error term = residual sd.
- **Relaxation time tau** only from crossings that show an acceleration: standing (< 0.3 m/s) within 4 m of the curb
  before entry, unobstructed crossing and no moving vehicle within 10 m from the start of walking to the entry. Fit
  v(t) = v_d - (v_d - v_0) exp(-(t - t_0) / tau) (t_0 = last sample below 0.3 m/s, v_0 = speed then; v_d and tau free,
  tau in [0.1, 10] s) on t_0 .. min(t_0 + 8 s, far-curb exit - 1 s), at least 3 s. The per-fold mean and sd of the
  converged fits replace N(2.2, 0.5).
- **Interaction forces**: NSGA-II on Zeng's relative distance error (46)-(48) and relative angle error (49)-(50), the 11
  parameters of his Table 1 within his Table 1 ranges, on one-stage encounter crossings. Zeng predicts one 0.04 s video
  step from the observed position; the LiDAR is 10 Hz, and over one 0.1 s step a force of 1 m/s2 moves the pedestrian
  1.5 cm, below the position noise. CHOICE: the step is h = 1.0 s (the model run at dt = 0.04 s from the recorded
  position and velocity, everyone else replayed), start points every 1.0 s from the curb entry to h before the
  far-curb exit; starting velocity = backward difference over 0.5 s (no look-ahead); desired speed for the run = the
  person's own median speed on unobstructed roadway samples (>= 2 s of them), else the local eq. 7 mean; random draws
  (tau, v_max, acceleration choice) fixed per start point, the same for every parameter set. The selected solution is
  the equal-weight point (w_d = w_a = 0.5), as in Zeng. h = 0.5 s and 2.0 s are run on the selected solution as a
  sensitivity check only.
- **Scoring** (held-out folds): every crossing is simulated from its recorded curb entry (time, position, backward
  velocity), already on the crosswalk and decided to go, until 1 m past the far curb or 60 s: curb-to-curb time error,
  far-lane entry time error, position RMSE, speed RMSE, unobstructed and encounter crossings separately, one-stage
  and two-stage separately. Comparison: Beijing walking + Beijing forces; local walking (eq. 7 + tau) + Beijing forces;
  local walking + fitted forces. Same crossings (the 1,328 replay sample) and seeds as step 1.

Amendment (2026-11-23, after counting crossings and vehicle distances, before looking at any speed or tau value):
at the north crosswalk vehicles queue beside the crosswalk and half of the one-stage crossings have a moving vehicle
within 5 m at some point, so the crossing-level rule leaves 132 of 4,453 one-stage crossings "unobstructed" and 19
tau fits. The distances stay; the unit changes from the whole crossing to the samples used. Desired speed = median
speed on the roadway samples (2 m past the near curb to 2 m before the far curb) with no footprint within 5 m and no
moving vehicle within 10 m, crossings with >= 2 s of such samples (3,975; the same quantity as the person's own
desired speed above), regressed on t_w and rho. tau: the same distances over the fit window only (174 standing
starts); 1 m to a footprint (342) is a sensitivity check only. Encounter crossings for the force fit = one-stage
crossings with any vehicle within the distances (4,321).

Scoring amendment (2026-11-23, after a review; the force fit is running, no held-out score of fitted forces exists yet):
- **Decision rule**: the fitted forces are judged by the held-out full-crossing replay above (everyone started at the
  same recorded curb entry; far-lane entry timing, curb-to-curb timing, position and speed RMSE). The short-horizon
  objectives are secondary. A small gain or none is reported as such.
- **Exact horizon**: positions at h are interpolated between 0.04 s simulation steps (h = 0.5 s was rounded to 12
  steps = 0.48 s). h = 1.0 and 2.0 s are whole steps and unchanged.
- **Two scoring conditions** on the same held-out points and random draws (`score_walk.py`, which replaces
  `calibrate_walk.py score`):
  - *fit conditions*: as fitted. The person's own vehicle-free speed uses the whole crossing, and the start uses
    positions averaged over +-0.2 s, so this measures the forces under controlled conditions only.
  - *t0*: pedestrian inputs available at t0. The desired speed is the eq. 7 mean with the training-fold parameters.
    Start position and velocity come only from track samples whose smoothing window ends by t0. Track positions are
    centred 5-sample averages, and 35 % of sample intervals are 0.2 s, so a fixed lag is not enough (a 0.3 s lag let
    a later sample in for 76 % of start points). The rule: i = latest sample with t[i + 2] <= t0;
    v = (p[i] - p(t[i] - 0.5)) / 0.5; start = p[i] + v (t0 - t[i]). The window end and the lag are written per point.
    The destination is still the recorded position 2 s after the far-curb exit.
  - *t0dest*: as *t0*, plus a destination fixed at t0: 2 m past the far curb, straight across along the crosswalk from
    the lateral position at t0 (clipped to the band).
  - In all conditions the other pedestrians and vehicles are replayed from their recorded tracks over the horizon.
    The scores answer which forces reproduce pedestrian motion given the surrounding traffic. A warning-system
    forecast, with surrounding traffic predicted from information at t0, is a separate later test and is not claimed
    here.
- **Destination in the full replay**: the main comparison keeps the recorded destination, as specified. The selected
  model is also replayed with the t0dest destination rule (destination fixed at the curb entry), same crossings and
  seeds, as a sensitivity check.
- **Incomplete runs**: far-lane entry is the primary outcome. "Not reaching the far curb" (no far-curb crossing within
  60 s) and "no far-lane entry" are reported separately. In the step 2 replays the first count comes from pedestrians
  stopped in the far lane by a nearby vehicle: the vehicle and edge forces cancel the driving force. These are
  reported as model failures.
  *Correction (2026-11-23, after the fit, from the destination sensitivity run):* the cause is mainly the destination
  rule. All 11 crossings with such runs (local and local + fitted forces) have a recorded destination outside the band
  (median 4.9 m beyond the edge, 0.0 m past the far-curb line: the person turned along the sidewalk), against 20 % of
  the other 895 one-stage crossings. The driving force then points along the far lane into the edge force. With the
  destination fixed at entry, the count falls from 9 to 0 (fitted forces). A vehicle may still contribute; it is not
  the main cause. They stay reported as failures (of the destination rule plus the edge force).
- **Diagnostic split**: start points with a vehicle near at t0 (footprint within 5 m or moving vehicle within 10 m) vs
  not, because most 1 s steps are ordinary walking and carry little information about vehicle response. The end-point
  error in metres is reported next to f_d and f_a.
- **tau sensitivity**: the normal N(mu, sd) with the 0.5 s floor puts 15-26 % of draws (by fold) exactly at 0.5 s. A
  replay with tau resampled from the training fold's own converged estimates (empirical distribution, no floor) is
  run as a sensitivity check on the selected model, with the same crossings and seeds. The main model keeps the
  normal, as specified.
- Remaining look-ahead in both conditions: the curb-entry instant comes from the averaged track, and other road users
  are replayed from their recorded (averaged) tracks. Both are inherent to an open-loop replay.

### Step 2 outcome and model selection (2026-11-24)

Findings: `output/phase5_forces_2026-11-23_02-46/findings_step2.md`. Under the decision rule above the fitted forces
gave no detectable gain on far-lane entry (one-stage paired difference -0.02 s, 95 % CI -0.06 to +0.01) and were not
stable across folds. **Selected for step 3: local walking (eq. 7 + tau, by fold) + Zeng's published interaction
forces** (author's decision on the forces). The destination rule stays as specified (recorded position 2 s after the
exit); the entry-fixed destination remains a sensitivity result. *(Superseded the same day for step 3: see "Step 3
rules"; every step 3 arm uses the straight-across destination.)*

### Correction: replay random draws (2026-11-24, found while checking the first step 3 replays)

`replay.simulate` seeded its random stream with the seed number alone (0, 1, 2), so every crossing shared the same
three sets of draws (desired-speed error, tau, v_max, every decision draw): seed 0 gave every pedestrian vd_err +0.24
m/s, seed 2 -0.15 m/s. Paired arm comparisons stayed aligned, but they rested on three simulated people, their
intervals were too narrow, and levels (timing bias, stop rates) depended on those three draws. Fixed: one stream per
(crossing, seed) via crc32, still identical across arms. Every replay from Phase 4 on is rerun with tag suffix `_s2`
and the step 1, step 2 and step 3 comparisons are re-scored on those runs; the earlier numbers are superseded.
Not affected: the step 1 and step 3 logit fits (no simulation), step 2a, the NSGA-II force fit and `score_walk.py`
(both seed per start point).

### Step 3 rules: C4 median decision (written 2026-11-24, before any median fit)

Written after descriptive counts on the development data (`median_check.py` in the step 3 output folder): 5,647 median
arrivals, 21.0 % with an observed stop; per-second restart rate while waiting by stage: P green 0.24, after P before X
0.18, after X before P 0.14, X green 0.045; restart rate roughly flat in waiting time within a stage; stops start a
median 4.8 s after arrival, 2.6 m (p0->p1) / 1.9 m (p1->p0) before the far refuge edge; 228 stoppers stop more than once.
No coefficient was fitted before this was written. Precedent for separate curb and island decisions: Zhu & Sze (2021),
AAP 151, 105958 (split pedestrian signal phases; this site has no pedestrian phases, P green is ASSUMED 4-8). The site
question is whether separate decisions improve when a pedestrian reaches the far (turning-vehicle) lanes.

This changes the destination line of "Step 2 outcome" above (author's decision, 2026-11-24): **every step 3 arm uses
the straight-across destination** (2 m past the far curb, straight across from the lateral position at the curb entry,
clipped to the band), local walking (eq. 7 + tau, by fold) and Zeng's published forces. Simulations start at the
recorded curb entry, as in step 2.

1. **Arrival decision.** Arrival = crossing the near edge of the refuge in the walking direction. One continue/stop
   decision there, with the inputs at that instant. Fitted on all observed arrivals, including walk-throughs. Observed
   stop = speed < 0.3 m/s for one continuous run of >= 1 s inside the refuge (the Phase 3 definition); "continue" =
   no such run before the far-lane entry.
2. **Restart decisions.** For a pedestrian who stops: one restart decision per second while stopped, the first 1 s
   after the stop starts (a stop lasts >= 1 s by definition), with the inputs at that second. Every observed waiting
   second is a fit row; restart = the stop ends within that second. After the restart the walking model carries the
   person into the far lanes (restart and far-lane entry can be seconds apart). The pedestrian may wait or restart in
   every vehicle stage, including P green: no automatic release on green, at the median.
   Only the first stop is modelled; after a restart no further median decision is made (repeat stops, 19 % of
   stoppers, are reported as not modelled).
3. **Model.** One logistic equation for the probability of proceeding (continue at arrival, restart while waiting),
   with an indicator for arrival vs waiting; the other coefficients are shared. Maximum likelihood on the whole-day
   folds (`folds.py`); every crossing is simulated with the coefficients fitted without its day.
   **Stopping location**, fixed before fitting: the training-fold median distance between the observed stop start
   and the far refuge edge, per walking direction, at the lateral position on arrival (clipped to the band). The
   simulated pedestrian decelerates to that point (tau_stop, as at the curb) and is "stopped" when below 0.3 m/s.
4. **Arms** (same crossings and seeds as step 2, 1,175 crossings x 3 seeds):
   - A0 baseline: no median decision (= step 2's local walking + published forces + entry destination replay);
   - A1 curb-style inputs: t_s = min(t_R, R - t_R) and M_veh (nearest vehicle within 35 m stopped, the simulator's
     function) as at the curb, **plus a P-green indicator** (needed because waiting is allowed on green, where t_s is
     0), plus the arrival indicator;
   - A2 = A1 + the vehicle-stage indicators (after X before P, after P before X; X green the reference).
   Later, separately: a far-lane gap term (projected arrival time of the nearest conflicting far-lane vehicle) added
   to the selected arm, to test whether it predicts beyond the stage.
5. **Scoring.** Primary: far-lane entry time error (simulated - recorded, from the same curb entry) over all eligible
   held-out crossings together, paired against A0 (mean difference in |error|, bootstrap over crossings). Then the
   same separately for recorded stoppers and recorded walk-throughs, with the predicted vs recorded stop rate and stop
   duration (median, p10, p90), the restart stage shares, curb-to-curb time, position RMSE, and incomplete runs (no
   far-lane entry within 60 s) counted separately. A rule that improves stoppers by delaying everyone is visible in
   the walk-through rows and the stop rate; it is not a gain. Held-out log-likelihood per decision for A1 and A2 is
   reported next to the replay scores. No acceptance threshold beyond this; a small gain or none is reported as such.
   Known weakness of A1/A2: M_veh can be a near-lane vehicle behind the pedestrian (the gap extension addresses the
   far lanes).

### Step 3b rules: far-lane gap term (written 2026-11-24, after the step 3 result, before computing any gap value)

Step 3 (`output/phase5_median_2026-11-24/findings_step3.md`): A2 reproduced the stop rate, wait length and restart
stage but not who stops (arrival log-likelihood 7 % better than the base rate), and failed the primary test. This test
adds one input that could say who stops.

- **Gap** g at each median decision (arrival and every waiting second), the same function in the fit and the
  simulator (`median_gap.py`): the vehicles moving faster than 1.5 m/s (speed only: the simulator has no net
  movement), projected at constant velocity from their centre; g = the earliest time any of them enters the far-lane
  part of the crosswalk (from the far refuge edge to the far curb, lateral within the band half-width + 1.0 m for the
  vehicle's half-width), 0 if one is already inside; capped at 10 s, and 10 s when no vehicle enters within 10 s.
  Straight-line projection misses turning paths; that is a known weakness, reported, not tuned.
- **A3** = A2 + m_gap x g, fitted by maximum likelihood on the same rows and folds (rows identical to step 3).
- **Scoring** exactly as step 3 item 5: primary = far-lane entry time error over all eligible crossings, paired against
  A0; also against A2; stoppers and walk-throughs separately; stop rate and duration; the simulated stop rate among
  recorded stoppers vs walk-throughs (the discrimination step 3 lacked); held-out log-likelihood per decision vs A2
  and vs the base rate. Same crossings and seeds (`_s2` seeding).
- No other input is added or tuned in this test. A small gain or none is reported as such.

### Step 3 outcome and decisions (2026-11-24, author's decisions after the step 3b result)

- **Forces: Zeng's published forces stay** in the selected model. Decided after the `_s2` re-score showed the fitted
  forces slightly better on one-stage far-lane entry (-0.10 s, 95 % CI -0.19 to -0.04; deadlocks 31 to 12; two-stage
  +0.09 s) and unstable across folds (`phase5_forces_2026-11-23_02-46/findings_step2.md`, re-scored section).
- **C4 closed on the development data**: no median decision in the selected model. A2 failed the primary test (+0.39 s,
  CI +0.25 to +0.53) and A3 (A2 + far-lane gap) did not pass it (+0.11 s, CI -0.02 to +0.24) (`findings_step3.md`,
  `findings_step3b.md`). The pre-specified January question about separate curb and median decisions (Phase 3
  revision, above) is not withdrawn here; whether and how a C4 arm is run on January is decided in Phase 6, written
  here before January is opened.
- Selected model so far: local curb decision + stage cue (step 1), local walking (eq. 7 + tau, by fold), published
  forces, straight-across destination, no median decision.

### Arrival decision test (written 2026-11-23, after step 1, before fitting it; runs after step 2)

Step 1 labels a pedestrian "go" at the first decision when no sample below 0.3 m/s falls after it. Of the 4,255 red
arrivals, 2,385 tracks start inside the 4 m zone (the approach was not seen), and 113 first-decision "go" labels have a
slow sample inside that first second. The test: a separate first decision (on arrival in the zone) fitted only on
pedestrians seen approaching from outside the zone; pedestrians who wait keep the existing 1 s rule for when they
set off; tracks starting inside the zone are used for the later decisions only and reported separately for arrival.
Compared with local + stage cue on the same held-out days: first-decision accuracy and absolute curb-entry error,
reported separately.

**Detailed rules** (written 2026-11-24, after step 3b, before any arrival fit or replay):
- Rows: the step 1 decision table (`_cache_archive/curb_decisions.csv`, same exclusions, labels and inputs; the label
  rule is not changed). **Approach seen** = the first stored track sample is outside the 4 m zone (progress <= -4 m).
- **Arrival model**: the k = 0 decisions of approach-seen pedestrians only. **Waiting model**: every k >= 1 decision
  (approach seen or not). The k = 0 decisions of tracks starting inside the zone are in neither fit. Both models use
  the step 1 local + cue inputs (intercept, t_s, M_veh, after X before P, after P before X); no other input. Maximum
  likelihood on the same whole-day folds; each crossing simulated with the coefficients fitted without its day.
- **Baseline B0** = step 1 local + cue (one model for all decisions, `phase5_curb_cues_2026-11-22_23-41`).
- **Simulator** (`zeng2017.py`, off by default): the first curb decision uses the arrival model only if the simulated
  pedestrian starts outside the 4 m zone (the same "approach seen" rule applied to the simulation start); every other
  decision, including the first decision of a pedestrian who starts inside the zone, uses the waiting model.
- **Replays** B0 and B1 (arrival + waiting) from the approach (as step 1), with the selected walking model: local
  walking by fold, published forces, straight-across destination; the step 1 sample (1,328 crossings x 3 seeds).
- **Scoring**. Primary: absolute curb-entry time error over all crossings with a curb decision (side entries out),
  paired B1 vs B0 (mean difference in |error| per run, 95 % bootstrap over crossings, as in step 3). The arrival model
  is adopted only if that interval lies below 0. Then, reported separately: simulation starting outside vs inside the
  zone; held-out first-decision accuracy (log-likelihood per decision, Brier score, predicted vs recorded go share,
  accuracy at p = 0.5) for approach-seen first decisions (arrival model vs B0) and for inside-zone first decisions and
  later decisions (waiting model vs B0); in the replay, the share of runs with no simulated curb wait among recorded
  first-decision "go" vs recorded waiters; entry stage shares; share within 2 s. A small gain or none is reported as
  such.

**Outcome (2026-11-24)**: not adopted under the rule above. Primary B1 - B0 = +0.47 s (95 % CI +0.21 to +0.72); the
arrival model fits approach-seen first decisions far better (held-out LL -0.563 vs -1.086) but sends 45 % of recorded
waiters across at once. Step 1 local + cue stays the curb model (`output/phase5_arrival_2026-11-24_13-01/findings_arrival.md`).

### C2 rules: Zeng 2014 signal force (written 2026-11-24, before any C2 code, fit or replay)

The author asked for C2 to be completed and reviewed together with the files afterwards; the two open choices of the
draft (who feels the force; published and local parameters) were set to the recommended options below, **for her
review**. Counts used before writing: Phase 3 v2 only (47 % of north P-green starters are between the curbs when P
green ends: near lanes 33 %, median 31 %, far lanes 36 %). No speed by signal state was computed before this.

- **Force** (Zeng et al. 2014, TR-C 40, eq. 18, Table 1): F_S = (A_s ||P - P_exit|| + B_s) e, e = unit vector to
  P_exit, while the pedestrian signal is flashing green or red and |v| < v_max; 0 otherwise. Nagoya: A_s = 0.05 s^-2,
  B_s = 0.08 m/s^2. P_exit here = the point on the far curb line straight across from the destination (the
  straight-across destination lies 2 m beyond it).
- **Signal mapping** (no pedestrian heads in the data): the trigger is the **end of P green** (both parallel through
  phases, ASSUMED 4-8), the earliest observable clearance moment; the real flashing don't-walk probably starts earlier,
  so the trigger is late (limitation). **Clearance only** (choice 1): the force acts on a pedestrian who was on the
  roadway during P green and is still on the roadway (between the curbs) after it ends, until the far curb or until P
  green returns. Pedestrians who are on the roadway only outside P green feel no force (the local eq. 7 speeds were
  fitted mostly on them; applying eq. 18 to all non-P-green time would push them toward v_max from the near curb).
- Note on transfer: a steady force raises speed by about tau x F_S; Nagoya's tau was 2.2 s, the local mean is 1.24 s,
  so the published values give roughly half the Nagoya speed-up here. Not corrected (it is part of the transfer test).
- **Base model**: the selected model (local walking by fold, published interaction forces, straight-across
  destination, no median decision), started at the recorded curb entry; the step 3 sample (1,175 crossings x 3 seeds,
  `_s2` draws). Simulator switch `sig_on` (off by default); with it off the step 3 A0 replay must reproduce row for row.
- **Arms** (choice 2): C2-0 = step 3 A0 (`replay_median_A0_s2_2026-11-24_11-21`); **C2-pub** = + eq. 18 with the
  Nagoya values (transfer result, not a candidate); **C2-loc** = + eq. 18 with A_s, B_s chosen per held-out fold
  (the candidate).
- **Local fit**: grid A_s in {0, 0.025, 0.05, 0.1, 0.2} x B_s in {0, 0.08, 0.16, 0.32} (0 allowed: "no force").
  For held-out fold f: the training crossings are the recorded-affected crossings of the sample in the other folds,
  simulated with fold f's walking parameters, 3 seeds; objective = mean |curb-to-curb time error| over their runs, a
  run with no far-curb crossing within the 60 s horizon scored as (entry + 60 s) - recorded exit. Ties: smaller A_s,
  then smaller B_s. The held-out crossings of fold f are then replayed with fold f's choice.
- **Recorded-affected crossing**: recorded curb entry during P green and recorded far-curb exit after the first end of
  P green after the entry.
- **Primary**: |curb-to-curb time error|, C2-loc paired against C2-0 over all eligible crossings (mean per run, 95 %
  bootstrap over crossings). Adopted only if the interval lies below 0. Crossings never under the force differ by 0.
- **Reported separately**: recorded-affected crossings; position at the end of P green (near lanes / median / far
  lanes), recorded and simulated; time spent in the far lanes after the end of P green (exposure to the conflicting
  traffic), recorded and simulated; far-lane entry error; position RMSE; mean speed on the roadway in the 3 s before
  and after the end of P green, recorded and simulated (does a speed-up exist here at all; reported, not tuned); the
  chosen A_s, B_s per fold and the grid objective surface. C2-pub reported the same way. A small gain or none is
  reported as such. No other change in this test.

**Outcome (2026-11-24), pending the author's review**: C2-loc passes the rule (curb-to-curb -0.141 s, 95 % CI -0.199
to -0.091; C2-pub the same). The recorded pedestrians do not speed up when P green ends (median -0.02 m/s); the force
corrects simulated crossings that are too slow after P green ends (some held by vehicles in the open-loop replay) and
overshoots the rest (speed after 1.76 vs recorded 1.54 m/s; far-lane time after P green 4.7 vs 5.3 s). If adopted it
is described as an empirical correction, not a clearance behavior (`output/phase5_c2_2026-11-24_13-54/findings_c2.md`).

**Author's decision (2026-11-24): C2-loc adopted as an empirical correction after the end of P green**, as the rule
says. It is described everywhere as a correction for simulated crossings that are too slow after P green ends, not
as evidence that pedestrians at this site hurry to clear; the far-lane exposure bias (model 4.7 s vs recorded 5.3 s
after P green ends) is stated wherever exposure or PET from the model is used. This decision keeps the two C2 rule
choices made on her behalf (clearance only; Nagoya + local arms). For the frozen model, A_s and B_s are chosen
once on all development days by the same grid rule (all recorded-affected crossings of the sample, all-days walking
parameters, 3 seeds; `c2_alldays.py`).

## Phase 6 rules: freeze and locked tests (written 2026-11-24, before January is opened for pedestrians)

The author chose the recommended option for each decision in `output/phase6_DRAFT_plan.md` (D1-D5). Settled here:

- **D1 Freeze now.** C3 (occlusion) is not run: no result so far points to blocked sight lines. **Frozen model** =
  `output/frozen_model_2026-11-24_14-33/frozen_model.json` (written by `freeze_model.py`): all-days development fits of
  the curb decision (local + stage cue), walking (eq. 7 + tau), Zeng 2017 published interaction forces, the C2
  post-P-green correction (A_s 0.025, B_s 0.16), no median decision, straight-across destination, R = 86.0 s. The file
  holds the full parameter set of every arm and SHA-256 hashes of the code and parameter files; a copy of the code is in
  its `code/` folder. `zeng2017.py` and `median_gap.py` must stay byte-identical. Pipeline files may change only to
  read January (paths, format); each change is listed and diffed against the frozen copy before the run.
  Limits stated with every result: C2 is a correction, not a clearance behavior; far-lane exposure after P green is
  understated (4.7 vs 5.3 s on development data); close-pass levels from the open-loop replay are about twice the
  recorded ones (only the mix is comparable).
- **January conversion** (allowed before the run, printing no pedestrian statistic): a companion script
  (`january_archive.py`; `livetwin/paper/january_convert.py` stays unchanged, it writes 10:00-14:00 only and prints
  all-class totals) writes all classes, all hours, in the archive format to `_jan2026/2026-01/`, prints only file and
  malformed-file counts, and lists every malformed input file in `_jan2026/conversion_log.json` (none skipped
  silently). Checked on Jan 15: a 10:00-14:00 file is row-for-row identical to the earlier conversion. The pipeline's
  development file list refuses January; the run reads January through a separate, role-gated file list (a "read
  January" change, diffed against the frozen copy).
  Amendment (2026-11-24, after a review of the converter; January pedestrians still unopened): (i) each day folder's
  phaseChange file starts at local midnight with no state for some phases for 75-200 s, while the previous folder runs
  to about 00:00:15; the finishing step (`january_finalize.py`) rewrites the signal columns of the files starting at
  00:00, 00:05 and 00:10 from the events pooled over all folders, drops exact duplicate rows there, counts same-id/
  same-time rows that differ, and verifies the written columns against the pooled events at vehicle timestamps;
  (ii) the January file list accepts only files whose local date is in January 2026 (the Jan 31 folder's spill into
  Feb 1 is moved aside; February has no role); (iii) **unknown signal**: times when any of phases 2, 4, 6, 8 has no
  state or code 0 (from the pooled events, `_jan2026/signal_unknown.json`; at least Jan 1 00:00 to about 00:03) -
  crossings whose replay window overlaps such a time are left out of J1-J3 and counted; (iv) "malformed input files"
  means files flagged by the converter's checks (empty, unreadable, missing time or coordinates); an unparsable
  timestamp stops the conversion, so a completed run means every timestamp parsed.
  Amendment (v) (2026-11-24, after the finishing step and format checks; signal logs only, January pedestrians still
  unopened; replaces the definition in (iii), whose exclusion rule stands). Two facts from the phase logs: code 0 is
  logged for about 0.1 s at every phase change (29,186 of 29,188 code-0 records of at most 1 s on phases 2/4/6/8 sit
  between G->Y, Y->R or R->G on the same phase), so (iii) as written would leave out almost every crossing; and the
  log has outages (162 gaps > 120 s, 115.6 h, 55.7 of 372 daytime hours, mainly Jan 16-21, also Jan 5 and 7) across
  which the converter carried the last state. Development data has no such outages (two daytime holds > 120 s in two
  months). Signal-input correction only: the frozen model, R = 86.0 s and the J1-J3 success criteria are unchanged.
  1. **Short transitions**: a code-0 interval of at most 1.0 s on a phase is a transition when the same phase goes
     G->Y, Y->R or R->G across it and it lies outside an outage; its existing encoding (phase in none of the three
     columns) is kept. A longer, unbracketed or otherwise unexplained code-0 interval on phase 2, 4, 6 or 8 is unknown.
  2. **Outages and recovery**: a gap > 120 s between consecutive distinct timestamps of the pooled event stream
     (phases 1-8) is unknown from its start (the last event before it). After it, an event on one phase establishes
     only that phase; the time stays unknown until phases 2, 4, 6 and 8 have each had a valid post-gap state (code 1,
     2 or 3). The month start is treated the same way (unknown from Jan 1 00:00 local until all four have a valid
     state), and a gap > 120 s before Feb 1 00:00 local is unknown to the end of the month. Normal daytime gaps reach
     92-99 s (the 09:00 and 18:30 plan changes); the next-longest daytime gap is 171 s, inside an outage.
  3. **Archive and scoring**: one versioned interval list, `_jan2026/signal_unknown_v2.json` (rules, script hash;
     v1 is kept as `signal_unknown_v1_superseded.json`), built by `january_signal_quality.py`; `green`, `yellow` and
     `red` are blanked in the derived archive for every row inside an interval (all three empty, which never happens
     otherwise); the vendor export is not touched. J1-J3 use the interval list directly for the (iii) exclusion
     (replay window overlaps an interval -> left out and counted), not the blank columns. Full-day and daytime coverage
     after recovery are reported before the run (`_jan2026/signal_quality.md`); excluded crossings are reported inside
     the locked run.
  Checks (`january_format_check.py`) on vehicles and signals only (sample intervals, timestamp continuity, track lengths and ID breaks vs development; pose; phases 1-8
  present, P green durations and red lengths vs development). A format difference found here is reported with the
  results; R stays 86.0 s.
- **D2 Event hours**: the development rule unchanged (complete crossings > 3 x the median of the same weekday and
  hour within January, and >= 30), computed inside the single run; flagged hours are left out of the main result and
  reported separately.
- **The run** (once; all January north crossings, no sampling, 3 seeds, crc32 seeding, recorded vehicles and other
  pedestrians replayed):
  - **J1 curb**: start on the approach; L_frozen vs Z_published (Zeng 2017 as published, Beijing). Primary:
    |curb-entry time error| paired (mean per run, 95 % bootstrap over crossings). Also entry-stage shares, share
    within 2 s.
  - **J2 walking**: start at the recorded curb entry; L_frozen vs Z_published. Primary: |far-lane entry time error|
    paired. Also curb-to-curb time, position RMSE.
  - **J3 pre-specified C4 question** (**D3**: run as pre-specified): start at the curb entry; L_plus_C4_A3 (the frozen
    model + the step 3b median decision, all-days coefficients) vs L_frozen. Primary: |far-lane entry time error|
    paired over all crossings; then recorded stoppers and walk-throughs; stop rate. Reported whatever the result.
  - Diagnostics only: PET by vehicle movement, incomplete runs, term/break, hour of day.
- **D4 Acceptance (relative)**: J1 and J2 pass if the 95 % CI of the paired difference (L_frozen - Z_published) lies
  below 0 on January. J3 supports C4 only if its CI lies below 0. No absolute limits.
- **D5 Later tests**: June 1-10 (locked test 2) and the reserve live recordings get the same rules and the same frozen
  model, run once each when available, with no refit in between.

### Phase 7 implementation rules (written 2026-11-24, before any January context or crossing is built)

Approved by the author with Amendment (v): the reader decides eligibility from `signal_unknown_v2.json` crossing by
crossing, so the usable parts of a partly affected 5-minute file stay in.
- **Reader** (`january_reader.py`): no frozen file is edited; the run checks every frozen SHA-256 first and stops on
  any change. The January file list accepts only `_jan2026/2026-01` files with a January 2026 local date; hour units
  and padding are those of `ped_crossings_archive.jobs()`. The frozen workers (`ped_crossings_archive.run_hour`,
  `replay.context_hour`, `replay.run_file` / `simulate`) run unchanged, pointed at January cache folders
  (`_jan2026/_cache/`). The development file list still refuses January. Verified on development data and a
  synthetic outage (`test_january_reader.py`, 21 of 21 checks): contexts and Phase 2 rows of two development hours
  equal the development caches; the development event hours are reproduced; with signal columns blanked over a
  synthetic outage every eligible crossing replays identically (3 arms x 3 seeds).
- **Eligibility** (the (iii) exclusion, applied identically to every arm, both starts and J1-J3): a crossing's signal
  window is [t_in - 155 s, t_out + 90 s] (t_in / t_out = the crossing rule's entry / exit; 155 s = PRE_S + SIG_PRE,
  90 s = POST_S in `replay.py`). It is exactly the span of signal changes the context stores, so it holds everything
  either replay start, either model and the scoring labels can use, including the backward look-ups of the last end of
  P green (time into red) and of X green (signal stage). A crossing whose window overlaps any v2 interval is left out
  and counted. This covers the recovery case: a crossing that starts after all four phases have recovered, whose last
  end of P green lies inside the outage, is out (tested: such a crossing would receive no red time instead of 49.1 s).
  One crossing set for J1-J3.
- **Event hours** (D2): the frozen Phase 2 extraction on January (all four crosswalks); complete crossings per local
  day and hour (hours with at least one) > 3 x the median of the same weekday and hour within January and >= 30. This
  is the computation that reproduces the development flags exactly (north alone flags no development hour). Flagged
  hours are out of the main result and reported separately.
- **J1 population**: every eligible north crossing replayed from the approach (as the step 1 replay tables: side
  entries included; side entries out reported separately). **J2 / J3**: replayed from the recorded curb entry (side
  entries give no run, as in development). In every paired difference, runs missing the outcome in either arm (no
  simulated curb entry for J1; no far-lane entry for J2 / J3) are left out and counted (step 2 / 3 convention).
- Fixed: R = 86.0 s (frozen), straight-across destination, seeds 0-2 with crc32 seeding, frozen arm parameters.
- **Signal check inside the run**: at every signal change stored for an eligible crossing, the green and yellow sets
  must equal the pooled phase events; mismatches are reported (expected 0).
- **Once**: `january_run.py` writes `output/phase7_january_<time>/` and a `scored` flag; it refuses to score again.

### Post-run audit (written 2026-11-24 while the run was at the context step: no report, no `scored` flag yet)

An external review of the runner found that its scoring can hide missing or duplicated runs (inner join, omissions
counted only among joined rows), that its signal check keeps one state per timestamp and does not stop scoring, and
that its run-once / resume / cache-index guards are weak. None of this is known to have affected the run (one process
launched, no resume, the cache holds January hours only). Author's decision: approve the audit, preserve the original
run output unchanged. No J1-J3 claim is cited until `january_audit.py` (a separate script; no new simulation, no refit)
has run on the saved output. It checks, in this order:
1. **Population**: the context and Phase 2 caches are exactly the 744 January job hours with the frozen keys; per hour,
   the Phase 2 complete north crossings equal the context episodes (matched by entry time and direction); eligibility
   recomputed independently from the v2 list reproduces `eligibility.csv`; event hours recomputed reproduce the run's.
2. **Keys**: the expected (crossing, seed) keys are built independently for each start mode, seeds 0-2. Four outcomes
   are kept apart and counted: no recorded curb crossing in the stored track (no run, both starts); intentional side-entry
   exclusion (entry start only); a missing output row (expected 0); a simulated failure (no simulated curb entry for J1;
   no far-lane entry / no far-curb crossing for J2-J3). Every arm file must hold exactly the expected keys, no duplicate
   and no unexpected key, before any difference is computed; the two arms of each pair must hold the same keys.
3. **Signal inputs**, eligible crossings: every distinct (time, state) stored by every context is checked before any
   deduplication (two contexts with different states at one time = conflict); each stored state is compared with the
   pooled phase events, an apparent mismatch near a transition resolved at the original frame time (stored times are
   rounded to 0.01 s); and **missing transitions**: within each crossing's stored span, every controller transition the
   replay uses (end and start of P green = 4 and 8 both green; end of X green = 2 or 6 green) must appear in the stored
   signal within 1.0 s after the controller event, and no stored transition may lack a controller counterpart.
   Crossings whose stored span holds no frames for a stretch while the controller kept logging are found here (example:
   no archive data Jan 26 03:50-03:55, outside the unknown mask, while phases 4 and 8 logged 7 events each).
4. **Diagnostics, impact unmeasured**: eligible crossings whose signal-history window [t_in - 155 s, t_out + 90 s] runs
   past Feb 1 00:00 local (from each crossing's own window); crossings whose signal-history window overlaps the Jan 26
   03:50-03:55 gap, counted separately from those whose simulated movement span [t_in - 30 s, t_out + 89 s] overlaps it
   ("vehicle observations unavailable": the replay can interpolate a vehicle track across a dropout); vehicle sample gaps
   > 0.5 s in the contexts of eligible crossings. Interpolation is shared by all arms but is not assumed to cancel in a
   paired comparison (J3's median decision reacts to the far-lane vehicle gap).
5. **Estimates**: from the saved runs, an independent implementation reproduces, for J1-J3 and their secondary rows
   (main and event hours): included crossings, paired runs, exclusions, the full-precision mean paired difference over
   runs, the 95 % interval (2,000 resamples of whole crossings with their seeds together, seed 2026) and the pass
   decision. (The registered statistic is the mean; the docstring of `step2_compare.boot` says "median" in error.)
**Clean** = 1-3 pass and 5 reproduces. If the estimates reproduce and only the exclusion table needs correcting, the
estimates stand and the table is corrected. If keys, signal inputs or estimates disagree, the original output is kept
as it is and the affected claim is held until the discrepancy is explained; a sensitivity without the affected
crossings is reported beside it, never in place of it. PET by vehicle movement (recorded from the contexts; simulated
by replaying the same crossing and seed, as `pet_diag.py` does) and term / break (Morgan State spring 2026 calendar,
not `phase3_behavior.period`, which labels all of January "break") are later diagnostics, kept apart from the locked
primary scores.

Audit script corrected after a second review (2026-11-24, still before any report existed): stored states are matched
to the controller by timestamp (the look-up sorts its input; the first version paired sorted results with unsorted
states, so two swapped yellow states passed); an eligible crossing with an empty signal history is flagged; the history
is compared over the registered window [t_in - 155 s, t_out + 90 s], so a history that starts late (frames lost at the
window's beginning) is flagged (a controller transition exactly at the first stored entry is unusable by the frozen
reader, as in development, and is counted, not flagged); X-green start is checked as well (it decides the "X green"
stage); every applicable comparison must be present in the saved results (an absent section or comparison is a failure,
an empty group is reported as empty); estimates are not computed after a key failure ("unverified"); the sensitivity
drops the union of crossings with any signal discrepancy (conflict, unresolved state, empty or late history, missing or
spurious transition) and each comparison reports how many such crossings it includes; the caches are checked against a
744-hour calendar built from the clock; the command exits non-zero on NOT CLEAN. Self-test (`--selftest`): 10 of 10,
including swapped states, an empty history, outages at the beginning and in the middle of a window, `results.json = {}`,
a missing hour, and conflicting states (both crossings enter the sensitivity).

Corrections recorded with the audit (2026-11-24): (a) unknown-signal coverage after recovery, summed exactly from the
interval endpoints: 115.91 h of the month (15.6 %) and 55.90 daytime hours (15.0 %); `signal_quality.md` reported 115.94 /
55.92 (1-s grid count, rounded up; eligibility always used the endpoints). (b) Step 2 force fit and its held-out "fit"
condition: when a person has no vehicle-free speed (30 of the 282 held-out crossings), the run keeps the random eq. 7
residual drawn for that point, not the eq. 7 mean as written above; the "t0" conditions set it to 0. The published forces
were kept, so the frozen model does not depend on this; it changes only how the force-fit comparison is described.

### Phase 7 result (2026-11-24): January locked test 1, run once

Run `output/phase7_january_2026-11-24_22-04/` (report.md, results.json); audit `audit/audit.md`; explanation of the
audit's one discrepancy `audit/explanation.md`.
- Population: 1,458 complete north crossings; 297 (20.4 %) left out by the signal window rule; 1,161 eligible, 399 of
  them in hours flagged by the pre-specified volume rule: 21 daytime hours on Jan 21-23, which coincide with the first
  three days of spring classes (Morgan State spring classes began Wednesday, January 21, 2026); their cause is not
  established. Applied as registered (out of the main result, reported separately).
- Main result (event hours out), D4: **J1 passes** (L_frozen - Z_published |curb-entry error| -10.07 s, 95 % CI -11.43
  to -8.80; 712 crossings). **J2 passes** (|far-lane entry error| -1.50 s, CI -1.81 to -1.20; 603 crossings).
  **J3 does not support C4** (+0.05 s, CI -0.14 to +0.23; recorded stoppers -1.69 s, walk-throughs +0.61 s). Event hours
  give the same three decisions.
- Audit: population, keys (one row per expected crossing and seed in all five arm files, no duplicate) and estimates
  (all 16 comparisons reproduced at full precision) pass; 0 conflicting and 0 mismatched states at 25,604 stored signal
  times; NOT CLEAN on one crossing whose history starts 4 ms late at a rounding edge of the frozen window (explained,
  15 of 15 replays identical with the entry restored; the sensitivity without it changes no decision).
- **Author's decision (2026-11-24): the hold on J1-J3 is lifted**; the results are cited with the audit exception
  disclosed (verdict stays NOT CLEAN; `audit/release_decision.md`). The registered results and the one-crossing
  sensitivity are both kept. Stated with the claims: timing comparisons use runs where both models reached the outcome
  (no far-curb crossing: local 6 of 1,809 main entry runs, published Zeng 97); 183 of 1,161 eligible crossings have a
  vehicle tracking gap > 0.5 s (interpolation effect unmeasured); January supports timing prediction at this crosswalk,
  not absolute safety risk.
- Diagnostics (2026-11-24, `january_diagnostics.py` -> `diagnostics/diagnostics.md`; not part of the decisions): J1 and J2
  favour L_frozen in every academic period (break Jan 1-20, term weekdays and weekends from Jan 21) and every time-of-day
  band; J3 stays near 0 throughout (term weekdays +0.30 s, CI -0.01 to +0.59). Incomplete runs, main population: no
  far-curb crossing L_frozen 6 of 1,809 entry runs, Z_published 97, L_plus_C4_A3 8. Close passes by vehicle movement
  (J2 setting; replayed runs match the saved min PET): left-turning vehicles give the largest share recorded and
  simulated; simulated levels about twice the recorded (PET < 1.5 s: recorded 21.1 % of crossings, L_frozen 45.4 %,
  Z_published 47.6 % of completed runs). The replay is one way (recorded drivers cannot react to the simulated
  pedestrian), so these are not safety measures; only the movement mix is compared.

### Argonne: locked test between sites (written 2026-11-25, before Argonne is opened for pedestrians)

Author's decision (2026-11-25): Argonne November 2025 is added as a **locked test between sites** to strengthen the
paper. No pedestrian analysis of these data is known; the author confirmed on 2026-11-25 that nobody has used the Argonne
pedestrian data (including DRIVE). Opened so far only for format, signal and vehicle checks (`newsite_format_check.py`, `output/newsite_format_check.md`):
sensor SENSOR_B_ID, Nov 1-30 2025, 8,640 files in the archive format, 10 Hz, standard paired phasing (2+6, 4+8; lefts 1, 3, 7;
no 5), fixed 120 s cycle, no daytime signal hold > 120 s in Nov 10-16. 33rd Street (C015734, same month) has **no role**:
its phases run one at a time (3, 4, 5, 1, 2), so "both parallel through phases green" never occurs and the frozen model's
signal inputs are undefined there; using it would change the model, not test it.

Rules (the January rules unless stated):
- **Same frozen model, no refit**: `frozen_model_2026-11-24_14-33`, arms L_frozen, Z_published, L_plus_C4_A3; seeds 0-2,
  crc32 seeding, straight-across destination, eligibility window [t_in - 155 s, t_out + 90 s].
- **Geometry week**: Nov 1-7 is used only to fit the crosswalk geometry (curbs from moving vehicles; centrelines from
  the positions of walking pedestrians, no timing, waiting or speed) by the `crosswalks_archive.py` method, and is not
  part of the test. The test = Nov 8-30.
- **Site calibration**: Argonne gets its own site definition (sensor, centre, area) in the sensor's own frame; no digital
  twin road map, so the "outside the roadway" listing is skipped (it does not affect crossings).
- **Phase mapping per crosswalk** (vehicles only, geometry week): P = the through-phase pair (2+6 or 4+8) green while
  through vehicles move parallel to the crosswalk; X = the other pair.
- **R** = Argonne's own median red length (end of P green to the next P green, from the signal columns of the test
  days, signals only), the same for every arm.
- **Signal quality** (no separate phase log): from the signal columns, unknown = any stretch > 120 s with no change of
  the green / yellow sets, or with all three columns blank, until phases 2, 4, 6 and 8 have each changed again; a held
  state that cannot occur (no phase green, or any phase yellow, for > 10 s) is unknown for its whole length. The audit
  checks internal consistency (conflicts, empty or late histories, against the columns), not a controller log; this is
  stated in the paper.
- **Scope**: J1 and J2 on every crosswalk with >= 100 eligible complete crossings in the test days; primary = all such
  crosswalks pooled (paired bootstrap over crossings), each crosswalk reported. J3 only on crosswalks with a median
  (refuge found by the geometry rule). Event hours: the January rule, counted within Nov 8-30.
- **Acceptance (D4)**: as January: J1 / J2 pass if the 95 % CI of L_frozen - Z_published lies below 0; J3 supports C4
  only if its CI lies below 0.
- **Once**, with the hardened runner (exclusive lock, arm files published only when complete, cache index limited to the
  job list, scoring blocked on a signal mismatch) and the post-run audit; same release rule as January.

Setup results (2026-11-25, before the run; `argonne_setup.py` -> `_argonne/setup.md`, `crosswalks_argonne.png`): road
axes at 15 and 95 deg (sensor frame); four crosswalks found, named by the road they cross and the side of the centre:
roadA_pos 26.5 m curb to curb with a median (14.0-20.5 m along the line), roadA_neg 24.5 m, roadB_pos 13.5 m, roadB_neg
9.0 m (few walking points; expected to fall under the 100-crossing rule). Phase mapping (vehicle points): road A = 2+6,
road B = 4+8, so P = 4+8 for roadA crosswalks and 2+6 for roadB. R (test-day signal columns): 80.7 s (P = 4+8),
78.3 s (P = 2+6). Unknown signal: 8 intervals, 0.03 h of 552 h. Runner checks before the run: a second launch is
refused by the lock; setting the replay's crosswalk and phase globals to the Hillen values reproduces development runs
exactly, and swapping P and X changes every run (the override takes effect). Implementation: `argonne_reader.py`,
`argonne_run.py`; the frozen files are unchanged (hash check at the start of the run).

**Argonne result (2026-11-25, run once: `output/phase7_argonne_2026-11-25_13-27/`; pending the author's review)**
- All four crosswalks met the 100-crossing rule (eligible 2,649 / 903 / 1,701 / 130); no event hours; keys reconciled in
  every arm. **J1 passes** (pooled -8.67 s, 95 % CI -9.21 to -8.14; 3,132 crossings; every crosswalk below 0: roadA_pos
  -11.19, roadA_neg -8.03, roadB_pos -3.28, roadB_neg -8.79). **J2 passes** (-1.65 s, CI -1.84 to -1.45; 1,511
  crossings) but is defined only where a median exists (far-lane entry = crossing the far median edge), i.e. roadA_pos;
  curb-to-curb on all crosswalks -2.52 s (CI -2.66 to -2.38). **J3 does not support C4** (+0.38 s, CI +0.24 to +0.51,
  roadA_pos: stoppers -1.05, walk-throughs +0.87).
- Diagnostic: only 58 % (roadA_pos) and 37 % (roadB_pos) of eligible crossings show both curb crossings in the stored
  track (94 % and 90 % at the other two), so those had no run in either arm; likely the vehicle-based curb positions at
  the corner the two bands share. Paired comparisons are unaffected (same crossings in both arms); the population is
  narrower there. Not refitted (locked).
- Audit (`audit/audit.md`): NOT CLEAN on 7 of 82,780 stored signal times, explained in `audit/explanation.md` (the
  audit's rounding lookup at 0.005 s boundaries; all 7 equal the signal columns at the nearest frame); everything else
  passed and the 16 main comparison rows reproduced (three without an applicable outcome). Addendum after review in
  `audit/explanation.md`: a window-edge rounding effect on 51 crossings, directional loss of curb crossings, roadB_neg
  geometry; sensitivities change no decision.
- **Author's decision (2026-11-25): Argonne results released** with the expanded audit note; the verdict stays NOT CLEAN;
  registered results, the rounding sensitivity and the three-band sensitivity are reported together.

## Live recordings after the pilot cutoff

`livetwin/recordings/2026-11-06 12-44.csv`, `12-50.csv` and `2026-11-06 15-46.csv` (6 GB, Nov 6 15:46 to Nov 8 21:43)
= **reserve test** (decided 2026-11-21, see the data roles table). Not opened for the pedestrian model.

## Signal states

Pedestrian indications are not in the data; they are inferred from vehicle phases and marked ASSUMED until the CAV
team confirms the pedestrian timing for signal 1239.

2026-11-22: the CAV team does not have the pedestrian timing sheet. Decision (before any model fitting): the model's
signal input is the **vehicle signal stage** the data records (P = parallel through phases, X = conflicting through
phases, turn phases, all red), not Walk / Don't Walk. The Walk timing only decides whether a crossing is labelled a
violation, never the model inputs. It will be taken from a site observation of the pedestrian heads or from the City
signal timing, and the violation labels stay ASSUMED until then.

## Post-hoc descriptive analyses for the manuscript revision (written 2026-11-28, after both locked runs were released)

Prompted by reviewer comments; none of these changes a locked decision (J1-J3 at both sites stand as run and audited).
Script: `paper_posthoc.py` (outputs `output/paper/posthoc/posthoc_runs.json`, `posthoc_signal.json`); supplement built
by `paper_supplement.py`.

- Absolute errors per arm (mean, median, IQR, share within 2 s), main population, from the saved run files.
- Sample flow, incomplete runs and approach runs that never entered, from the saved run files.
- Second site, per crosswalk: signed curb-entry error, share > 5 s early, entries on X green (L_frozen enters early on
  the short crosswalks B1/B2; d2 was never estimated locally).
- Median decision classification (stops among recorded stoppers vs walk-throughs).
- Day-clustered bootstrap (2,000 resamples, seed 2026) as a sensitivity check beside the protocol's crossing-level one;
  same decisions at both sites.
- Signal-stage timing over many cycles (06:00-22:00, two 5-min files per hour, every day; signal columns only):
  Hillen development and January identical (median red 86.1 s); second site B crosswalks (P = 2+6) have phase 6 green
  alone for about 13 s of the interval after X and before P in every cycle.
- Development split from the corrected `_s2` replays: published -> C1 -> C1 + stage terms.

## Second post-hoc round for the manuscript revision (written 2026-11-28, after release)

Further reviewer-prompted descriptives from saved runs and development outputs; no locked decision changes.
- Table 4 recomputed on paired runs (curb entry: J1 pairs; far-lane entry: runs where all three arms reached it).
- J2 with incomplete runs counted at the run end: -1.82 s (first site), -2.04 s (second site).
- J1 per seed: -9.84 / -9.82 / -10.55 s (first), -8.54 / -8.78 / -8.70 s (second).
- Second site A1 by walking direction: J1 -12.42 s (1,270 crossings) and -5.57 s (276); J2 -1.51 s and -2.25 s.
- Development walking split (corrected `_s2` replays): far-lane MAE 6.54 (published) -> 4.93 (local v_d, tau) -> 4.76 s (+ C2).
- Development density in the walking sample: median 0, p99 0.033 ped/m^2.
- Citing works of Zeng 2017 screened by title and available abstract (90 of 127): none applies or recalibrates the model outside China.
- References renumbered in order of first appearance at build time (`paper_renumber.py`); journal style applied by `paper_refstyle.py`.

## Signal-only check of the 2026 live recordings (written 2026-11-28)

`paper_signal2026.py` read only the time and green columns of `livetwin/recordings/*.csv` (pilot and reserve files;
no pedestrian data opened). Hillen vehicle timing in Oct-Nov 2026 differs from Nov 2025-Jan 2026: weekday cycles
160-192 s (2025-26: 120 s), weekend 172.5 s, with different splits. The timing plan changed after January 2026, so a
present-day observation of the pedestrian signals does not describe the study period, and the June 2026 locked test
must check its signal plan (signal columns only) before it is run.

## Note on the Step 2 outcome entry (written 2026-11-28)

The "Step 2 outcome and model selection" entry above quotes the fitted-force result from the superseded shared-draw
replays (-0.02 s, CI -0.06 to +0.01). On the corrected `_s2` replays the fitted forces met the adoption rule
(-0.10 s, 95 % CI -0.19 to -0.04; deadlocks 31 -> 12; two-stage +0.09 s) and were still unstable across folds; the
published forces were kept by author decision (Step 3 outcome, 2026-11-24, before January was opened). The manuscript
(v9) states this departure from the rule. The earlier entry is left unchanged as a dated record.

## Third post-hoc round for the manuscript revision (written 2026-11-29, after release)

Co-author review of v10; descriptives from saved runs and development outputs only (`paper_posthoc3.py` ->
`output/paper/posthoc/posthoc3.json`). No locked decision changes.
- Development walking chain corrected: 6.54 -> 4.91 s with the recorded destination (the 4.93 s quoted in v10 was the
  empirical-tau sensitivity run); with the straight-across destination 4.82 -> 4.76 s with the clearance correction
  (paired -0.06 s, 95 % CI -0.10 to -0.03; the adoption rule used curb-to-curb error, -0.14 s).
- Curb coefficient d0: -0.91 (published) -> -0.0356 (C1, inputs refitted) -> -0.0062 (with stage terms).
- Replay end vs stored signal window: approach-start runs end 89 s after the physical exit, the window 90 s after the
  extracted exit; run end later for 613/713 (first site, main) and 2,582/3,132 (second site). No J1 curb entry after
  the window in either main population; one published-arm run in the first site's flagged hours entered 0.19 s after it.
- Table 4 "within 2 s" uses runs with a simulated entry (published 526/2,133); Table 5 three-arm far-lane subsets
  1,788 (first site) and 4,469 (A1) vs J2/J3 pairs 1,790/1,804 and 4,472/4,533.
- Cycle length: median 120.1 s, 90th percentile ~150 s at both sites (posthoc_signal.json).
- Second site, J1 with the two walking directions of each crosswalk weighted equally (crosswalk shares kept): -8.12 s
  (pooled -8.67 s); whole-day bootstrap (2,000, seed 2026) -8.78 to -7.32 s; A1 alone -11.19 -> -8.99 s.
- Second site named in the manuscript (Hillen Road and Argonne Drive) by author decision.

Fourth post-hoc round for the manuscript revision (written 2026-11-29, after release; wording v12)
- Close passes, January main population, from the saved `diagnostics/pet_runs.csv` (no new runs): matched to the same
  crossing, 492 of 1,803 completed L_frozen entry-start runs had PET < 1.5 s where the recording had none, and 53 lacked
  one the recording had (Z_published: 527 and 69 of 1,712). Descriptive only.
- Development replay counts read from the saved configs and runs: every development replay used one fixed random sample
  of 1,500 north crossings (rng 12345, flagged hours and 19 December out); 1,328 gave approach-start runs, 1,175 entry-start runs.
- No model, rule, run or locked result changed. Text-only corrections: commitment rule of the curb decision, origin of the
  straight-across destination, t_w in the two starts, centred smoothing/velocity at the start, Figure 5 axis and caption.

Fifth post-hoc round for the manuscript revision (written 2026-11-29, after release; v14). Wording and figure accuracy
only: the development hour rule is reported as it is listed above (11 hours on seven dates; the 19 December hour lies in
the whole-day commencement exclusion); Figure 3 shows d2 held at the published value, t_s clipped at zero, the
destination from the run's start and the go-on-P-green rule; Figure 1b names its ten sampled November days; Figure 2
notes that phase 5 never shows green or yellow in the second site's signal records (counted over the 5,388 test-crossing
signal windows; signal columns only); the PET section notes the different sampling of recorded (about 0.1 s) and
simulated (0.04 s) paths. Nothing in the model, rules, runs or locked results changed.

Sixth post-hoc round for the manuscript revision (written 2026-11-29, after release; v15). Wording only: the
development steps are described as each judged by its own pre-written rule (the CI-below-zero rule applied to the
arrival decision and the clearance correction; the force fit was judged on the held-out replay with no fixed
threshold, and its re-scored 0.10 s gain, CI 0.04-0.19 s, is reported as such, with the published forces kept because
the fitted values were unstable across folds); the frozen-model destination follows Section 3.4; Supplement S2 and
Table M2 define the far-lane gap projection and the position/speed RMSE windows from median_gap.py and replay.py.
Nothing in the model, rules, runs or locked results changed.

Seventh post-hoc round: baselines and pedestrian-signal scenarios (rules written 2026-11-30, before any of these runs;
after release; reviewer-requested; reported as post-hoc comparisons, not as tests)
- Runner: `paper_posthoc4.py` (companion; replay.py, the frozen files and the locked runs are not changed). Same eligible
  crossings, main population (event hours out), 3 seeds, common random numbers, approach start, curb-entry error,
  R per crosswalk as in the locked runs; the second site pools its four crosswalks as in Table 6.
- Baselines (curb rule only; every other parameter = L_frozen; the go-on-P-green rule kept):
  B_arrive: P(go) = 1 at every decision (d3 = +20, all other logit terms 0);
  B_wait: P(go) = 0 until P green (d3 = -20, all other logit terms 0);
  B_const: one per-second probability, logit of the share of "go" over all development curb decisions
  (curb_decisions.csv, event hours and days out), all other logit terms 0.
  Reported per site: mean, median and share within 2 s of the absolute curb-entry error, and the paired difference
  L_frozen minus each baseline (and Z_published minus each baseline) with the crossing bootstrap of step2_compare.boot.
- Pedestrian-signal scenarios (the walk indication replaces P green in the replay for both L_frozen and Z_published;
  coefficients unchanged; the recorded crossing times are unchanged):
  S_E3 / S_E7: walk starts 3 s / 7 s before P green and ends with it; R reduced by 3 s / 7 s;
  S_W7: walk lasts the first 7 s of P green, the rest of P green counts as red (flashing don't walk), t_R counted from
  the end of the walk; R increased by the site's median P green length minus 7 s;
  S_H50: walk shown in a fixed pseudo-random half of the cycles (crc32 of the P-green start second, even = shown), as
  with an unpressed push button; t_R counted from the last walk shown.
  Reported: J1 paired difference L_frozen minus Z_published under each scenario, both sites.
- Interpretation fixed in advance: if L_frozen has the lower curb-entry error under every scenario, the comparison does
  not depend on which of these walk timings operated; if not, the paper says under which timing it reverses.
- Results (2026-11-30, posthoc4.json; locked comparisons reproduced exactly: -10.07 s and -8.67 s). Published minus
  B_wait: +0.35 s (-0.08 to +0.79) first site, +0.29 s (+0.12 to +0.47) second. L_frozen minus B_arrive / B_const:
  -2.04 s / -1.39 s at the first site (both CIs below 0); +0.85 s (+0.66 to +1.03) / -0.09 s (-0.22 to +0.05) at the
  second, so at the second site going on arrival beat the local model and the constant rule tied. L_frozen minus
  Z_published under S_E3 / S_E7 / S_W7 / S_H50: -8.91 / -7.11 / -21.48 / -15.70 s (first), -7.57 / -6.14 / -18.72 /
  -13.19 s (second): lower under every scenario, so per the rule above the comparison does not depend on these timings.
  Reported in v17 Section 4.7, Table 7 and Table S6 as post-hoc. Wording round (v17): terminology (held-out test, local /
  published model, named tests), detail moved to Supplementary Methods S4; nothing in the model, rules or runs changed.
- Checks on the scenario signal (2026-11-30, after the results above; paper_posthoc4_check.py, paper_posthoc4_sens.py).
  S_H50: no shown walk end in the window for 27-57% of red approach seconds (t_R NaN, read as t_s = 0, the published
  model's highest go probability; R not lengthened for hidden cycles). Bound with R + median cycle (120 s) and the unknown
  t_R at its lower bound (time since the window opened): L - Z -22.79 s (first) and -17.54 s (second), against -15.70
  and -13.19 s as reported. Windows opening inside P green (fake start for the first walk): 11 and 13 crossings; without
  them S_W7 -21.87 / -18.83 s and S_H50 -15.84 / -13.27 s. Median P green weighted by crossings equals the per-cycle
  median at every crosswalk (33.9, 33.6, 42.5 s). No conclusion changed; reported in v18 Section 4.7 and Table S6b.

Eighth post-hoc round (rules written 2026-11-30, before these runs; reviewer-requested; post-hoc, not tests)
- Runner `paper_posthoc5.py` (companion; nothing earlier changed). Same populations, seeds and scoring as the seventh round.
- S_P1 / S_P2: the replay's go signal follows ONE parallel phase (sorted pair: first site 4 / 8; A crosswalks 4 / 8;
  B crosswalks 2 / 6): go while it is green; otherwise t_R = time since it last ended (NaN if not inside the window, read
  as t_s = 0 as in the main harness); R = median red of that phase over the site's test-crossing windows, each cycle once.
  Local and published coefficients unchanged; L_frozen minus Z_published reported per crosswalk for both assignments.
- B_wait_Zwalk: wait for P green (d3 = -20, other logit terms 0) with the published walking parameters; reported against
  Z_published, so the published curb rule is compared with waiting for green on equal walking.
- From saved runs: baselines per second-site crosswalk; baselines on approach starts more than 5 s before the recorded
  entry and on approach starts outside P green (as-run signal); runs without a simulated curb entry for every arm.
- Constant-only curb logit: held-out log-likelihood per decision on the same five folds as the development comparison.
- Part b (`paper_posthoc5b.py`, written before running): Zeng et al. (2017) could not be consulted for how L is defined
  at a median, so the published model is also run with L = the shorter stage of each median crosswalk (north 8.0 of
  27.0 m; A1 8.5 of 26.5 m; d3' = d3 + d2 (L_stage - L_full)), the setting most favourable to it; L_frozen minus this arm.
- Results (2026-11-30, posthoc5.json, posthoc5b.json): constant-only curb logit, pooled held-out LL/decision -0.326
  (Zeng inputs refitted -0.306; with stage terms -0.280). Published minus B_wait_Zwalk: -1.09 s (first), -0.81 s (second).
  Single-phase walks: L - Z between -1.57 s (B1, phase 6) and -10.94 s (A1, phase 8); never above zero. Local minus
  go-on-arrival by crosswalk: A1 +1.35, A2 +1.16, B1 -0.63, B2 -0.07 s; start > 5 s before entry: -4.65 (first),
  -1.81 s (second); start outside P green: -2.79 (first), +1.22 s (second). Stage-length L for the published model:
  L - Z -7.84 s (first) and -8.49 s (A1). Second-site R is the both-phases red (argonne_setup.red_lengths uses
  pair <= green). Left turns 3/7 cross the north crosswalk (1,034 vehicle passages during 3/7-only green in a
  one-in-six sample of January hours; vehicles and signal only). Reported in v19 Section 4.6, Table 7 and Table S6.

Ninth post-hoc round (written 2026-12-31, after release; reviewer-requested data-quality table; descriptive, not tests)
- Runner `paper_posthoc9_dataquality.py` (companion; reads the caches only; nothing earlier changed) ->
  `output/posthoc9_dataquality_2026-12-31/results.json`.
- Populations as in the tests: development, all 20,225 complete crossings; January, the 762 eligible crossings outside
  the flagged hours; second site, the 5,383 eligible crossings of the four crosswalks (no flagged hours).
- Sampling interval, pedestrian positions between t_in and t_out of each crossing, tolerance 0.02 s. Development:
  2,330,947 steps, 63.8 % at 0.1 s, 35.7 % at 0.2 s, 0.45 % longer. January: 109,179 steps, 70.3 %, 29.6 %, 0.08 %.
  Second site: 555,511 steps, 74.5 %, 24.3 %, 1.13 %. The rest (0.01-0.15 %) are mostly zero or negative steps where
  joined fragments overlap. Longest step 1.0 s in each dataset.
- Fragment joins (sensor ids joined by ped_crossings.join_peds, counted from episode_id; development field checked
  against episode_id, no mismatch): two or more fragments in 8,911 of 20,225 development crossings (max 10), 422 of 762
  January crossings (max 7) and 1,029 of 5,383 second-site crossings (max 6).
- Second-site median red, phases 4+8, test days 8-30 November 2025, signal_rule and red_lengths of argonne_setup.py,
  day = local date of the start of red: weekday 86.6 s (10,424 cycles), weekend 80.5 s (5,759), pooled 80.7 s (16,183;
  reproduces argonne_setup). The weekday 86.5 s and weekend 80.5 s in Section 4.5 of the manuscript had no traceable
  source; by author decision the recomputed values replace them (weekday 86.5 -> 86.6 s). No test result uses them.
- No ground-truth check of curb-entry times: no video covers these periods. The limitation sentence in Section 6.4 stays.
