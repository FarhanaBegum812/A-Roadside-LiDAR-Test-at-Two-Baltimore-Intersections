# January diagnostics (not part of the locked J1-J3 decisions)

Paired primary differences, first arm minus second, mean over runs of |error| in s (95 % CI, crossings); negative = the first arm is closer to the recording. J1 = L_frozen - Z_published from the approach (curb entry); J2 = L_frozen - Z_published from the curb entry (far-lane entry); J3 = L_plus_C4_A3 - L_frozen from the curb entry (far-lane entry). Main population: hours flagged by the pre-specified volume rule left out.

## By academic period

Break = Jan 1-20 (winter break; winter session classes ran Jan 5-20). Term = from Wednesday, Jan 21, the first day of spring classes. The 21 flagged hours (Jan 21-23, daytime) are all term weekdays and are shown on their own line. Jan 16 ~16 h to Jan 21 ~11 h is mostly out under the signal rule.

| period | J1 | J2 | J3 |
|---|---|---|---|
| break (Jan 1-20) | -9.87 (-11.78 to -8.19), 400 | -1.44 (-1.81 to -1.11), 335 | -0.13 (-0.39 to +0.13), 335 |
| term weekday | -10.21 (-12.60 to -8.10), 269 | -1.53 (-2.08 to -1.03), 235 | +0.30 (-0.01 to +0.59), 235 |
| term weekend | -11.01 (-17.60 to -4.97), 43 | -1.91 (-2.99 to -0.82), 33 | +0.08 (-0.34 to +0.54), 33 |
| flagged hours (Jan 21-23) | -10.96 (-13.03 to -9.02), 360 | -1.75 (-2.23 to -1.29), 306 | -0.09 (-0.41 to +0.23), 306 |

## By local time of day (main population)

| hours | J1 | J2 | J3 |
|---|---|---|---|
| 00-07 | -14.84 (-20.08 to -10.53), 56 | -1.98 (-2.87 to -1.14), 52 | +0.71 (-0.10 to +1.42), 52 |
| 07-10 | -8.75 (-12.10 to -5.87), 126 | -1.10 (-1.70 to -0.49), 89 | -0.26 (-0.79 to +0.18), 89 |
| 10-16 | -9.34 (-11.64 to -7.26), 240 | -1.50 (-1.98 to -1.03), 205 | +0.02 (-0.33 to +0.38), 205 |
| 16-19 | -9.36 (-12.33 to -6.64), 167 | -1.50 (-2.17 to -0.86), 155 | -0.17 (-0.51 to +0.15), 155 |
| 19-24 | -11.63 (-15.24 to -8.05), 123 | -1.62 (-2.31 to -0.96), 102 | +0.36 (+0.01 to +0.71), 102 |

## Incomplete simulations

Runs per arm and start; an incomplete run is left out of the paired difference for that outcome (both arms) and counted here.

| population | arm / start | runs | no simulated curb entry (J1) | no far-lane entry | no far-curb crossing |
|---|---|---|---|---|---|
| main | L_frozen / approach | 2139 | 0 | 1 | 4 |
| main | Z_published / approach | 2139 | 6 | 32 | 112 |
| main | L_frozen / entry | 1809 | - | 3 | 6 |
| main | Z_published / entry | 1809 | - | 16 | 97 |
| main | L_plus_C4_A3 / entry | 1809 | - | 5 | 8 |
| flagged hours | L_frozen / approach | 1080 | 1 | 2 | 4 |
| flagged hours | Z_published / approach | 1080 | 6 | 22 | 73 |
| flagged hours | L_frozen / entry | 918 | - | 0 | 1 |
| flagged hours | Z_published / entry | 918 | - | 4 | 52 |
| flagged hours | L_plus_C4_A3 / entry | 918 | - | 1 | 7 |

By period (main population, entry runs, no far-curb crossing): break (Jan 1-20): L_frozen 2 of 1005, Z_published 47; term weekday: L_frozen 4 of 705, Z_published 43; term weekend: L_frozen 0 of 99, Z_published 7

## Close passes (PET) by vehicle movement (main population; J2 setting, from the recorded curb entry)

Replay check: L_frozen: 2727 runs, replayed min PET equals the saved run: True; Z_published: 2727 runs, replayed min PET equals the saved run: True.

PET = minimum post-encroachment time over vehicles (Phase 3 rule); movement of the vehicle that gives it, from its stored moving headings (context tracks are cut to the crossing window, so more vehicles are 'unknown' than in Phase 3). Simulated rows: runs with a far-curb crossing only.

| movement of the minimum-PET vehicle | recorded: crossings | PET < 1.5 s (of all) | PET < 3 s (of all) | L_frozen: runs | < 1.5 s | < 3 s | Z_published: runs | < 1.5 s | < 3 s |
|---|---|---|---|---|---|---|---|---|---|
| through | 153 | 4.8% | 13.4% | 451 | 10.6% | 17.1% | 449 | 11.9% | 18.5% |
| left | 268 | 10.9% | 26.5% | 815 | 22.1% | 28.6% | 746 | 20.9% | 27.2% |
| right | 169 | 4.8% | 15.3% | 502 | 12.0% | 18.2% | 483 | 14.2% | 20.2% |
| unknown | 13 | 0.5% | 1.2% | 35 | 0.6% | 1.3% | 34 | 0.6% | 1.3% |
| any | 603 | 21.1% | 56.4% | 1803 | 45.4% | 65.2% | 1712 | 47.6% | 67.1% |

**Limit of this comparison.** The replay is one way: recorded drivers react to the real pedestrian and cannot react to the simulated one. A driver who slowed or yielded for the recorded person drives on as recorded when the simulated pedestrian is somewhere else, so simulated close passes mix model error with the missing driver response. The levels say nothing about how often real conflicts would occur and are not a safety measure; only the mix by movement is comparable, and only as a diagnostic (on development data the open-loop levels were about twice the recorded ones).
