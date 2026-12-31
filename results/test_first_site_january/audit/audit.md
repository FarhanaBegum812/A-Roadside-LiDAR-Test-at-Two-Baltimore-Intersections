# January run audit (PROTOCOL Post-run audit)

**Verdict: NOT CLEAN** - held: every J including any of the 1 crossings with a signal discrepancy (sensitivity below)

Estimates: reproduced.

## 1 Population

- calendar_hours: 744
- jobs_match_calendar: True
- ctx_hours_match_calendar: True
- win_hours_match_calendar: True
- ctx_extra: []
- ctx_missing: []
- win_extra: []
- win_missing: []
- bad_keys: []
- hours_phase2_vs_context_differ: []
- n_hours_differ: 0
- unmatched_crossings: 0
- north_episodes: 1458
- duplicate_episode_ids: 0
- eligibility_rows_match: True
- eligibility_differs: 0
- event_hours: [('2026-01-21', 9), ('2026-01-21', 10), ('2026-01-21', 12), ('2026-01-21', 13), ('2026-01-21', 14), ('2026-01-21', 16), ('2026-01-22', 9), ('2026-01-22', 10), ('2026-01-22', 12), ('2026-01-22', 13), ('2026-01-22', 14), ('2026-01-22', 15), ('2026-01-23', 9), ('2026-01-23', 10), ('2026-01-23', 11), ('2026-01-23', 12), ('2026-01-23', 13), ('2026-01-23', 14), ('2026-01-23', 15), ('2026-01-23', 16), ('2026-01-23', 17)]
- event_hours_match_run: True
- ok: True

## 2 Keys

- eligible_crossings_by_class: {'runnable': 909, 'side entry': 164, 'no recorded curb crossing': 88}
- L_frozen/approach: {'rows': 3219, 'expected': 3219, 'duplicates': 0, 'missing_rows': 0, 'unexpected_rows': 0, 'simulated_failure_no_curb_entry': 1}
- Z_published/approach: {'rows': 3219, 'expected': 3219, 'duplicates': 0, 'missing_rows': 0, 'unexpected_rows': 0, 'simulated_failure_no_curb_entry': 12}
- L_frozen/entry: {'rows': 2727, 'expected': 2727, 'duplicates': 0, 'missing_rows': 0, 'unexpected_rows': 0, 'simulated_failure_no_far_lane_entry': 3, 'simulated_failure_no_far_curb': 7}
- Z_published/entry: {'rows': 2727, 'expected': 2727, 'duplicates': 0, 'missing_rows': 0, 'unexpected_rows': 0, 'simulated_failure_no_far_lane_entry': 20, 'simulated_failure_no_far_curb': 149}
- L_plus_C4_A3/entry: {'rows': 2727, 'expected': 2727, 'duplicates': 0, 'missing_rows': 0, 'unexpected_rows': 0, 'simulated_failure_no_far_lane_entry': 6, 'simulated_failure_no_far_curb': 15}
- pair L_frozen/approach vs Z_published/approach: same keys: True
- pair L_frozen/entry vs Z_published/entry: same keys: True
- pair L_plus_C4_A3/entry vs L_frozen/entry: same keys: True
- ok: True

## 3 Signal inputs

- stored_entries: 36418
- distinct_times: 25604
- conflicting_times: 0
- empty_histories: 0
- state_mismatch_at_offset: 0
- state_mismatch_unresolved_at_frame_time: 0
- missing_transitions: 1
- spurious_transitions: 0
- histories_starting_late: 1
- transitions_at_first_entry (frozen reader, as in development; counted, not flagged): 797
- transition_delay_max_s: 0.004998922348022461
- affected_crossings_by_check: {'conflict': 0, 'state': 0, 'empty': 0, 'late_start': 1, 'missing': 1, 'spurious': 0}
- affected_crossings_union: 1
- ok: False

## 4 Diagnostics (impact unmeasured)

- eligible_windows_past_feb1: 0
- jan26_gap_signal_history_window: 0
- jan26_gap_movement_span: 0
- crossings_with_vehicle_sample_gap_over_0.5s: 183
- longest_vehicle_sample_gap_s: 60.2

## 5 Estimates (independent implementation; full exclusion table)


| part | comparison | mean diff | 95 % CI | crossings | paired runs | rows in one arm only | outcome missing: first / second / both | signal-affected crossings included | pass | reproduces report |
|---|---|---|---|---|---|---|---|---|---|---|
| main (event hours out) | J1 | -10.071141 | -11.431389 to -8.799422 | 712 | 2133 | 0 | 0 / 6 / 0 | 1 | True | True |
| main (event hours out) | J1_side_entries_out | -10.021756 | -11.586559 to -8.615184 | 554 | 1659 | 0 | 0 / 6 / 0 | 1 | True | True |
| main (event hours out) | J2 | -1.503513 | -1.806907 to -1.201153 | 603 | 1790 | 0 | 3 / 16 / 0 | 1 | True | True |
| main (event hours out) | J2_curb_to_curb | -2.192357 | -2.545198 to -1.806652 | 602 | 1709 | 0 | 3 / 94 / 3 | 1 | True | True |
| main (event hours out) | J2_position_rmse | -1.539505 | -1.718830 to -1.362460 | 603 | 1809 | 0 | 0 / 0 / 0 | 1 | True | True |
| main (event hours out) | J3 | +0.046359 | -0.142324 to +0.234995 | 603 | 1804 | 0 | 2 / 0 / 3 | 1 | False | True |
| main (event hours out) | J3_recorded_stoppers | -1.686706 | -2.219001 to -1.223833 | 149 | 442 | 0 | 2 / 0 / 3 | 0 | True | True |
| main (event hours out) | J3_recorded_walkthroughs | +0.608778 | +0.453733 to +0.776568 | 454 | 1362 | 0 | 0 / 0 / 0 | 1 | False | True |
| event hours | J1 | -10.964956 | -13.026390 to -9.022087 | 360 | 1074 | 0 | 0 / 5 / 1 | 0 | True | True |
| event hours | J1_side_entries_out | -9.561456 | -11.790884 to -7.369695 | 270 | 810 | 0 | 0 / 0 / 0 | 0 | True | True |
| event hours | J2 | -1.751917 | -2.225986 to -1.292502 | 306 | 914 | 0 | 0 / 4 / 0 | 0 | True | True |
| event hours | J2_curb_to_curb | -2.338164 | -2.978264 to -1.728151 | 306 | 866 | 0 | 0 / 51 / 1 | 0 | True | True |
| event hours | J2_position_rmse | -1.679588 | -1.950472 to -1.413135 | 306 | 918 | 0 | 0 / 0 / 0 | 0 | True | True |
| event hours | J3 | -0.089744 | -0.407512 to +0.225902 | 306 | 917 | 0 | 1 / 0 / 0 | 0 | False | True |
| event hours | J3_recorded_stoppers | -2.075490 | -3.020873 to -1.263420 | 74 | 221 | 0 | 1 / 0 / 0 | 0 | True | True |
| event hours | J3_recorded_walkthroughs | +0.540787 | +0.298845 to +0.803657 | 232 | 696 | 0 | 0 / 0 / 0 | 0 | False | True |

Sensitivity (beside the registered result, never in place of it): without the 1 crossings with any signal discrepancy.

| part | comparison | mean diff | 95 % CI | crossings | pass |
|---|---|---|---|---|---|
| main (event hours out) | J1 | -10.085 | -11.461 to -8.742 | 711 | True |
| main (event hours out) | J1_side_entries_out | -10.040 | -11.595 to -8.638 | 553 | True |
| main (event hours out) | J2 | -1.490 | -1.783 to -1.201 | 602 | True |
| main (event hours out) | J2_curb_to_curb | -2.194 | -2.546 to -1.827 | 601 | True |
| main (event hours out) | J2_position_rmse | -1.538 | -1.723 to -1.367 | 602 | True |
| main (event hours out) | J3 | +0.046 | -0.136 to +0.245 | 602 | False |
| main (event hours out) | J3_recorded_stoppers | -1.687 | -2.219 to -1.224 | 149 | True |
| main (event hours out) | J3_recorded_walkthroughs | +0.610 | +0.458 to +0.773 | 453 | False |
| event hours | J1 | -10.965 | -13.026 to -9.022 | 360 | True |
| event hours | J1_side_entries_out | -9.561 | -11.791 to -7.370 | 270 | True |
| event hours | J2 | -1.752 | -2.226 to -1.293 | 306 | True |
| event hours | J2_curb_to_curb | -2.338 | -2.978 to -1.728 | 306 | True |
| event hours | J2_position_rmse | -1.680 | -1.950 to -1.413 | 306 | True |
| event hours | J3 | -0.090 | -0.408 to +0.226 | 306 | False |
| event hours | J3_recorded_stoppers | -2.075 | -3.021 to -1.263 | 74 | True |
| event hours | J3_recorded_walkthroughs | +0.541 | +0.299 to +0.804 | 232 | False |
