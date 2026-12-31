# Argonne run audit

**Verdict: NOT CLEAN** (population True, keys True, signal False, estimates reproduced True)

## Population

- calendar_hours: 552
- jobs_match_calendar: True
- win_hours_match_calendar: True
- event_hours_match_run: True
- roadA_pos: ctx hours match calendar: True
- roadA_pos: hours where Phase 2 and contexts differ: 0
- roadA_pos: eligibility differs: 0
- roadA_neg: ctx hours match calendar: True
- roadA_neg: hours where Phase 2 and contexts differ: 0
- roadA_neg: eligibility differs: 0
- roadB_pos: ctx hours match calendar: True
- roadB_pos: hours where Phase 2 and contexts differ: 0
- roadB_pos: eligibility differs: 0
- roadB_neg: ctx hours match calendar: True
- roadB_neg: hours where Phase 2 and contexts differ: 0
- roadB_neg: eligibility differs: 0

## Keys

- roadA_pos L_frozen/approach: {'rows': 4638, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_pos Z_published/approach: {'rows': 4638, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_pos L_frozen/entry: {'rows': 4545, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_pos Z_published/entry: {'rows': 4545, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_pos L_plus_C4_A3/entry: {'rows': 4545, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_neg L_frozen/approach: {'rows': 2538, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_neg Z_published/approach: {'rows': 2538, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_neg L_frozen/entry: {'rows': 2532, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_neg Z_published/entry: {'rows': 2532, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadA_neg L_plus_C4_A3/entry: {'rows': 2532, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_pos L_frozen/approach: {'rows': 1869, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_pos Z_published/approach: {'rows': 1869, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_pos L_frozen/entry: {'rows': 1851, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_pos Z_published/entry: {'rows': 1851, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_pos L_plus_C4_A3/entry: {'rows': 1851, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_neg L_frozen/approach: {'rows': 351, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_neg Z_published/approach: {'rows': 351, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_neg L_frozen/entry: {'rows': 351, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_neg Z_published/entry: {'rows': 351, 'duplicates': 0, 'missing': 0, 'unexpected': 0}
- roadB_neg L_plus_C4_A3/entry: {'rows': 351, 'duplicates': 0, 'missing': 0, 'unexpected': 0}

## Signal inputs

- conflicting_times: 0
- empty_histories: 0
- state_vs_columns_mismatch: 7
- eligible_window_overlaps_unknown: 0
- stored_times: 82780

## Estimates

- main (event hours out) / J1: -8.674074 [-9.206027, -8.140534], 3132 crossings, reproduces True
- main (event hours out) / J1_side_entries_out: -8.445045 [-9.010938, -7.901427], 2895 crossings, reproduces True
- main (event hours out) / J2: -1.647460 [-1.840516, -1.449088], 1511 crossings, reproduces True
- main (event hours out) / J2_curb_to_curb: -2.523087 [-2.664437, -2.377010], 3087 crossings, reproduces True
- main (event hours out) / J2_position_rmse: -0.841862 [-0.889808, -0.794482], 3093 crossings, reproduces True
- main (event hours out) / J3: +0.378324 [+0.244683, +0.513990], 1515 crossings, reproduces True
- main (event hours out) / J3_recorded_stoppers: -1.054388 [-1.385089, -0.743937], 387 crossings, reproduces True
- main (event hours out) / J3_recorded_walkthroughs: +0.867625 [+0.728434, +1.005459], 1128 crossings, reproduces True
- main (event hours out) / J1 roadA_pos: -11.194701 [-11.894833, -10.477387], 1546 crossings, reproduces True
- main (event hours out) / J2 roadA_pos: -1.647460 [-1.840516, -1.449088], 1511 crossings, reproduces True
- main (event hours out) / J1 roadA_neg: -8.026358 [-9.001256, -7.164604], 846 crossings, reproduces True
- main (event hours out) / J2 roadA_neg: +nan [+nan, +nan], 0 crossings, reproduces True
- main (event hours out) / J1 roadB_pos: -3.281038 [-4.716106, -1.976628], 623 crossings, reproduces True
- main (event hours out) / J2 roadB_pos: +nan [+nan, +nan], 0 crossings, reproduces True
- main (event hours out) / J1 roadB_neg: -8.792611 [-12.265727, -5.642961], 117 crossings, reproduces True
- main (event hours out) / J2 roadB_neg: +nan [+nan, +nan], 0 crossings, reproduces True
