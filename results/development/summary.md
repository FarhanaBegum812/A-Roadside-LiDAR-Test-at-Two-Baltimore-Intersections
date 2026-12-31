# Pedestrian crossings: Nov-Dec 2025 archive (2025-11, 2025-12), DEVELOPMENT data

1464 analysed clock hours of 1464 (0 skipped: too few frames or median interval > 0.5 s). Archive calibration {'rot_deg': 0.01, 'dx': -2.75, 'dy': 3.25}; crosswalks_archive.json. Code key 19ddae45ce9b.

Tracking: 272482 pedestrian id fragments -> 217638 persons (42687 joined from several ids; 14631 fragments ambiguous, left unjoined).

Signal states are ASSUMED from the parallel vehicle through phases (PROTOCOL.md).

| Crosswalk | Complete | Partial / turned back | Per hour | Entry on parallel red | Entry on yellow | Entry one-green | Caught after green | Median stop observed | Min PET < 3 s | < 1.5 s | Occlusion candidate (>= 1 s) | Waiting observed (>= 2 s before entry) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| east | 4122 | 5693 | 2.8 | 1465 | 142 | 193 | 417 | 0 | 914 | 162 | 78 | 3750 |
| north | 7517 | 19558 | 5.1 | 5029 | 193 | 20 | 907 | 1635 | 4193 | 1567 | 346 | 6883 |
| south | 4077 | 11915 | 2.8 | 2514 | 130 | 31 | 613 | 636 | 1440 | 421 | 210 | 3348 |
| west | 4509 | 3523 | 3.1 | 2338 | 106 | 149 | 335 | 644 | 1874 | 505 | 195 | 2210 |

Episode status (all crosswalks): one curb only (turned back or track lost) 29340, complete 20225, partial (track only on the roadway) 11349

Pedestrians on a driving lane outside every crosswalk band for >= 1 s: 20437 episodes (candidates only: includes LiDAR misclassification and the ~1 m road-map offset).

Counts per day: 2025-11-01 561, 2025-11-02 173, 2025-11-03 757, 2025-11-04 659, 2025-11-05 632, 2025-11-06 586, 2025-11-07 650, 2025-11-08 198, 2025-11-09 187, 2025-11-10 642, 2025-11-11 608, 2025-11-12 751, 2025-11-13 566, 2025-11-14 605, 2025-11-15 205, 2025-11-16 234, 2025-11-17 612, 2025-11-18 586, 2025-11-19 686, 2025-11-20 573, 2025-11-21 546, 2025-11-22 219, 2025-11-23 133, 2025-11-24 471, 2025-11-25 338, 2025-11-26 131, 2025-11-27 28, 2025-11-28 47, 2025-11-29 61, 2025-11-30 75, 2025-12-01 560, 2025-12-02 429, 2025-12-03 725, 2025-12-04 524, 2025-12-05 425, 2025-12-06 220, 2025-12-07 148, 2025-12-08 520, 2025-12-09 448, 2025-12-10 524, 2025-12-11 332, 2025-12-12 328, 2025-12-13 139, 2025-12-14 101, 2025-12-15 302, 2025-12-16 340, 2025-12-17 352, 2025-12-18 299, 2025-12-19 418, 2025-12-20 65, 2025-12-21 34, 2025-12-22 86, 2025-12-23 87, 2025-12-24 40, 2025-12-25 39, 2025-12-26 28, 2025-12-27 28, 2025-12-28 43, 2025-12-29 40, 2025-12-30 46, 2025-12-31 35

Definitions: complete = from beyond one curb to beyond the other inside the band; caught after green = entered on
parallel green and the parallel phases left green while on the roadway; occlusion candidate = for >= 1 s (0.5 s
steps, from 3 s before entry) a stopped vehicle within 20 m of the person had its box on the 2D line between the
person and a moving vehicle that, on its current course, passes within 3 m of the person within 6 s
(2D, no heights; a screening flag for C3, not visibility). 'Waiting observed' = track seen >= 2 s before entry.

## Data quality (analysed hours)

Median frame interval 0.100 s; 0.1 s ticks observed: median 0.82 (p10 0.71); frames with signal data: median 1.00 (hours below 0.9: 0).

## Vehicle phases green at entry (complete crossings; does each crosswalk follow its assumed parallel phases?)

| crosswalk | parallel (assumed) | 2-6 incl. | 4-8 incl. | 1-5 | 3-7 | other | n |
|---|---|---|---|---|---|---|---|
| east | 2-6 | 2515 | 346 | 471 | 108 | 682 | 4122 |
| north | 4-8 | 775 | 2295 | 304 | 2859 | 1284 | 7517 |
| south | 4-8 | 500 | 1433 | 207 | 1082 | 855 | 4077 |
| west | 2-6 | 2065 | 585 | 902 | 108 | 849 | 4509 |

("2-6 incl." = phase 2 or 6 green at entry, alone or with others; columns overlap when 2/6 and 4/8 overlap.)

## When

Complete crossings by local hour: 0h 231, 1h 133, 2h 67, 3h 65, 4h 33, 5h 201, 6h 210, 7h 349, 8h 1068, 9h 1235, 10h 1424, 11h 1389, 12h 1635, 13h 1799, 14h 1590, 15h 1621, 16h 1651, 17h 1448, 18h 1002, 19h 904, 20h 809, 21h 589, 22h 466, 23h 306

By weekday: Mon 3990, Tue 3541, Wed 3876, Thu 2947, Fri 3047, Sat 1696, Sun 1128

Speed on the roadway (median per crossing): median 1.49 m/s, p15 1.25, p85 1.75. Wait before entry: 34% waited > 2 s, median of those 12.4 s.
