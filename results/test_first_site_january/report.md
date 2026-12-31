# Phase 7: January 2026 locked test 1 (J1-J3)

North crossings (complete, crossing rule) in January: 1,458; signal window overlaps an unknown interval (left out): 297 (20.4%); eligible: 1,161, of which in event hours: 399 (reported separately). Event hours: [('2026-01-21', 9), ('2026-01-21', 10), ('2026-01-21', 12), ('2026-01-21', 13), ('2026-01-21', 14), ('2026-01-21', 16), ('2026-01-22', 9), ('2026-01-22', 10), ('2026-01-22', 12), ('2026-01-22', 13), ('2026-01-22', 14), ('2026-01-22', 15), ('2026-01-23', 9), ('2026-01-23', 10), ('2026-01-23', 11), ('2026-01-23', 12), ('2026-01-23', 13), ('2026-01-23', 14), ('2026-01-23', 15), ('2026-01-23', 16), ('2026-01-23', 17)]. Signal check: 0 mismatches at 25,604 stored signal changes. R = 86.0 s; 3 seeds; frozen code unchanged.

## main (event hours out)

Paired differences: mean over runs of |error| (or RMSE) in the first arm minus the second; negative = the first arm is closer to the recording. Pass (D4) = 95 % CI below 0.

- **J1 curb (L_frozen - Z_published, from the approach), |curb-entry time error|**: -10.07 s (95 % CI -11.43 to -8.80); 712 crossings, 2133 paired runs, 6 left out -> **PASS**. Side entries out: -10.02 s (95 % CI -11.59 to -8.62); 554 crossings, 1659 paired runs, 6 left out.
- **J2 walking (L_frozen - Z_published, from the entry), |far-lane entry time error|**: -1.50 s (95 % CI -1.81 to -1.20); 603 crossings, 1790 paired runs, 19 left out -> **PASS**. Curb-to-curb: -2.19 s (95 % CI -2.55 to -1.81); 602 crossings, 1709 paired runs, 100 left out. Position RMSE: -1.54 m (95 % CI -1.72 to -1.36); 603 crossings, 1809 paired runs, 0 left out.
- **J3 C4 (L_plus_C4_A3 - L_frozen, from the entry), |far-lane entry time error|**: +0.05 s (95 % CI -0.14 to +0.23); 603 crossings, 1804 paired runs, 5 left out -> **does not support C4**. Recorded stoppers: -1.69 s (95 % CI -2.22 to -1.22); 149 crossings, 442 paired runs, 5 left out. Recorded walk-throughs: +0.61 s (95 % CI +0.45 to +0.78); 454 crossings, 1362 paired runs, 0 left out.

Entry stage at the curb (J1 runs; recorded = per crossing):

| | P green | after X, before P | after P, before X | X green | did not enter | within 2 s | median error s |
|---|---|---|---|---|---|---|---|
| recorded | 31.6% | 39.8% | 11.2% | 17.4% | | | |
| L_frozen | 29.3% | 40.5% | 10.1% | 20.1% | 0.0% | 40.0% | -1.0 |
| Z_published | 78.5% | 12.7% | 3.9% | 4.6% | 0.3% | 24.7% | 8.3 |

Walking (entry runs): | arm | runs | no far-lane entry | no far-curb | far-lane err median (abs median) s | curb-to-curb err median s | position RMSE median m | two-stage runs (recorded crossings) |
|---|---|---|---|---|---|---|---|
| L_frozen | 1809 | 3 | 6 | -1.29 (2.69) | -1.69 | 3.73 | 0.1% (24.7%) |
| Z_published | 1809 | 16 | 97 | 0.12 (3.54) | 1.21 | 4.42 | 4.7% (24.7%) |
| L_plus_C4_A3 | 1809 | 5 | 8 | -0.52 (2.85) | -0.67 | 3.74 | 21.5% (24.7%) |

Diagnostics by local hour band (paired primary differences):

| hours | J1 | J2 | J3 |
|---|---|---|---|
| 00-07 | -14.84 (-20.08 to -10.53), 56 | -1.98 (-2.87 to -1.14), 52 | +0.71 (-0.10 to +1.42), 52 |
| 07-10 | -8.75 (-12.10 to -5.87), 126 | -1.10 (-1.70 to -0.49), 89 | -0.26 (-0.79 to +0.18), 89 |
| 10-16 | -9.34 (-11.64 to -7.26), 240 | -1.50 (-1.98 to -1.03), 205 | +0.02 (-0.33 to +0.38), 205 |
| 16-19 | -9.36 (-12.33 to -6.64), 167 | -1.50 (-2.17 to -0.86), 155 | -0.17 (-0.51 to +0.15), 155 |
| 19-24 | -11.63 (-15.24 to -8.05), 123 | -1.62 (-2.31 to -0.96), 102 | +0.36 (+0.01 to +0.71), 102 |

## event hours

Paired differences: mean over runs of |error| (or RMSE) in the first arm minus the second; negative = the first arm is closer to the recording. Pass (D4) = 95 % CI below 0.

- **J1 curb (L_frozen - Z_published, from the approach), |curb-entry time error|**: -10.96 s (95 % CI -13.03 to -9.02); 360 crossings, 1074 paired runs, 6 left out -> **PASS**. Side entries out: -9.56 s (95 % CI -11.79 to -7.37); 270 crossings, 810 paired runs, 0 left out.
- **J2 walking (L_frozen - Z_published, from the entry), |far-lane entry time error|**: -1.75 s (95 % CI -2.23 to -1.29); 306 crossings, 914 paired runs, 4 left out -> **PASS**. Curb-to-curb: -2.34 s (95 % CI -2.98 to -1.73); 306 crossings, 866 paired runs, 52 left out. Position RMSE: -1.68 m (95 % CI -1.95 to -1.41); 306 crossings, 918 paired runs, 0 left out.
- **J3 C4 (L_plus_C4_A3 - L_frozen, from the entry), |far-lane entry time error|**: -0.09 s (95 % CI -0.41 to +0.23); 306 crossings, 917 paired runs, 1 left out -> **does not support C4**. Recorded stoppers: -2.08 s (95 % CI -3.02 to -1.26); 74 crossings, 221 paired runs, 1 left out. Recorded walk-throughs: +0.54 s (95 % CI +0.30 to +0.80); 232 crossings, 696 paired runs, 0 left out.

Entry stage at the curb (J1 runs; recorded = per crossing):

| | P green | after X, before P | after P, before X | X green | did not enter | within 2 s | median error s |
|---|---|---|---|---|---|---|---|
| recorded | 31.7% | 45.3% | 15.8% | 7.2% | | | |
| L_frozen | 27.1% | 43.2% | 13.1% | 16.5% | 0.1% | 35.1% | -2.1 |
| Z_published | 78.9% | 9.7% | 6.6% | 4.3% | 0.6% | 22.3% | 11.3 |

Walking (entry runs): | arm | runs | no far-lane entry | no far-curb | far-lane err median (abs median) s | curb-to-curb err median s | position RMSE median m | two-stage runs (recorded crossings) |
|---|---|---|---|---|---|---|---|
| L_frozen | 918 | 0 | 1 | -1.23 (3.01) | -1.39 | 3.87 | 0.0% (24.2%) |
| Z_published | 918 | 4 | 52 | 0.28 (3.75) | 1.78 | 4.58 | 6.2% (24.2%) |
| L_plus_C4_A3 | 918 | 1 | 7 | -0.56 (3.09) | -0.52 | 3.79 | 18.2% (24.2%) |

Diagnostics by local hour band (paired primary differences):

| hours | J1 | J2 | J3 |
|---|---|---|---|
| 00-07 | - | - | - |
| 07-10 | -2.71 (-5.25 to -0.02), 36 | -1.04 (-2.42 to +0.19), 26 | -0.19 (-0.54 to +0.11), 26 |
| 10-16 | -12.09 (-14.77 to -9.66), 288 | -2.02 (-2.55 to -1.51), 246 | +0.02 (-0.36 to +0.37), 246 |
| 16-19 | -10.29 (-16.35 to -4.80), 36 | -0.36 (-2.00 to +1.17), 34 | -0.81 (-2.12 to +0.15), 34 |
| 19-24 | - | - | - |

Limits stated with every result (PROTOCOL D1): C2 is a correction, not a clearance behavior; far-lane exposure after P green is understated (4.7 vs 5.3 s on development data); close-pass levels from the open-loop replay are about twice the recorded ones. PET by vehicle movement and term / break are diagnostics still to be added.
