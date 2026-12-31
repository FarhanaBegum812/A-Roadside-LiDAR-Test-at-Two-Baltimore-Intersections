"""Supplementary Methods S4 (text moved from the main paper in v17) and Table S6 (seventh post-hoc round).
Imported by paper_supplement.py; adds sections to its `doc` through the helpers passed in."""
import json
import os

S4 = [
    ("S4.1. Signal-record rules at the first site (January 2026)",
     "Three rules were written before the test, using signal logs only. A code-0 record (a state code the controller logs for about 0.1 s "
     "at each phase change) of at most 1.0 s that sits between green and yellow, yellow and red, or red and green on the same phase is a "
     "transition: 29,186 of 29,188 such records on phases 2, 4, 6 and 8 fit that pattern. A gap of more than 120 s between consecutive phase "
     "events is unknown from its start until phases 2, 4, 6 and 8 have each reported a valid state again; normal daytime gaps reached 92-99 s. "
     "The resulting list of unknown intervals covered 115.9 of 744 hours (15.6%) and 55.9 of 372 daytime hours (07:00-19:00; 15.0%), mainly "
     "16-21 January (Figure S1)."),
    ("S4.2. Initial state of a run",
     "Track positions are a centred five-sample average, about 0.2 s ahead at 10 Hz. The approach-start velocity is a centred difference of "
     "those positions over about 0.3 s either side, so it draws on up to about 0.5 s of later observations; the entry-start velocity uses "
     "earlier smoothed positions only."),
    ("S4.3. Signal window and run end",
     "The extracted entry and exit times that anchor the signal window differ from the physical curb crossings used for scoring by a median "
     "of 1.24 s at entry and 1.27 s at exit. The window includes the look-up of the last end of P green. Because the window is anchored to the "
     "extracted times and the run end to the physical exit, the nominal end of an approach-start run fell after the window for 613 of 713 "
     "main-population crossings at the first site and 2,582 of 3,132 at the second; no curb entry of either model in these populations occurred "
     "after the window ended (one published-model run in the flagged hours entered 0.19 s after it)."),
    ("S4.4. Runner safeguards at the second site",
     "The second-site run used an exclusive lock (a second launch, or an already scored run, was refused), wrote each model's run file under a "
     "temporary name and renamed it only when complete, and reconciled the keys (one row per expected crossing and seed in every model) "
     "before any difference was computed."),
    ("S4.5. Incomplete runs, seeds and day-level intervals",
     "As an illustration, the published desired-speed spread can produce incomplete walking runs: with a mean of 1.35 m/s and sigma = 0.54 m/s, "
     "4.8% of draws fall below 0.45 m/s, at which 27 m takes longer than the 60 s run limit (0.1% with the local values); the desired speed also "
     "depends on waiting time and density, and travel time on acceleration, path and interactions, so individual failures were not attributed "
     "to their draws. Counting each incomplete run as reaching the far lanes at the end of the run increased the walking gain to 1.82 s at the "
     "first site and 2.04 s at the second. With 22-25 days the day-level intervals of Table S4 are themselves approximate; for the "
     "median-decision test they were -0.12 to +0.19 s at the first site and +0.23 to +0.56 s at the second. The three seeds gave curb-entry "
     "differences of -9.82 to -10.55 s at the first site and -8.54 to -8.78 s at the second."),
    ("S4.6. Close passes (diagnostic)",
     "Post-encroachment time (PET) was computed for the recorded and simulated paths, with the movement of the vehicle that gave the minimum. "
     "PET is the smallest time between the pedestrian and a moving vehicle (speed and net movement above 1.5 m/s) at the same point of the "
     "pedestrian's path, where the vehicle's footprint, enlarged by 0.5 m, covers that point; it counts any close pass, including a pedestrian "
     "stepping behind a departing vehicle, so it is broader than a severe conflict. At the first site (January, entry-start runs), left-turning "
     "vehicles gave the largest share of close passes in both: 10.9% of recorded crossings had a PET under 1.5 s with a left-turning vehicle, "
     "against 4.8% with through and 4.8% with right-turning vehicles; for local-model runs the shares were 22.1%, 10.6% and 12.0%; the remainder "
     "(0.5% of recorded crossings and 0.6% of runs) involved vehicles whose movement could not be classified. A PET under 1.5 s occurred in "
     "21.1% of recorded crossings and in 45.4% (local model) and 47.6% (published model) of completed simulated runs. Because recorded drivers "
     "react to the real pedestrian and cannot react to the simulated one, these levels are not a measure of risk; only the mix by movement is "
     "compared. The runs start at the recorded curb entry, so the excess arises after entry. Matched to the same crossing, 492 of the 1,803 "
     "completed local-model runs had a close pass where the recording had none, and 53 lacked one that the recording had. The measurement "
     "itself may contribute: recorded paths were checked at the LiDAR timestamps, nominally 0.1 s apart, and simulated paths every 0.04 s, and "
     "a minimum taken over sampled positions can depend on how densely they are sampled; this contribution was not measured. The timing "
     "tests are not affected. How the excess divides between error in the simulated path and the missing driver response cannot be "
     "determined, because neither an unbiased pedestrian model nor drivers' responses to the simulated pedestrian were observed."),
    ("S4.7. Reproduction checks",
     "First site. The reproduction script reconciled the population, the keys and the estimates. Every hour of the month was present, every "
     "model's run file held exactly one row per expected crossing and seed, and all 16 reported comparisons (curb entry with and without side "
     "entries; far-lane entry, curb-to-curb time and position error; the median decision overall and for recorded stoppers and walk-throughs; "
     "each for the main population and the flagged hours) were reproduced at full precision by a separate implementation. None of the 25,604 "
     "stored signal states conflicted with each other or with the controller log. One crossing failed the missing-transition check: a P-green "
     "start 0.4 ms after its signal window opened was rounded to 0.01 s and fell just outside the window. Restoring the entry left all 15 of "
     "its runs unchanged, and removing the crossing changed no result. The results were released with this exception disclosed.\n"
     "Second site. The script reconciled the population and keys and reproduced all 16 comparison rows (three of them have no applicable "
     "outcome). Its verdict was not clean for one reason: seven stored signal times, involving 10 crossings, were missed by the script's own "
     "lookup at a 0.01 s rounding boundary, though all matched the signal data at the nearest frame. A later review found a second rounding "
     "effect, outside the formal check: the window filter changed one entry for 51 other crossings, each within 3.7 ms of a window edge. "
     "Excluding all 61 affected crossings changed no result (curb entry -8.69 s, far-lane entry -1.64 s, median decision +0.38 s). At the "
     "midpoint of crosswalk B2, the peak of the geometry-week walking traces lay about 3 m from the fitted centreline, outside its 2.5 m "
     "half-width (the cause was not examined, and the centreline was kept as the geometry week fixed it); without B2, the curb-entry "
     "difference was -8.67 s (3,015 crossings). The results were released with these exceptions disclosed."),
    ("S4.8. Run counts behind Tables 4 and 5",
     "In Table 4, stage shares use all runs, so the published row sums to 99.7% because 0.3% of its runs never entered; the within-2 s share "
     "uses each model's runs with a simulated entry (2,139 local and 2,133 published), whereas Table 5 uses the 2,133 paired runs. In Table 5 "
     "the far-lane rows use runs in which all three models reached far-lane entry, so differences between them can differ by 0.01-0.02 s from "
     "the walking and median-decision tests, which use every pair of the two models compared (1,790 and 1,804 runs at the first site; 4,472 "
     "and 4,533 on A1)."),
]

S4 += [
    ("S4.9. Second site: equal weighting of walking directions",
     "As a post-hoc sensitivity check, giving the two walking directions of each crosswalk equal weight, while keeping each crosswalk's share of "
     "paired runs, changed the pooled curb-entry difference from -8.67 s to -8.12 s (95% interval over 2,000 resamples of the 23 test days: "
     "-8.78 to -7.32 s); on A1 alone it changed from -11.19 s to -8.99 s. The gain persists under equal weighting, but weighting cannot show how "
     "the unscored pedestrians would have fared, and the poorly observed direction at B1 contributes only 25 crossings."),
    ("S4.10. What the test procedure found",
     "Signal-log outages in the January test month were found before any pedestrian was examined, and the exclusion rule was fixed from signal "
     "logs alone. Without it, a converter that carries the last state forward would have filled the 15% of daytime hours classified as unknown "
     "with carried-forward states, of which an unmeasurable share would have been stale or wrong, and a crossing could have started after "
     "recovery with its time into red computed from a transition inside an outage. The reproduction script found that the run's own scoring "
     "could have hidden missing or duplicated runs and that its signal check could have hidden a disagreement; neither happened, but the "
     "reproduction is what shows it. These are failure modes of any long replay study, not of this model."),
]

ROUNDS = [
    "1 (28 Nov 2026): absolute errors per model, sample flow and incomplete runs, second-site curb entry by crosswalk, median-decision classification, day-clustered bootstrap, signal-stage timing and the development split (Tables S1-S4).",
    "2 (28 Nov): paired recomputation of Table 4, incomplete runs counted at the run end, per-seed estimates, A1 by walking direction, development walking split and density, and the screening of works citing Zeng et al. A signal-only check of the 2026 live recordings (same day) found the later plan change.",
    "3 (29 Nov): corrected development walking chain, the curb coefficient steps, replay end against the stored signal window, run counts behind Tables 4-5, cycle lengths, and equal weighting of walking directions (Methods S4.3, S4.8, S4.9).",
    "4 (29 Nov): close-pass matching and development replay counts (Methods S4.6); wording corrections.",
    "5 (29 Nov): wording and figure accuracy only (flagged hours, Figure 3 contents, phase 5, PET sampling).",
    "6 (29 Nov): wording only (component-specific development rules; far-lane gap and RMSE definitions).",
    "7 (30 Nov, rules written before the runs): simple curb rules and assumed walk timings (Section 4.6, Table 7, Table S6), with checks of the half-cycle scenario and of windows opening in P green.",
    "8 (30 Nov, rules written before the runs): single-phase walks, wait-for-green with published walking, curb rules by crosswalk and on two subsets, non-entry counts, the constant-only log-likelihood, the published model with a stage length L (Section 4.6, Table S6), and a vehicles-and-signal check, on a one-in-six sample of January hours, of which turns cross the north crosswalk during the phase 3 and 7 left turns (Section 3.3).",
]

NAMES = {"L_frozen": "Local model", "Z_published": "Published model", "B_arrive": "Go on arrival", "B_wait": "Wait for P green",
         "B_const": "Constant per-second probability", "B_wait_Zwalk": "Wait for P green, published walking"}
SCEN = {"S_E3": "Walk starts 3 s before P green", "S_E7": "Walk starts 7 s before P green", "S_W7": "Walk only in the first 7 s of P green",
        "S_H50": "Walk shown in half of the cycles"}
CWN = {"A1": "A1 (26.5 m)", "A2": "A2 (24.5 m)", "B1": "B1 (13.5 m)", "B2": "B2 (9.0 m)"}


def _ci(d):
    return f"{d['est']:+.2f} ({d['lo']:+.2f} to {d['hi']:+.2f})"


def add(h, p, table, P):
    h("Methods S4. Additional methods, checks and run counts")
    for t, body in S4:
        h(t, 2)
        for para in body.split("\n"):
            p(para)
    h("Methods S5. Post-hoc rounds")
    p("Every analysis after the test results were released is logged in PROTOCOL.md as a post-hoc round; none changed the model, the test "
      "rules, the test runs or the test results. Rounds 7 and 8 had their rules written before their runs.")
    for r in ROUNDS:
        p("Round " + r)
    f5 = os.path.join(P, "posthoc", "posthoc5", "posthoc5.json")
    f4 = os.path.join(P, "posthoc", "posthoc4", "posthoc4.json")
    if not (os.path.exists(f5) and os.path.exists(f4)):
        return
    R5 = json.load(open(f5)); R4 = json.load(open(f4))
    fs = os.path.join(P, "posthoc", "posthoc4", "sens.json"); X = json.load(open(fs)) if os.path.exists(fs) else None
    b5 = {}
    f5b = os.path.join(P, "posthoc", "posthoc5", "posthoc5b.json")
    if os.path.exists(f5b):
        b5 = json.load(open(f5b))
    h("Table S6. Post-hoc baselines and walk-signal scenarios")
    rows = []
    groups = [("first", "all", "First site, north")] + [("second", "all", "Second site, all four")] + [("second", c, CWN[c]) for c in ("A1", "A2", "B1", "B2")] + \
             [(s, "start more than 5 s before entry", f"{'First' if s == 'first' else 'Second'} site, start > 5 s before entry") for s in ("first", "second")] + \
             [(s, "start outside P green", f"{'First' if s == 'first' else 'Second'} site, start outside P green") for s in ("first", "second")]
    for site, g, lab in groups:
        S_, Pp = R5[site][g]["summary"], R5[site][g]["paired"]
        for k in ("L_frozen", "Z_published", "B_arrive", "B_wait", "B_const", "B_wait_Zwalk"):
            if k not in S_:
                continue
            s_ = S_[k]
            d = Pp.get(f"L_frozen - {k}") if k not in ("L_frozen", "B_wait_Zwalk") else None
            zd = Pp.get("Z_published - B_wait_Zwalk") if k == "B_wait_Zwalk" else (Pp.get("Z_published - B_wait") if k == "B_wait" else None)
            rows.append([lab, NAMES[k], f"{s_['runs']:,}", f"{s_['not_entered']}", f"{s_['mean_abs_s']:.2f}", f"{s_['median_abs_s']:.2f}",
                         f"{s_['within_2s']:.1%}", "" if d is None else _ci(d), "" if zd is None else _ci(zd)])
    table(["Site / crosswalk / subset", "Curb rule", "Runs", "Did not enter", "Mean abs. error (s)", "Median (s)", "Within 2 s",
           "Local minus rule (s, 95% CI)", "Published minus rule (s, 95% CI)"], rows,
          "Table S6a. Curb-entry error of the local model, the published model and simple curb rules (post-hoc; same crossings and seeds; local "
          "walking parameters in every rule except the last). The last column compares the published model with waiting for P green, with "
          "local walking (Wait for P green) and with published walking (last row of each group). Runs that did not enter are left out of the paired differences. Subsets: approach start more than 5 s before the "
          "recorded entry; approach start outside P green (as-run signal).")
    rows = []
    for site, lab in (("first", "First site"), ("second", "Second site, all four")):
        d = R4[site]["L_frozen - Z_published (as run)"]
        S4_ = R4[site]["summary"]
        rows.append([lab, "Walk = P green (as tested)", _ci(d), f"{d['crossings']:,}", f"{S4_['Z_published']['runs'] - S4_['Z_published']['entered']}"])
        for s, t in SCEN.items():
            d = R4[site][f"L_frozen - Z_published | {s}"]
            rows.append([lab, t, _ci(d), f"{d['crossings']:,}", f"{S4_[f'Z_published|{s}']['runs'] - S4_[f'Z_published|{s}']['entered']}"])
        if X:
            d = X[site]["L - Z | S_H50b (R + cycle; unknown t_R at its lower bound)"]
            rows.append([lab, "Half of the cycles, alternative less favourable to the published model (red + one cycle; unknown time at its lower bound)",
                         _ci(d), f"{d['crossings']:,}", {"first": "653 of 2,139", "second": "2,600 of 9,396"}[site]])
            for k, t in (("L - Z | S_W7, without window-opens-in-P-green crossings", "First 7 s of P green, without windows opening in P green"),
                         ("L - Z | S_H50, without window-opens-in-P-green crossings", "Half of the cycles, without windows opening in P green")):
                d = X[site][k]; rows.append([lab, t, _ci(d), f"{d['crossings']:,}", ""])
    for site, g, lab in [("first", "all", "First site")] + [("second", c, f"Second site, {CWN[c]}") for c in ("A1", "A2", "B1", "B2")]:
        meta = R5["meta"]["north" if site == "first" else g]
        for k in (1, 2):
            d = R5[site][g]["paired"][f"L_frozen - Z_published | S_P{k}"]; sz = R5[site][g]["summary"][f"Z_published|S_P{k}"]
            m = meta[f"S_P{k}"]
            rows.append([lab, f"Walk follows phase {m['phase']} alone (R = {m['R_single']:.1f} s)", _ci(d), f"{d['crossings']:,}", f"{sz['not_entered']}"])
    for tag, lab in (("jan", "First site"), ("roadA_pos", "Second site, A1")):
        if tag in b5:
            d = b5[tag]["L_frozen - Z_stageL"]
            rows.append([lab, f"Published model with L = stage length ({b5[tag]['L_stage']:.1f} of {b5[tag]['L_full']:.1f} m); walk = P green", _ci(d),
                         f"{d['crossings']:,}", f"{b5[tag]['summary_stageL']['not_entered']}"])
    table(["Site", "Assumed walk indication or published-model variant", "Local minus published, curb entry (s, 95% CI)", "Crossings",
           "Published runs that did not enter"], rows,
          "Table S6b. Curb-entry comparison of the local and published models under assumed walk indications and published-model variants "
          "(post-hoc; coefficients unchanged unless stated). R is shortened by the lead, lengthened by the P green after a 7 s walk, or set to the "
          "single phase's median red. The median P green used, 33.9 s at the first site and 33.6 s and 42.5 s at the second, is taken over "
          "test-crossing signal windows and is the same when each cycle is counted once. In the half-cycle rows the time since the last shown walk "
          "is unknown for 27-57% of approach seconds on red; the main row reads it as zero (the published model's highest chance of leaving) with "
          "R unchanged, and the alternative row lengthens R by the median cycle (120 s) and sets the unknown time to the time since the window "
          "opened; there more published runs never left the curb, they drop out of the pairs, so that gap is understated. Excluded crossings "
          "with windows opening in P green: 11 at the first site, 13 at the second. Single-phase rows at the first site differ little because "
          "phases 4 and 8 change almost together there.")
