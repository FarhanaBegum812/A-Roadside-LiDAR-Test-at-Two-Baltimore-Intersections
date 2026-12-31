"""Build the Supplementary Materials (Methods S1-S3, Tables S1-S4, Figures S1-S2) from saved results.

  py -3.12 pedmodel/paper_supplement.py   -> output/paper/supplement/Supplementary_Materials.docx (+ .pdf via LibreOffice)
"""
import json
import os
import subprocess

from docx import Document
from docx.shared import Cm, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "output", "paper")
R = json.load(open(os.path.join(P, "posthoc", "posthoc_runs.json")))
S = json.load(open(os.path.join(P, "posthoc", "posthoc_signal.json")))
FZ = json.load(open(os.path.join(HERE, "output", "frozen_model_2026-11-24_14-33", "frozen_model.json")))["arms"]
JR = json.load(open(os.path.join(HERE, "output", "phase7_january_2026-11-24_22-04", "results.json")))["main (event hours out)"]
AR = json.load(open(os.path.join(HERE, "output", "phase7_argonne_2026-11-25_13-27", "results.json")))["main (event hours out)"]

doc = Document()
st = doc.styles["Normal"]; st.font.name = "Arial"; st.font.size = Pt(10)


def h(t, lvl=1):
    doc.add_heading(t, lvl)


def p(t):
    doc.add_paragraph(t)


def table(head, rows, caption):
    q = doc.add_paragraph(); q.add_run(caption.split(".")[0] + ".").bold = True; q.add_run(caption[len(caption.split(".")[0]) + 1:])
    tb = doc.add_table(rows=1, cols=len(head)); tb.style = "Table Grid"
    for i, x in enumerate(head):
        tb.rows[0].cells[i].text = x
    for r in rows:
        c = tb.add_row().cells
        for i, x in enumerate(r):
            c[i].text = str(x)
    doc.add_paragraph()


doc.add_heading("Supplementary Materials", 0)
p("Transferability of a Signalized-Crosswalk Pedestrian Model: A Roadside LiDAR Test at Two Baltimore Intersections")
p("Tables S1-S4 are descriptive summaries computed on 28 November 2026, after both test results had been released (scored and reported on "
  "24 November for January and 25 November for the second site), from the saved run files and from signal columns only; they change no test "
  "result. Table S6 reports post-hoc comparisons run after release (PROTOCOL, seventh and eighth rounds; all post-hoc rounds are listed in "
  "Methods S5).")

h("Methods S1. Model equations and parameters")
p("The model follows Zeng et al. (2017) (reference 1 below) and, for the clearance force, Zeng et al. (2014) (reference 2 below). The pedestrian moves under F = F_d + F_ped + F_trail + F_veh + F_b (+ F_S), integrated every 0.04 s, "
  "with the speed capped at the pedestrian's maximum speed v_max (normal draw, floor 1.0 m/s). F_d = (v_d e - v)/tau relaxes the velocity "
  "toward the desired speed v_d along the direction e to the destination. F_ped is the repulsion from other pedestrians, F_trail the "
  "attraction to the recent footprints of pedestrians walking ahead in the same direction, F_veh the repulsion from vehicle footprints and "
  "F_b the repulsion from the crosswalk boundaries; their functional forms and parameter values are those published by Zeng et al. (2017). "
  "Points the paper leaves open were coded as named rules and kept fixed across all models (PROTOCOL.md).")
p("Forces are per unit mass (m/s^2). Interaction forces, with the published parameter values of Zeng et al. (2017) used in every model "
  "(equation numbers of that paper in brackets):")
table(["Force", "Form as coded", "Parameters"], [
    ["Driving F_d (5)", "(v_d e - v) / tau", "v_d, tau below"],
    ["Pedestrians F_ped (9)-(17)", "sum over pedestrians in view (120 deg, 35 m) that share a conflict point ahead of both: A_r exp(-B_r b - B_rT T) w n, "
     "with b the semi-minor axis of the elliptical distance, T the difference of the two times to the conflict point, w = lambda + (1 - lambda)(1 + cos phi)/2 "
     "for pedestrians in front, n the gradient direction of b", "A_r = 1.28 m/s^2, B_r = 1.42 1/m, B_rT = 0.51 1/s, lambda = 0.1"],
    ["Footprints F_trail (32)", "attraction to the footprints (sampled every 0.2 s, lifetime 2 s) of leaders walking within 45 deg of the subject's direction: "
     "sum 0.2 A_fp exp(-B_fp d - age / T_fp) r/d", "A_fp = 0.23 m/s^2, B_fp = 0.55 1/m, T_fp = 2 s"],
    ["Vehicles F_veh (41)", "A_v exp(-B_v d) n from the nearest point of each vehicle footprint (rectangle), only while the pedestrian moves toward it", "A_v = 0.86 m/s^2, B_v = 0.36 1/m"],
    ["Boundaries F_b (42)", "inside the crosswalk band: A_br exp(-B_br d) toward the centre; outside while crossing: A_ba exp(B_ba min(d, 2 m)) back toward the band",
     "A_br = 0.35 m/s^2, B_br = 2.65 1/m, A_ba = 0.25 m/s^2, B_ba = 0.46 1/m"],
], "Table M0. Forces of the operational layer. Choices the paper leaves open (standing or parallel pedestrians, the anisotropy lambda, the capped pull-back outside the band) were coded as named rules, identical in every model.")
p("Desired speed: v_d = a_0 t_w + a_1 rho + a_2 + epsilon, epsilon ~ N(0, sigma^2), bounded below by 0.3 m/s and above by v_max, where "
  "v_max ~ N(2.33, 0.67) m/s with a 1.0 m/s floor (published values, both models). Relaxation time: tau ~ N(mu_tau, sd_tau) clamped at 0.5 s "
  "(lower draws are set to 0.5 s). With the local values mu_tau = 1.24 s, sd_tau = 1.05 s, about 24% of draws sit at the floor and the mean "
  "after clamping is 1.39 s; with the published values almost none do. Local desired speeds were fitted on roadway samples with no vehicle "
  "nearby; the density in that sample was low (median 0, 99th percentile 0.033 ped/m^2).")
p("Curb decision. Before entry, meeting P green anywhere on the approach sets the pedestrian to go, and a decision to go is final. A pedestrian not yet set to go decides once a second within 4 m of the curb while P green is off: P(go) = 1/(1 + exp(-V)), V = d_0 t_s + d_1 M_veh + d_2 L + d_3 "
  "+ d_4 S_XP + d_5 S_PX, with t_s = min(t_R, max(R - t_R, 0)), where R is the median red of the vehicle stage, so t_s is zero once the elapsed red exceeds R. d_2 keeps the published value -0.12 1/m because the development crosswalk has "
  "a single length (27.0 m); a_1 was fitted by unconstrained least squares.")
p("Clearance correction: a pedestrian who was on the roadway during P green and still is after it ends receives F_S = (A_s d + B_s) e "
  "while |v| < v_max, where d is the distance left to the far curb (m), A_s = 0.025 1/s^2 and B_s = 0.16 m/s^2, so F_S is an acceleration "
  "in m/s^2. The end of P green stands in for the pedestrian signal change, which is not logged.")

h("Methods S2. Median stop/restart decision (median-decision variant only)")
c = FZ["L_plus_C4_A3"]
p("On reaching the median refuge the pedestrian decides once whether to continue (arrival = 1) and, if stopped, decides once a second whether "
  "to restart (arrival = 0): P(proceed) = 1/(1 + exp(-V_m)), V_m = m_0 + m_arr arrival + m_ts t_s + m_veh M_veh + m_green [P green] "
  "+ m_c0 S_XP + m_c1 S_PX + m_gap g, where g is the earliest time (s) at which a moving vehicle (speed above 1.5 m/s), projected at constant velocity from its current centre, enters the "
  "far-lane band (from the far refuge edge to the far curb, crosswalk half-width plus 1 m); g is 0 if a vehicle is already inside and is capped at 10 s, with 10 s also assigned when no vehicle is projected to enter. A stopping pedestrian stands at a fixed distance "
  "before the far refuge edge, one distance for each walking direction along the crosswalk axis; at the second site the same values are applied by walking direction on A1. Coefficients were fitted on the development data:")
table(["Coefficient", "Value"], [["m_0 (constant)", f"{c['m_const']:.3f}"], ["m_arr (arrival)", f"{c['m_arr']:.3f}"], ["m_ts (t_s, time to the nearer end of the red; 0 on P green; 1/s)", f"{c['m_ts']:.4f}"],
                                 ["m_veh (nearest vehicle stopped)", f"{c['m_veh']:.3f}"], ["m_green (P green)", f"{c['m_green']:.3f}"],
                                 ["m_c0 (after X, before P)", f"{c['m_c0']:.3f}"], ["m_c1 (after P, before X)", f"{c['m_c1']:.3f}"],
                                 ["m_gap (far-lane gap, 1/s)", f"{c['m_gap']:.4f}"], ["stop position, first walking direction (m before far refuge edge)", f"{c['med_stop_pos']:.2f}"],
                                 ["stop position, opposite direction (m)", f"{c['med_stop_neg']:.2f}"]], "Table M1. Fitted coefficients of the median decision.")

h("Methods S3. Input and outcome definitions")
table(["Quantity", "Definition"], [
    ["t_w", "entry-start runs: recorded time below 0.3 m/s within 4 m of the curb before the curb entry (sample gaps capped at 0.5 s); approach-start runs: simulated time below 0.3 m/s from the run start to entry, with no distance condition"],
    ["rho", "pedestrians within 5 m divided by the area of that circle (ped/m^2)"],
    ["M_veh", "1 if the nearest vehicle within 35 m moves slower than 0.5 m/s, else 0"],
    ["Signal stage", "P green: both parallel through phases green; X green: a conflicting through phase green; otherwise after P before X, or after X before P"],
    ["R", "median red length of the parallel phase pair on the development timeline (86.0 s at the first site); per pair at the second site"],
    ["Curb entry, far-lane entry, far-curb exit", "times the path crosses the near curb line, the far refuge edge, and the far curb line"],
    ["Recorded stopper", "a continuous stop of at least 1 s below 0.3 m/s inside the median band after the curb entry"],
    ["Incomplete run", "approach-start run with no curb entry by 89 s after the recorded far-curb exit; entry-start run with no outcome within 60 s on the crosswalk"],
    ["Position RMSE", "root mean square distance between simulated and recorded positions at the recorded timestamps that fall within the simulated run (simulated positions interpolated); this window can extend past the recorded far-curb exit and can differ between models"],
    ["Speed RMSE", "the same over recorded timestamps within the simulated run and no later than the recorded far-curb exit"],
    ["PET", "smallest time between the pedestrian and a moving vehicle (speed and net movement above 1.5 m/s) at a point of the pedestrian's path covered by the vehicle footprint enlarged by 0.5 m"],
], "Table M2. Definitions used by the replay and the scoring.")

h("Table S1. Sample flow")
H, A = R["Hillen"], R["Second site"]
hf, af = H["flow"], A["flow"]
table(["Step", "First site (January 2026)", "Second site (8-30 Nov 2025)"], [
    ["Complete crossings indexed", f"{hf['crossings_indexed']:,}", f"{af['crossings_indexed']:,}"],
    ["Signal-eligible", f"{hf['eligible']:,}", f"{af['eligible']:,}"],
    ["... in hours flagged by the volume rule (analysed separately)", f"{hf['eligible_in_flagged_hours']:,}", f"{af['eligible_in_flagged_hours']:,}"],
    ["Main population (eligible, outside flagged hours)", f"{hf['eligible'] - hf['eligible_in_flagged_hours']:,}", f"{af['eligible'] - af['eligible_in_flagged_hours']:,}"],
    ["... without a recorded crossing of both curb lines (no run)", f"{hf['eligible'] - hf['eligible_in_flagged_hours'] - hf['main_population_crossings_with_runs']:,}",
     f"{af['eligible'] - af['eligible_in_flagged_hours'] - af['main_population_crossings_with_runs']:,} (mostly one walking direction at A1 and B1)"],
    ["Main-population crossings with approach-start runs", f"{hf['main_population_crossings_with_runs']:,}", f"{af['main_population_crossings_with_runs']:,}"],
    ["... of which no entry-start run (side entries and entries that could not be placed on the curb line)", f"{hf['main_population_crossings_with_runs'] - hf['entry_crossings']:,}",
     f"{af['main_population_crossings_with_runs'] - af['entry_crossings']:,}"],
    ["Curb-entry test, paired runs (crossings)", f"{JR['J1']['runs']:,} ({JR['J1']['crossings']:,}); published model did not enter in {H['approach_runs_not_entering']['Z_published']}",
     f"{AR['J1']['runs']:,} ({AR['J1']['crossings']:,}); published model did not enter in {A['approach_runs_not_entering']['Z_published']}"],
    ["Entry-start crossings (runs)", f"{hf['entry_crossings']:,} ({hf['entry_runs']:,})", f"{af['entry_crossings']:,} ({af['entry_runs']:,})"],
    ["Walking test, paired runs (crossings), far-lane entry", f"{JR['J2']['runs']:,} ({JR['J2']['crossings']:,})", f"{AR['J2']['runs']:,} ({AR['J2']['crossings']:,}), crosswalk A1"],
    ["Median-decision test, paired runs (crossings)", f"{JR['J3']['runs']:,} ({JR['J3']['crossings']:,})", f"{AR['J3']['runs']:,} ({AR['J3']['crossings']:,}), crosswalk A1"],
    ["Curb-to-curb paired runs (crossings)", f"{JR['J2_curb_to_curb']['runs']:,} ({JR['J2_curb_to_curb']['crossings']:,})", f"{AR['J2_curb_to_curb']['runs']:,} ({AR['J2_curb_to_curb']['crossings']:,})"],
    ["Entry-start runs without far-curb exit: local / local + median decision / published",
     " / ".join(str(H["incomplete_entry_runs"][k]["no_far_curb"]) for k in ("L_frozen", "L_plus_C4", "Z_published")),
     " / ".join(str(A["incomplete_entry_runs"][k]["no_far_curb"]) for k in ("L_frozen", "L_plus_C4", "Z_published"))],
    ["Entry-start runs without far-lane entry: local / local + median decision / published",
     " / ".join(str(H["incomplete_entry_runs"][k]["no_far_lane_entry"]) for k in ("L_frozen", "L_plus_C4", "Z_published")),
     " / ".join(str(A["incomplete_entry_runs"][k]["no_far_lane_entry"]) for k in ("L_frozen", "L_plus_C4", "Z_published")) + " (A1)"],
], "Table S1. Sample flow at both sites (main population).")

h("Table S2. Second site: curb entry by crosswalk")
rows = []
for lab, length in (("A1", "26.5"), ("A2", "24.5"), ("B1", "13.5"), ("B2", "9.0")):
    x = A["per_crosswalk"][lab]
    for arm in ("L_frozen", "Z_published"):
        y = x[arm]
        rows.append([f"{lab} ({length} m)", {"L_frozen": "Local", "Z_published": "Published"}[arm], f"{y['median_signed']:+.2f}", f"{y['p10']:+.1f} / {y['p90']:+.1f}", f"{y['share_more_than_5s_early']:.1%}",
                     f"{y['entries_on_X_green']:.1%}", f"{x['recorded_entries_on_X_green']:.1%}" if arm == "L_frozen" else ""])
table(["Crosswalk", "Model", "Median signed error (s)", "p10 / p90 (s)", "Runs > 5 s early", "Entries on X green", "Recorded on X green"], rows,
      "Table S2. Curb-entry timing by crosswalk at the second site (curb-entry runs; error = simulated minus recorded).")

h("Table S3. Signal-stage timing")
rows = []
for k, v in S.items():
    rows.append([k.replace(" | ", ", ").replace("Hillen", "First site"), v["cycles"], v["cycle"][0], v["P"][0], v["PX"][0], v["X"][0], v["XP"][0],
                 f"{v['XP_one'][0]} ({v['share_XP_with_one_parallel_green']:.0%})"])
table(["Data, crosswalk pair", "Cycles", "Cycle (s)", "P green (s)", "After P, before X (s)", "X green (s)", "After X, before P (s)",
       "One parallel phase green in after X, before P: median s (share of cycles)"], rows,
      "Table S3. Medians over cycles between 06:00 and 22:00 (two consecutive 5-min files per hour, every day; signal columns only). This daytime sample differs slightly from the all-hours medians used as model inputs (R = 86.0 s at the first site; 80.7 s and 78.3 s for the second site's 4+8 and 2+6 pairs; P green 41.6 s for 2+6). P green is the time with both parallel through phases green; R is the median time from the end to the next start of that state. At the second site P green on the A crosswalks (phases 4+8) is actuated to about 33.3 s or about 39.4 s per cycle, so its median depends on the hours sampled: 38.3 s in this sample, 33.6 s over the cycles overlapping test crossings (used for the walk-timing scenarios).")

h("Table S4. Crossing-level and day-clustered intervals")
rows = []
for site, crossing, day in (("First site", JR, H["day_clustered"]), ("Second site", AR, A["day_clustered"])):
    for k, kk in (("J1", "J1"), ("J2", "J2"), ("J2 curb-to-curb", "J2_curb_to_curb"), ("J3", "J3"), ("J3 stoppers", "J3_recorded_stoppers"), ("J3 walk-throughs", "J3_recorded_walkthroughs")):
        lab_ = {"J1": "Curb entry", "J2": "Far-lane entry", "J2 curb-to-curb": "Curb-to-curb time", "J3": "Median decision",
                "J3 stoppers": "Median decision, recorded stoppers", "J3 walk-throughs": "Median decision, recorded walk-throughs"}[k]
        a, b = crossing[kk], day[k]
        rows.append([site, lab_, f"{a['est']:+.2f}", f"{a['lo']:+.2f} to {a['hi']:+.2f}", f"{b['lo']:+.2f} to {b['hi']:+.2f} ({b['clusters']} days)"])
table(["Site", "Comparison", "Estimate (s)", "95% CI, crossings resampled (protocol)", "95% CI, days resampled (sensitivity)"], rows,
      "Table S4. Paired differences with the protocol's crossing-level bootstrap and a day-level bootstrap (2,000 resamples, seed 2026).")

h("Table S5. Parameter uncertainty")
CP = json.load(open(os.path.join(HERE, "output", "phase5_curb_cues_2026-11-22_23-41", "curb_params.json")))
WP = json.load(open(os.path.join(HERE, "output", "phase5_walk_2026-11-23_02-32", "walk_params.json")))
se = dict(zip(["d3", "d0", "d1", "d4", "d5"], CP["all_days"]["se"]))
def fr(D, k):
    v = [f[k] for f in D["by_fold"].values()]
    return f"{min(v):.4g} to {max(v):.4g}"
rows = [[k, f"{CP['all_days'][k]:.4g}", f"{se[k]:.3g}", fr(CP, k)] for k in ("d0", "d1", "d3", "d4", "d5")]
rows += [[k, f"{WP['all_days'][k]:.4g}", "", fr(WP, k)] for k in ("a0", "a1", "a2", "sd_vd")]
table(["Parameter", "All development days", "Standard error", "Range over the 5 folds"], rows,
      "Table S5. Local-model parameters: estimate on all development days, maximum-likelihood standard error (curb decision) and range of the five fold estimates. d3 is the constant with d2 held at -0.12 1/m. a1 was fitted by unconstrained least squares where pedestrian density was low (99th percentile 0.033 ped/m^2).")

import paper_supplement_s4 as S4M
S4M.add(h, p, table, P)

h("References")
for i_, (au, ti, jo, yr, vo, pg, doi) in enumerate((
        ("Zeng, W.; Chen, P.; Yu, G.; Wang, Y.", "Specification and calibration of a microscopic model for pedestrian dynamic simulation at signalized intersections: A hybrid approach.", "Transp. Res. Part C Emerg. Technol.", "2017", "80", "37-70", "10.1016/j.trc.2017.04.009"),
        ("Zeng, W.; Chen, P.; Nakamura, H.; Iryo-Asano, M.", "Application of social force model to pedestrian behavior analysis at signalized crosswalk.", "Transp. Res. Part C Emerg. Technol.", "2014", "40", "143-159", "10.1016/j.trc.2014.01.007")), 1):
    q_ = doc.add_paragraph(f"{i_}. {au} {ti} ")
    q_.add_run(jo).italic = True; q_.add_run(" "); q_.add_run(yr).bold = True; q_.add_run(", "); q_.add_run(vo).italic = True
    q_.add_run(f", {pg}. https://doi.org/{doi}")

for f, cap in (("FigureS1.png", "Figure S1. Unknown-signal intervals in the January 2026 phase logs (first site)."),
               ("FigureS2.png", "Figure S2. Second site: crossings with and without a recorded crossing of both curbs, by crosswalk and walking direction.")):
    doc.add_picture(os.path.join(P, "figures", "submission", f), width=Cm(16)); doc.add_paragraph(cap)

out = os.path.join(P, "supplement", "Supplementary_Materials.docx"); doc.save(out)
subprocess.run([r"C:\Program Files\LibreOffice\program\soffice.exe", "--headless", "--convert-to", "pdf", out, "--outdir", os.path.dirname(out)], check=False)
print("wrote", out)
